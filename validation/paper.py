"""Local paper evidence collector. Never places orders. Use an independent time anchor."""
import json
import hashlib
import sys
from pathlib import Path
from datetime import datetime, timezone
from math import isfinite

D = Path(__file__).resolve().parent
CONFIG = hashlib.sha256((D/'freeze.json').read_bytes()).hexdigest()


def require(ok):
    if not ok:
        raise ValueError('Invalid ordering, configuration, timestamp or reconciliation')


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def validate(rows, event):
    require(event['previous'] == (digest(rows[-1]) if rows else 'GENESIS'))
    require(event['config'] == CONFIG)
    now = datetime.fromisoformat(event['recorded'])
    require(now.tzinfo is not None)
    if not rows:
        require(event['kind']=='start' and now > datetime.fromisoformat('2026-12-19T00:00:00+00:00'))
        require(event['first_session'] > now.date().isoformat())
        return
    prior = rows[-1]
    require(now > datetime.fromisoformat(prior['recorded']))
    if prior['kind']=='signal':
        require(event['kind']=='settle' and event['session']==prior['session'])
        require(datetime.fromisoformat(prior['execution']) <= now)
        values = [event[k] for k in ('gross_return','tc','borrow','funding','net_return','turnover','gross','stress_net')]
        require(all(map(isfinite,values)) and min(values[1:4]+values[5:7])>=0)
        require(abs(values[0]-sum(values[1:4])-values[4])<1e-10)
        require(event['next_session']>prior['session'])
    else:
        require(event['kind']=='signal' and event['session']==prior.get('next_session',prior.get('first_session')))
        t = datetime.fromisoformat(event['execution'])
        require(datetime.fromisoformat(event['data_cutoff'])<=now<t)
        require(t.date().isoformat()==event['session'] and len(event['target_sha256'])==64)
        int(event['target_sha256'],16)


def append(folder, payload):
    folder.mkdir(exist_ok=True)
    rows=[]
    for i,p in enumerate(sorted(folder.glob('*.json'))):
        require(p.name==f'{i:07d}.json')
        event=json.loads(p.read_text())
        validate(rows,event)
        rows.append(event)
    payload.update(config=CONFIG, recorded=datetime.now(timezone.utc).isoformat(),
                   previous=digest(rows[-1]) if rows else 'GENESIS')
    validate(rows,payload)
    data=json.dumps(payload,sort_keys=True,allow_nan=False)
    with (folder/f'{len(rows):07d}.json').open('x') as f:
        f.write(data+'\n')
    print(digest(payload), 'sessions', (len(rows)+1)//2 if payload['kind']=='settle' else max(0,(len(rows)-1)//2))


if __name__=='__main__':
    append(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_text()))
