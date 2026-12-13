"""One isolated NX -> Fluent -> Workbench job. All input is validated by fluent.js."""
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import traceback

from pipe_mesh import extract, sweep, write_mesh


def progress(msg):
    with open("progress.txt","a",encoding="utf-8") as f:
        print(msg,file=f)


def journal(cfg):
    sst = cfg["viscous"] == "sst"
    turb = " no no yes 5 10" if sst else ""
    t = cfg["temperatureK"]
    fluid = cfg["fluid"]
    model = "kw-sst" if sst else "laminar"
    target = cfg["residual"]
    limits = [target]*4 + [min(target,1e-6)] + ([target]*2 if sst else [])
    commands = [
        "/file/read-case pipe.msh", "/mesh/check",
        "/define/models/viscous/"+model+" yes",
        "/define/models/energy yes no no no yes"
    ]
    if fluid == "water-liquid":
        commands.append("/define/materials/copy fluid water-liquid")
    commands += [
        f"/define/boundary-conditions/set/fluid fluid-zone () material yes {fluid} q",
        f"/define/boundary-conditions/velocity-inlet inlet no no yes yes no {cfg['velocityMS']} no 0 no {t}{turb}",
        f"/define/boundary-conditions/pressure-outlet outlet yes no {cfg['pressurePa']} no {t} no yes{turb} yes no no no",
        "/solve/monitors/residual/convergence-criteria "+" ".join(map(str,limits)),
        "/solve/initialize/hyb-initialization", "/solve/iterate "+str(cfg["maxIterations"]),
        "/file/write-case-data flow.cas.h5"
    ]
    for side in ("inlet","outlet"):
        commands += [
            f"/report/surface-integrals/area-weighted-avg {side} () pressure yes pressure-{side}.txt",
            f"/report/surface-integrals/mass-flow-rate {side} () yes mass-{side}.txt"
        ]
    commands.append("/file/export/ascii field.csv () yes pressure x-velocity y-velocity z-velocity velocity-magnitude temperature () no")
    if sst:
        commands.append("/report/surface-integrals/area-weighted-avg pipe-wall () y-plus yes yplus.txt")
    return "\n".join(commands+["/exit yes",""])


