"""Offline numerical and journal checks. No Fluent license required."""
import unittest
import numpy as np

from drop_model import grid, journal, snapshots
from drop_results import metrics, residuals


class DropTests(unittest.TestCase):
    cfg = dict(diameterMm=3,gapMm=20,cellMm=.15,nearWallLayers=4,contactAngleDeg=75,
               timeStepUs=100,durationMs=.2,frameEvery=5,maxIterations=30,
               gravityMS2=9.81,surfaceTensionNm=.0728)

    def test_partial_final_interval(self):
        cfg = dict(self.cfg,durationMs=1.1)
        self.assertEqual(snapshots(cfg),[0,5,10,11])
        script = journal(cfg)
        self.assertIn("mixture no no no 75",script)
        self.assertIn("dual-time-iterate 1 30\n/file/export/ascii frame00011.csv",script)
        self.assertEqual(script.count("frame00011.csv"),1)
        self.assertIn("gravity yes -9.81",script)

    def test_ring_integral_and_wet_threshold(self):
        x, ny = grid(self.cfg)
        self.assertEqual((len(x)-1,ny),(188,50))
        a = np.zeros((ny,len(x)-1))
        a[:2,:8] = .5
        a[:2,8] = 1
        one = np.ones_like(a)
        q = metrics(self.cfg,0,(a,998.2*one,-.4*one,0*one,0*one))
        # Four base layers split into eight half-width columns, then one full column.
        vol = np.pi*.3**2*(.6*.5+.15)
        self.assertAlmostEqual(q["volumeMm3"],vol)
        self.assertAlmostEqual(q["massMg"],vol*.9982)
        self.assertAlmostEqual(q["heightMm"],(.30*.30+.675*.15)/.45)
        self.assertAlmostEqual(q["downwardMS"],.4)
        self.assertAlmostEqual(q["wetDiameterMm"],.6)
        a[:,0] = .49
        self.assertEqual(metrics(self.cfg,0,(a,one,one,one,one))["wetDiameterMm"],0)

    def test_missing_or_corrupt_steps(self):
        first = " 1  1e-3  2e-4  2e-4  0:00:00  3\nFlow time = 0.0001s, time step = 1\n"
        second = " 2  1e-4  2e-3  0  0:00:00  0\nFlow time = 0.0002s, time step = 2\n"
        self.assertEqual(residuals(self.cfg,first+second)[1]["maximum"],.002)
        for log in (first,first+first,first+second.replace(".0002",".002"),
                    first+second+"Error: invalid command",first+second.split("\n")[1]):
            with self.assertRaises(ValueError):
                residuals(self.cfg,log)


if __name__ == "__main__":
    unittest.main()
