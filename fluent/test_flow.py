"""Run with .venv-cfd/Scripts/python.exe fluent/test_flow.py. No license required."""
import math
import os
from pathlib import Path
import tempfile
import unittest

import gmsh
import numpy as np

from pipe_mesh import extract, section, sweep, write_mesh
from run_flow import journal, evaluate


class FlowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(temp.name)
        self.mesh = dict(quarterCells=8,layers=6,firstLayerMm=.06,growth=1.3,axialMm=3)
        self.cfg = dict(velocityMS=1,temperatureK=293.15,pressurePa=0,viscous="laminar",
                        fluid="water-liquid",maxIterations=200,residual=.0001,massTolerancePercent=.1)

    def test_automatic_bore_and_reversed_ports(self):
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal",0)
            occ = gmsh.model.occ
            outer = occ.addCylinder(0,0,0,0,0,100,12)
            inner = occ.addCylinder(0,0,0,0,0,100,10)
            occ.cut([(3,outer)],[(3,inner)])
            occ.synchronize()
            gmsh.write("tube.step")
        finally:
            gmsh.finalize()
        with self.assertRaisesRegex(ValueError,"inletCenterMm"):
            extract("tube.step",[0,0,25])
        parts,axis,r,info = extract("tube.step",[0,0,100])
        self.assertAlmostEqual(info["volumeMm3"],math.pi*10000,places=4)
        self.assertAlmostEqual(r,10)
        xyz,q,*_ = sweep(parts,axis,r,self.mesh)
        self.assertAlmostEqual(xyz[0,0,2],.1)
        self.assertAlmostEqual(xyz[-1,0,2],0)
        self.assertEqual(write_mesh(xyz,q),len(q)*(len(xyz)-1))
        self.assertIn("velocity-inlet inlet",Path("pipe.msh").read_text())

    def test_boundary_layers_and_orientation(self):
        xy,quads = section(10.,self.mesh)
        points = xy[quads]
        u = points[:,:,0]
        v = points[:,:,1]
        self.assertTrue(np.all(np.sum(u*np.roll(v,-1,axis=1)-v*np.roll(u,-1,axis=1),axis=1)>0))
        radii = np.linalg.norm(xy[-96:],axis=1).reshape(3,-1)
        np.testing.assert_allclose(radii[-1],10.)
        np.testing.assert_allclose(radii[-1]-radii[-2],.06)
        np.testing.assert_allclose(radii[-2]-radii[-3],.078)
        with self.assertRaises(ValueError):
            section(.1,self.mesh)

    def test_journal_variants(self):
        self.assertIn("viscous/laminar",journal(self.cfg))
        sst = journal(dict(self.cfg,viscous="sst",fluid="air"))
        self.assertIn("kw-sst",sst)
        self.assertIn("y-plus",sst)
        self.assertNotIn("water-liquid",sst)

    def test_convergence_requires_residuals_and_fluxes(self):
        for name,zone,value in [("mass-inlet","inlet",.31359),("mass-outlet","outlet",-.31359),
                                ("pressure-inlet","inlet",120),("pressure-outlet","outlet",10)]:
            Path(name+".txt").write_text(f"{zone} {value}")
        log = "total volume (m3): 1e-4\n50 1e-6 1e-6 1e-6 1e-6 1e-9 0:00:02 150\nAuto-Transcript Stop Time"
        def solve(text):
            return evaluate(self.cfg,text,dict(diameterMm=20,volumeMm3=100000))[0]
        self.assertTrue(solve(log)["converged"])
        self.assertEqual(solve(log)["pressureDropPa"],110)
        self.assertFalse(solve(log.replace("1e-9","1e-3"))["converged"])
        Path("mass-outlet.txt").write_text("outlet -0.30")
        self.assertFalse(solve(log)["converged"])
        with self.assertRaises(ValueError):
            solve("Mesh check failed\n"+log)


if __name__ == "__main__":
    unittest.main()
