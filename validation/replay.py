"""Fixed-ledger validation. No optimizer, tuning or trading path."""
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd
from scipy.stats import norm, skew, kurtosis

D = Path(__file__).resolve().parent
C = json.loads((D/'freeze.json').read_text())
Y = C['validation']
A = 252


def load():
    for path, digest in C['hashes'].items():
        if hashlib.sha256((D/path).read_bytes()).hexdigest() != digest:
            raise ValueError(path)
    x = pd.read_csv(D/C['ledger'], index_col=0, parse_dates=True)
    if not x.index.is_monotonic_increasing or not x.index.is_unique:
        raise ValueError('session order')
    if 'borrow_cost' not in x and C['project'].startswith('dual-'):
        x['borrow_cost'] = 0.
    x = x.loc[str(C['start']):str(C['last'])]
    cols = ['net_return','gross_return','transaction_cost','borrow_cost','turnover','gross','net']
    if not np.isfinite(x[cols]).all().all() or (x.net_return <= -1).any():
        raise ValueError('invalid ledger')
    np.testing.assert_allclose(x.net_return, x.gross_return-x.transaction_cost-x.borrow_cost, atol=1e-10)
    ctx = pd.read_csv(D/'context.csv', index_col=0, parse_dates=True)
    if not ctx.index.equals(x.loc[str(Y):].index) or ctx.isna().any().any():
        raise ValueError('benchmark dates')
    return x.join(ctx)


def path(r):
    nav = np.r_[1., np.cumprod(1+np.asarray(r))]
    return nav[1:], (nav/np.maximum.accumulate(nav)-1)[1:]


def stats(r):
    nav, dd = path(r)
    vol = np.std(r, ddof=1)*np.sqrt(A)
    g = nav[-1]**(A/len(r))-1
    return dict(sharpe=np.mean(r)*A/vol if vol else np.nan, cagr=g,
                max_dd=dd.min(), calmar=g/-dd.min() if dd.min()<0 else np.nan, vol=vol)


def summary(x):
    return dict(n=len(x), **stats(x.net_return), gross_sharpe=stats(x.gross_return)['sharpe'],
                annual_turnover=x.turnover.mean()*A, annual_tc_bp=x.transaction_cost.mean()*A*1e4,
                annual_borrow_bp=x.borrow_cost.mean()*A*1e4)


def bootstrap(x, block, draws=4000):
    rng = np.random.default_rng(713+block)
    r = x.net_return.to_numpy()
    diff = r-x.benchmark.to_numpy() if x.benchmark.notna().all() else None
    n = len(r)
    sr, null = [], []
    for _ in range(draws//100):
        start = rng.integers(n, size=(100, (n+block-1)//block, 1))
        ix = ((start+np.arange(block))%n).reshape(100,-1)[:,:n]
        sample = r[ix]
        sr.extend(sample.mean(1)*np.sqrt(A)/sample.std(1, ddof=1))
        if diff is not None:
            null.extend(diff[ix].mean(1)-diff.mean())
    lo, hi = np.quantile(sr,[.025,.975])
    p = (1+np.sum(np.abs(null)>=abs(diff.mean())))/(1+len(null)) if null else np.nan
    return dict(block=block,lo=lo,hi=hi,p=p,bonferroni4=min(p*4,1.))


def folds(x):
    for year in range(Y,C['last']+1):
        train = x[x.index.year<year]
        test = x[x.index.year==year]
        if train.empty or test.empty or train.index[-1]>=test.index[0]:
            raise ValueError('split')
        # Fit only a risk forecast. Never use it to alter archived positions.
        forecast = train.net_return.std()*np.sqrt(A)
        yield dict(year=year,history_n=len(train),fit_end=train.index[-1],first=test.index[0],
                   forecast_vol=forecast,benchmark_cagr=stats(test.benchmark)['cagr'],**summary(test))


def scenario_dsr(r, trials):
    # Hypothetical annual Sharpe dispersion of 0.5 under a zero-mean search null.
    g = np.euler_gamma
    hurdle = .5*((1-g)*norm.ppf(1-1/trials)+g*norm.ppf(1-1/(np.e*trials)))
    s = r.mean()/r.std()
    se = np.sqrt((1-skew(r)*s+(kurtosis(r,fisher=False)-1)*s*s/4)/(len(r)-1))
    return norm.cdf((s-hurdle/np.sqrt(A))/se)


def run():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    x = load()
    v = x.loc[str(Y):]
    dev = x[x.index.year<Y]
    periods = [dict(stage=k,start=z.index[0],end=z.index[-1],**summary(z),**bootstrap(z,21))
               for k,z in [('Development',dev),('Reused validation',v)]]
    periods.append(dict(stage='Independent OOS unavailable',n=0))
    def save(name, records):
        pd.DataFrame(records).to_csv(D/(name+'.csv'),index=False,float_format='%.10g')
    save('periods',periods)
    save('walk_forward',list(folds(x)))
    save('inference',[bootstrap(v,b) for b in (5,21,63)])
    save('selection',[dict(assumed_trials=t,dsr=scenario_dsr(v.net_return,t)) for t in (10,100,1000)])
    save('regimes',[dict(prior_SP500_move=k,n=len(z),mean_net_bp=z.net_return.mean()*1e4,
                         mean_active_bp=(z.net_return-z.benchmark).mean()*1e4,
                         annual_vol=z.net_return.std()*np.sqrt(A)) for k,z in v.groupby('prior_SP500_price_move')])
    r = v.net_return
    short = ((v.gross-v.net)/2).clip(lower=0)
    shocks = {'baseline':r,'no costs':v.gross_return,'2x transaction':r-v.transaction_cost,
              '2x borrow':r-v.borrow_cost, 'benchmark':v.benchmark}
    for b in (5,10,20):
        shocks[f'additional slippage {b}bp'] = r-v.turnover*b/10000
    for b in (100,300):
        shocks[f'funding {b}bp'] = r-v.gross*b/10000/A
        shocks[f'extra borrow {b}bp'] = r-short*b/10000/A
    for weight in (.8,.9):
        shocks[f'risky fraction {weight}'] = weight*r+(1-weight)*v.benchmark
    save('stress',[dict(case=k,**stats(s)) for k,s in shocks.items()])
    fig,(ax,ad)=plt.subplots(2,1,figsize=(10,5),height_ratios=[2,1],sharex=True,layout='constrained')
    for t,c,label in [(r,'#00695c','Net'),(v.benchmark,'#b65825',C['benchmark'])]:
        nav,dd=path(t)
        ax.plot(v.index,nav,color=c,label=label)
        ad.plot(v.index,100*dd,color=c)
    ax.set_title(C['project']+'   /   Reused validation only',loc='left',weight='bold')
    ax.set_ylabel('Wealth per unit')
    ad.set_ylabel('Drawdown (%)')
    ax.legend()
    for panel in (ax,ad):
        panel.grid(alpha=.2)
        panel.spines[['top','right']].set_visible(False)
    fig.savefig(D/'paths.png',dpi=160)
    plt.close(fig)


if __name__=='__main__':
    run()