def run_program(args, timeout, fluent=False):
    proc = subprocess.Popen(args,stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    deadline = time.monotonic()+timeout
    try:
        while proc.poll() is None:
            if time.monotonic()>deadline:
                raise TimeoutError("Exceeded time limit running "+Path(args[0]).name)
            if fluent:
                for trn in Path.cwd().glob("*.trn"):
                    with trn.open("rb") as stream:
                        stream.seek(max(0,trn.stat().st_size-8192))
                        if b"An error or interrupt occurred while reading" in stream.read():
                            raise RuntimeError("Fluent journal failed. See "+trn.name)
            time.sleep(1)
    finally:
        if proc.poll() is None:
            # Only the process tree started by this job.
            subprocess.run([os.path.join(os.environ["SystemRoot"],"System32","taskkill.exe"),
                            "/F","/T","/PID",str(proc.pid)],creationflags=subprocess.CREATE_NO_WINDOW)
            proc.wait(timeout=15)
    if proc.returncode:
        raise RuntimeError(Path(args[0]).name+" returned "+str(proc.returncode))
    if Path("failure.txt").exists():
        raise RuntimeError("See failure.txt")


def integral(name,zone):
    for line in Path(name+".txt").read_text().splitlines():
        values = line.split()
        if len(values)==2 and values[0]==zone:
            x = float(values[1])
            if math.isfinite(x):
                return x
    raise ValueError("Missing integral: "+name)


def evaluate(cfg, log, info):
    if re.search(r"invalid command|Please answer|Mesh check failed|^Error:|floating point exception|non-positive volume",log,re.I|re.M):
        raise ValueError("Fluent reported a mesh, journal or solver error")
    if "Auto-Transcript Stop Time" not in log:
        raise ValueError("Fluent did not close cleanly")
    keys = ["continuity","x-velocity","y-velocity","z-velocity","energy"]
    if cfg["viscous"]=="sst":
        keys += ["k","omega"]
    rows = []
    for line in log.splitlines():
        cols = line.split()
        if len(cols)==len(keys)+3 and cols[0].isdigit() and ":" in cols[-2]:
            rows.append([int(cols[0])]+[float(x) for x in cols[1:-2]])
    if not rows or not all(math.isfinite(x) for row in rows for x in row):
        raise ValueError("Missing or invalid residual history")
    mi,mo = (integral("mass-"+s,s) for s in ("inlet","outlet"))
    pin,pout = (integral("pressure-"+s,s) for s in ("inlet","outlet"))
    if mi<=0 or mo>=0:
        raise ValueError("Expected positive inlet and negative outlet mass flow")
    meshvol = float(re.search(r"total volume \(m3\):\s+([\d.eE+-]+)",log)[1])*1e9
    if abs(meshvol/info["volumeMm3"]-1)>.03:
        raise ValueError("Mesh and STEP fluid volumes differ by more than 3%")
    density = 998.2 if cfg["fluid"]=="water-liquid" else 1.225
    expected = density*cfg["velocityMS"]*math.pi*(info["diameterMm"]/2000)**2
    if abs(mi/expected-1)>.035:
        raise ValueError("Inlet mass flow disagrees with specified velocity, density or diameter")
    residuals = dict(zip(keys,rows[-1][1:]))
    residual_ok = all(x <= min(cfg["residual"],1e-6 if name=="energy" else 1)
                      for name,x in residuals.items())
    imbalance = 100*abs(mi+mo)/mi
    ok = residual_ok and imbalance <= cfg["massTolerancePercent"]
    result = dict(**info,meshVolumeMm3=meshvol,iterations=rows[-1][0],residuals=residuals,
                  pressureInPa=pin,pressureOutPa=pout,pressureDropPa=pin-pout,
                  inletKgS=mi,outletKgS=mo,massImbalancePercent=imbalance,converged=ok,
                  wallYPlus=integral("yplus","pipe-wall") if "k" in keys else None)
    return result, rows


def main(fluent,wb,nx):
    cfg = json.loads(Path("settings.json").read_text())
    if not Path("pipe.step").exists():
        progress("NX 10: exporting pipe STEP")
        run_program([nx,str(Path("elbow.vb").resolve())],240)
    progress("Extracting internal flow volume")
    parts,axis,r,info = extract("pipe.step",cfg["inletCenterMm"])
    grid = sweep(parts,axis,r,cfg["mesh"])
    info["cells"] = write_mesh(*grid[:2])
    progress("Solving "+str(info["cells"])+" hexahedra in Fluent 2023 R1")
    Path("run.jou").write_text(journal(cfg),encoding="ascii")
    run_program([fluent,"3ddp","-g","-t2","-i","run.jou"],3600,fluent=True)
    transcript, = Path.cwd().glob("*.trn")
    result,rows = evaluate(cfg,transcript.read_text(errors="replace"),info)
    progress("Generating plots from the Fluent nodal field")
    from flow_report import report
    report(cfg,result,rows,grid)
    progress("Saving and reopening Workbench project")
    link_project(wb)
    Path("results.json").write_text(json.dumps(result,indent=2,allow_nan=False))
    progress("Finished. Check converged before using results.")


def link_project(wb):
    run_program([wb,"-B","-R",str(Path("link.wbjn").resolve())],300)
    refs = Path("linked.txt").read_text().splitlines()
    if len(refs)<3 or any("FileReference" not in ref for ref in refs[1:3]):
        raise ValueError("Missing Workbench Setup or Solution file")
    for file in ["flow.cas.h5","flow.dat.h5"]:
        copy = Path("fluent_files","user_files",file)
        if copy.stat().st_size!=Path(file).stat().st_size or not copy.stat().st_size:
            raise ValueError("Incomplete Workbench input: "+file)


if __name__=="__main__":
    try:
        main(*sys.argv[1:])
    except Exception:
        if not Path("failure.txt").exists():
            Path("failure.txt").write_text(traceback.format_exc(),encoding="utf-8")
        raise
