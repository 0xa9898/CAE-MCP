"""Fluent 2023 R1: transient, axisymmetric, isothermal water drop in air."""
from contextlib import chdir
import json
import os
from pathlib import Path
import shutil
import sys
import traceback

import numpy as np

from drop_model import export, journal, make_mesh, steps
from drop_results import evaluate, field
from run_flow import link_project, progress, run_program


def encoder():
    exe = shutil.which(os.environ.get("CAE_FFMPEG", "ffmpeg.exe"))
    if not exe:
        raise FileNotFoundError("Install FFmpeg with libx264 and set CAE_FFMPEG to ffmpeg.exe")
    return exe


def verify_restart(cfg, fluent):
    folder = Path("restart_check")
    folder.mkdir(exist_ok=True)
    with chdir(folder):
        # Keep the verification transcript separate from the original run.
        Path("read.jou").write_text("/file/read-case-data ../flow.cas.h5\n"+
                                    export("restart")+"\n/exit yes\n", encoding="ascii")
        if Path("restart.csv").exists():
            raise FileExistsError("Use a fresh verification folder")
        run_program([fluent,"2ddp","-g","-t1","-i","read.jou"],180,fluent=True)
        actual = field(cfg,"restart.csv")
    expected = field(cfg,f"frame{steps(cfg):05d}.csv")
    for name,a,b in zip(("fraction","density","axial","radial","pressure"),actual,expected):
        if not np.allclose(a,b,rtol=1e-5,atol=1e-6):
            raise ValueError(f"Restart mismatch for {name}, max difference {np.max(np.abs(a-b))}")


def finish(cfg, wb, ffmpeg):
    transcript, = Path.cwd().glob("*.trn")
    result, history = evaluate(cfg,transcript.read_text(errors="replace"))
    progress("Saving and reopening Workbench project")
    link_project(wb)
    progress("Rendering fields, MP4 and Chinese report")
    from drop_report import report
    report(cfg,result,history,ffmpeg)
    Path("results.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="ascii")
    progress("Finished. Review converged and mass drift before using the results.")


def main(fluent, wb):
    cfg = json.loads(Path("settings.json").read_text())
    ffmpeg = encoder()
    nx, ny = make_mesh(cfg)
    progress(f"Solving {nx*ny} cells for {steps(cfg)} VOF steps in Fluent 2023 R1")
    Path("run.jou").write_text(journal(cfg),encoding="ascii")
    run_program([fluent,"2ddp","-g","-t1","-i","run.jou"],3600,fluent=True)
    progress("Checking final fields against a new Fluent session")
    verify_restart(cfg,fluent)
    finish(cfg,wb,ffmpeg)


if __name__=="__main__":
    try:
        main(*sys.argv[1:])
    except Exception:
        if not Path("failure.txt").exists():
            Path("failure.txt").write_text(traceback.format_exc(),encoding="utf-8")
        raise
