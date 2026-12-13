"""Offline regression checks for the 3D tank. No NX or Fluent license needed."""
from contextlib import chdir
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from tank_mesh import mesh,position
from tank_journal import journal,release,schedule
from tank_results import Grid,evaluate,residuals


class TankTests(unittest.TestCase):
    def setUp(self):
        r = 25.72427
        length = 38.5+np.pi*r/2
        self.g = dict(x=5.,y=38.5,radius=r,straight=38.5,length=length,
                      width=7.,side=1.5,floor=1.5,rim=3.,area=length*7)
        self.c = dict(diameterMm=3,frequencyHz=5,offsetMm=3.5,heightMm=50,
                      timeStepUs=200,relaxStepUs=500,iterations=35,sampleMs=2,
                      dropCount=2,tailMs=24,intervalMs=10,contactAngleDeg=100,
                      initialDepthMm=0,cellMm=.5)

    def test_release_and_timing(self):
        c,g = self.c,self.g
        x,y,z,v = release(c,g)
        self.assertEqual((x,y,z),(5,35,6))
        self.assertAlmostEqual(v**2,2*9.81*.047)
        self.assertTrue(np.allclose(position(g,g["length"],0),[30.72427,-25.72427]))
        seq = list(schedule(c))
        self.assertEqual([t for t,n,count,dt in seq if not count],[0,200000])
        self.assertEqual(sum(count for _,_,count,_ in seq),568)
        self.assertEqual(seq[-1][0],224000)
        self.assertEqual(journal(c,g).count("patch phase-2 () drop"),2)
        self.assertNotIn("phase-2 pool",journal(c,g))
        c.update(frequencyHz=7,initialDepthMm=1.)
        self.assertIn("phase-2 pool",journal(c,g))
        seq = list(schedule(c))
        self.assertAlmostEqual(sum(count*dt for _,_,count,dt in seq),seq[-1][0])

    def test_geometry_and_inventory(self):
        with tempfile.TemporaryDirectory() as tmp,chdir(tmp):
            c,g = self.c,self.g
            c["initialDepthMm"] = 1.5
            cells = mesh(c,g)
            grid = Grid(g)
            self.assertTrue("7 fluid pool" in Path("tank.msh").read_text())
            self.assertEqual(cells,len(grid.v))
            self.assertLess(abs(grid.v[grid.below].sum()/g["area"]-1.5),.001)
            data = np.zeros((cells,5))
            data[:,0] = .75
            q = grid.inventory(data)
            self.assertAlmostEqual(q["totalMm3"],sum(q[k+"Mm3"] for k in
                ["end","side","channel","lip","above"]))
            data[:,0] = grid.end
            q = grid.inventory(data)
            self.assertAlmostEqual(q["endMm3"],q["totalMm3"])
            self.assertEqual(q["sideMm3"],0)
            c["initialDepthMm"] = 2
            with self.assertRaises(ValueError):
                mesh(c,g)

    def test_evaluate_and_json(self):
        with tempfile.TemporaryDirectory() as tmp,chdir(tmp):
            c,g = self.c,self.g
            c.update(dropCount=1,tailMs=1,timeStepUs=200)
            mesh(c,g)
            grid = Grid(g)
            x,y,z,v = release(c,g)
            data = np.zeros((len(grid.v),5))
            data[:,0] = np.linalg.norm(grid.xyz-[x,y,z],axis=1)<1.5
            # Represent cut cells so the synthetic sample integrates to one sphere.
            data[:,0] *= (np.pi*c["diameterMm"]**3/6)/(data[:,0]@grid.v)
            data[:,3] = -v
            log = "".join(f"    3  1e-4 2e-4 3e-4 4e-4  0:00:00  2\nFlow time = {i*.0002}s, time step = {i}\n"
                          for i in range(1,6))
            with patch.object(grid,"read",return_value=data):
                result,_ = evaluate(c,g,grid,log)
            self.assertEqual(json.loads(json.dumps(result))["maxMassDriftPercent"],0.)
            self.assertIsNone(result["firstEndMs"])
            with self.assertRaises(ValueError):
                residuals(c,log+"Error: invalid command")
            with self.assertRaises(ValueError):
                residuals(c,log.replace("step = 2","step = 3"))


if __name__=="__main__":
    unittest.main()
