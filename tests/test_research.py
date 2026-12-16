import unittest
from chronosq.research import Event, Reference, generate, run_engine, parity, experiment, shadow, csv_text, parse_csv, decision_price
class ResearchTests(unittest.TestCase):
    def test_fifo_and_partial(self):
        events=[Event(0,1,"A","S",1,101,10),Event(1,2,"A","S",2,101,8),Event(2,3,"A","B",3,101,12)]
        r=run_engine(events)
        self.assertEqual([t["maker"] for t in r["trades"]],[1,2])
        self.assertEqual([t["qty"] for t in r["trades"]],[10,2])
        self.assertEqual(r["final"]["asks"],[[101,6]])
        self.assertTrue(parity(events,r)["passed"])
    def test_sequence_gap_and_invalid_cancel(self):
        e=[Event(0,1,"A","B",1,100,5),Event(2,4,"C","B",99,0,0)]
        r=run_engine(e)
        self.assertEqual(r["summary"]["gaps"],2)
        self.assertEqual(r["summary"]["rejected"],1)
        self.assertTrue(parity(e,r)["passed"])
    def test_randomized_reference(self):
        for regime in ("balanced","volatile","thin"):
            for seed in range(5):
                with self.subTest(regime=regime,seed=seed):
                    e=generate(1500,seed,regime)
                    self.assertTrue(parity(e,run_engine(e))["passed"])
    def test_determinism(self):
        e=generate(1000,7)
        a,b=run_engine(e),run_engine(e)
        self.assertEqual(a["summary"]["digest"],b["summary"]["digest"])
        self.assertEqual(a["trades"],b["trades"])
        self.assertEqual(a["snapshots"],b["snapshots"])
    def test_csv(self):
        e=generate(200);self.assertEqual(parse_csv(csv_text(e)),e)
        with self.assertRaises(ValueError):parse_csv("invalid")
        with self.assertRaises(ValueError):parse_csv(csv_text([Event(1,2,"A","B",1,100,1),Event(0,3,"A","B",2,100,1)]))
    def test_shadow_queue(self):
        # Decision follows 5 visible bid units; another 3 joins behind.
        e=[Event(0,1,"A","B",1,100,5),Event(10,2,"A","B",2,100,3),Event(20,3,"A","S",3,100,5),Event(30,4,"A","S",4,100,3)]
        r=shadow(e,"B",100,3,0,0)
        self.assertEqual(r["queue_ahead"],5)
        self.assertEqual(r["filled_qty"],3)
        self.assertEqual(r["first_fill_ns"],30)
        late=shadow(e,"B",100,3,0,11)
        self.assertEqual(late["queue_ahead"],8)
        self.assertEqual(late["filled_qty"],0)
    def test_shadow_cancel(self):
        e=[Event(0,1,"A","B",1,100,5),Event(10,2,"A","B",2,100,3),Event(20,3,"C","B",1,0,0),Event(30,4,"A","S",3,100,3)]
        self.assertEqual(shadow(e,"B",100,3,0,0)["filled_qty"],3)
    def test_queue_stress(self):
        e=[Event(0,1,"A","B",1,100,5),Event(10,2,"A","B",2,100,3),Event(20,3,"A","S",3,100,5),Event(30,4,"A","S",4,100,3)]
        self.assertEqual(shadow(e,"B",100,3,0,0,extra_ahead=2)["filled_qty"],1)
    def test_marketability(self):
        e=[Event(0,1,"A","S",1,100,5),Event(10,2,"A","B",2,99,3)]
        self.assertEqual(shadow(e,"B",100,3,0,0)["status"],"marketable_at_arrival")
        self.assertEqual(shadow(e,"B",99,3,0,100)["status"],"outside_horizon")
    def test_monte_carlo_reproducible(self):
        e=generate(800,12);self.assertEqual(experiment(e,trials=6,seed=8),experiment(e,trials=6,seed=8))
if __name__=="__main__":unittest.main()
