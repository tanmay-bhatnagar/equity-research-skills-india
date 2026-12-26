"""Offline regression cases for the maintained library."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'shared'))
import unittest
import contracting_metric_set as orders
import financial_metrics as f
import peer_comparisons as p
import data_validation as d
from metric_catalog import catalog

class Metrics(unittest.TestCase):
    def test_backlog(self):
        self.assertEqual(orders.book_to_revenue(0,1),0)
        for a,b in ((-1,1),(1,0),(1,-1)):
            with self.assertRaises(ValueError): orders.book_to_revenue(a,b)

    def test_values(self):
        cases=[
            (orders.book_to_revenue,(150,100),1.5),(orders.implied_execution,(100,30,110),20),
            (f.component_share,([1,3],8),50),(f.component_share,(2,8),25),
            (f.asset_turnover,(80,40),2),(f.capex_intensity,(0,50),0),(f.market_cap,(5,20),100),
            (f.price_earnings,(15,3),5),(f.enterprise_value,(100,-20,5),85),(f.ev_multiple,(100,10),10),
            (f.difference,(5,8),-3),(f.convert_units,(5000,.001),5),
            (f.growth,(120,100),20),(f.cagr,(100,121,2),10),(f.required_growth,(100,121,2),10),
            (f.margin,(-1,20),-5),(f.pp_change,(10,7),3),(f.roe,(1,5),20),(f.roce,(2,5),40),
            (f.net_debt,(4,6),-2),(f.net_leverage,(-2,4),-.5),(f.debt_equity,(4,2),2),
            (f.interest_cover,(6,2),3),(f.working_capital,(8,3),5),(f.turnover_days,(3,9,90),30),
            (f.cash_cycle,(30,40,60),10),(f.cash_conversion,(3,2),150),(f.free_cash_flow,(5,8),-3),
            (f.utilisation,(20,40),50),(f.market_share,(10,50),20),(f.profit_share,(-10,50),-20),
            (f.total,([2,3],),5),(p.mean,([2,4],),3),(p.median,([4,1,2,6],),3),
            (p.weighted_mean,([1,4],[2,1]),2),(p.rank,(3,[4,3,3,1]),2),
            (p.percentile,([0,10],25),2.5),(p.outlier_flag,(20,[1,1,1,2,20]),1),
            (d.number,('0',),0),(d.positive,(3,),3),(d.reconcile,(3,[1,2]),True),
            (d.comparable,(['t','t'],),'t')]
        for fn,args,expected in cases:
            with self.subTest(fn=fn.__name__):
                self.assertAlmostEqual(fn(*args),expected)
        self.assertEqual(set(catalog()),{fn.__name__ for fn,_,_ in cases})
    def test_decimal_inputs(self):
        from decimal import Decimal as D, ROUND_HALF_UP
        v=list(map(D,['1.00','1.01']))
        for result in [p.mean(v),p.median(v),p.weighted_mean(v,[D(1),D(1)]),
                       p.percentile(v,D(50)),f.margin(D('2.01'),D('200')),
                       f.total([D(1),D('0.005')])]:
            self.assertEqual(result.quantize(D('0.01'),ROUND_HALF_UP),D('1.01'))
        self.assertEqual(p.outlier_flag(D(20),list(map(D,[1,1,1,2,20]))),1)

    def test_invalid(self):
        for fn,args in [(f.price_earnings,(5,-1)),(f.market_cap,(5,0)),(f.convert_units,(5,-2)),(f.growth,(2,-1)),(f.margin,(2,0)),(f.cagr,(1,2,0)),(d.number,(None,)),
                        (d.number,('nan',)),(d.number,('inf',)),(p.mean,([],)),(p.median,([2,None],)),
                        (p.weighted_mean,([1],[0])),(d.comparable,(['t','kg'],)),(f.free_cash_flow,(3,-2)),
                        (orders.implied_execution,(-1,2,1)),(f.component_share,([5,4],8)),(f.component_share,([-1],8)),(f.component_share,([],8)),(f.component_share,(1,0))]:
            with self.assertRaises(ValueError):
                fn(*args)

if __name__=='__main__':
    unittest.main()
