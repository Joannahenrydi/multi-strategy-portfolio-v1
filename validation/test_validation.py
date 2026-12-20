import unittest
import replay as r
import paper as p
import numpy as np


class Audit(unittest.TestCase):
    def test_ledger(self):
        x=r.load()
        self.assertEqual(len(x),1761 if r.Y==2023 else 3274)
        self.assertTrue((x.transaction_cost>=0).all())

    def test_no_future(self):
        x=r.load()
        before=list(r.folds(x))
        x.loc[str(r.Y):,'net_return'] *= 3
        after=list(r.folds(x))
        self.assertEqual(before[0]['forecast_vol'],after[0]['forecast_vol'])
        self.assertEqual(sum(z['n'] for z in before),len(x.loc[str(r.Y):]))
        self.assertTrue(all(z['fit_end']<z['first'] for z in before))

    def test_initial_loss(self):
        self.assertAlmostEqual(r.stats(np.array([-.2,.1]))['max_dd'],-.2)

    def test_paired(self):
        x=r.load().loc[str(r.Y):].copy()
        x['benchmark']=x.net_return
        self.assertEqual(r.bootstrap(x,21,200)['p'],1.)

    def test_paper(self):
        start=dict(kind='start',previous='GENESIS',config=p.CONFIG,recorded='2030-01-01T12:00:00+00:00',first_session='2030-01-02')
        p.validate([],start)
        sig=dict(kind='signal',previous=p.digest(start),config=p.CONFIG,session='2030-01-02',
                 execution='2030-01-02T21:00:00+00:00',recorded='2030-01-02T15:00:00+00:00',
                 data_cutoff='2030-01-01T21:00:00+00:00',target_sha256='a'*64)
        p.validate([start],sig)
        for bad in [dict(previous='b'),dict(data_cutoff=sig['execution']),dict(session='2030-01-03')]:
            with self.assertRaises(ValueError):
                p.validate([start],dict(sig,**bad))
        row=dict(kind='settle',previous=p.digest(sig),config=p.CONFIG,session=sig['session'],
                 recorded='2030-01-02T22:00:00+00:00',gross_return=.01,tc=.001,borrow=0,funding=0,
                 net_return=.009,stress_net=.008,turnover=1,gross=1,next_session='2030-01-03')
        p.validate([start,sig],row)
        with self.assertRaises(ValueError):
            p.validate([start,sig],dict(row,net_return=.01))

    def test_reported_values(self):
        v=r.load().loc[str(r.Y):]
        expected={'cross-asset-tsmom':1.075971237,'dual-momentum-multi-strategy':.820074578,
                  'multi-strategy-portfolio-v1':.945167157,'portfolio-statistical-arbitrage':-.824456144}
        self.assertAlmostEqual(r.stats(v.net_return)['sharpe'],expected[r.C['project']],places=7)
        self.assertTrue((v.turnover>=0).all())
        if (r.D/'signal_ic.csv').exists():
            z=r.pd.read_csv(r.D/'signal_ic.csv').dropna()
            self.assertEqual(len(z),41)
            self.assertTrue((z.decision.str[:4]==z.end.str[:4]).all())
            self.assertTrue((z.decision<z.end).all())
        if r.C['project'].startswith('dual'):
            f=r.pd.read_csv(r.D.parent/'reports/dual_momentum_v1/dual_momentum_5bps_rebalances.csv')
            self.assertTrue((f.decision_session<f.execution_session).all())
