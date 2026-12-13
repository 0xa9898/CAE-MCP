"""NX import, meshing, solve, postprocessing and restart checks for the trough case."""
import json
import sys
import traceback
from pathlib import Path
from contextlib import chdir

import numpy as np

from run_flow import run_program,progress,link_project
from run_drop import encoder
from tank_mesh import inspect,mesh
from tank_journal import schedule,journal,export
from tank_results import Grid,evaluate


def save(name,data):
    Path(name+".json").write_text(json.dumps(data,indent=2,allow_nan=False),encoding="utf-8")


def plan(c,g,cells):
    frames = list(schedule(c))
    steps = sum(row[2] for row in frames)
    total = len(frames)*cells
    if len(frames)>5000 or total>180000000 or steps>200000:
        raise ValueError("Reduce frames or increase sampling interval. Max 180M cell records, 5000 frames, 200000 steps")
    save("plan",dict(geometry=g,cells=cells,frames=len(frames),steps=steps,
                     durationMs=frames[-1][0]/1000,estimatedCsvMB=round(total*.00015,1)))
    Path("run.jou").write_text(journal(c,g),encoding="ascii")


def verify(grid,fluent,last):
    folder = Path("restart_check")
    folder.mkdir()
    with chdir(folder):
        Path("read.jou").write_text("/file/read-case-data ../flow.cas.h5\n"+
                                    export("restart")+"\n/exit yes\n",encoding="ascii")
        run_program([fluent,"3ddp","-g","-t2","-i","read.jou"],240,fluent=True)
        actual = grid.read("restart.csv")
    if not np.allclose(actual,grid.read(f"tank{last:05d}.csv"),rtol=1e-5,atol=1e-5):
        raise ValueError("Fluent restart field mismatch")


def finish(c,g,fluent,wb):
    transcript, = Path.cwd().glob("*.trn")
    grid = Grid(g)
    result,history = evaluate(c,g,grid,transcript.read_text(errors="replace"))
    save("results",result)
    progress("Verifying Fluent fields on restart")
    verify(grid,fluent,len(history)-1)
    progress("Linking Fluent files and reopening Workbench")
    link_project(wb)
    progress("Rendering 3D interface and report")
    from tank_report import report
    report(c,result,history,grid,encoder())
    progress("Finished. Review convergence, inventory and domain limits.")


def main(fluent,wb,nx):
    c = json.loads(Path("settings.json").read_text())
    if Path("input.prt").exists():
        progress("NX 10: exporting the local part copy")
        run_program([nx,str(Path("elbow.vb").resolve())],240)
        Path("pipe.step").rename("tank.step")
    g = inspect("tank.step")
    count = mesh(c,g)
    plan(c,g,count)
    if c["prepareOnly"]:
        progress("Prepared for offline Fluent 3ddp. No solution requested.")
        return
    encoder()
    progress(f"Solving {count} cells in Fluent 2023 R1")
    steps = sum(row[2] for row in schedule(c))
    run_program([fluent,"3ddp","-g","-t4","-i","run.jou"],max(7200,4*steps),fluent=True)
    finish(c,g,fluent,wb)


if __name__=="__main__":
    try:
        main(*sys.argv[1:])
    except Exception:
        if not Path("failure.txt").exists():
            Path("failure.txt").write_text(traceback.format_exc(),encoding="utf-8")
        raise
