"""Check every physical step, and integrate each exported axisymmetric cell field."""
import csv
from pathlib import Path
import re

import numpy as np

from drop_model import grid, steps, snapshots


def write_csv(name, rows):
    with open(name, "w", encoding="ascii", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def residuals(cfg, log):
    if re.search(r"invalid command|error:|floating point exception|divergence detected|"
                 r"mesh check failed|non-positive volume|interrupt occurred", log, re.I):
        raise ValueError("Fluent reported an error. Inspect the transcript.")
    rows, last = [], None
    for line in log.splitlines():
        match = re.match(r"^\s*\d+\s+([0-9.eE+-]+)\s+([0-9.eE+-]+)\s+([0-9.eE+-]+)\s+\d+:", line)
        if match:
            last = list(map(float, match.groups()))
        match = re.search(r"Flow time =\s*([\d.eE+-]+)s,\s*time step =\s*(\d+)", line)
        if match:
            t, step = float(match[1]), int(match[2])
            if not last or step != len(rows)+1 or not np.all(np.isfinite(last)) or not np.isclose(
                    t, step*cfg["timeStepUs"]/1e6, rtol=1e-5, atol=1e-10):
                raise ValueError("Missing residuals or inconsistent time at step "+str(step))
            rows.append(dict(step=step, timeMs=t*1000, continuity=last[0],
                             axial=last[1], radial=last[2], maximum=max(last)))
            last = None
    if len(rows) != steps(cfg):
        raise ValueError(f"Completed {len(rows)} of {steps(cfg)} steps")
    return rows


def field(cfg, path):
    x, ny = grid(cfg)
    nx = len(x)-1
    with Path(path).open(encoding="ascii") as f:
        headers = [s.strip() for s in f.readline().split(",")]
        data = np.loadtxt(f, delimiter=",", ndmin=2)
    if data.shape != (nx*ny, len(headers)) or not np.isfinite(data).all():
        raise ValueError(f"Invalid cell count or nonfinite values in {path}")
    # Order by physical coordinates. Cell IDs may change after a restart.
    xc, yc = (data[:, headers.index(key)]*1000 for key in ("x-coordinate", "y-coordinate"))
    order = np.lexsort((xc, yc))
    if not (np.allclose(xc[order].reshape(ny,nx), x[:-1]+np.diff(x)/2) and
            np.allclose(yc[order].reshape(ny,nx), (np.arange(ny)[:,None]+.5)*cfg["cellMm"])):
        raise ValueError("Unexpected cell centers in "+str(path))
    a, rho, u, v, p = (data[order,headers.index(key)].reshape(ny,nx) for key in
                        ("phase-2-vof","phase-2-density","axial-velocity","radial-velocity","pressure"))
    if a.min() < -1e-6 or a.max() > 1.000001 or not np.any(a > 0) or not np.allclose(rho, 998.2):
        raise ValueError("Check liquid fraction and water material in "+str(path))
    return a, rho, u, v, p


def metrics(cfg, step, fields):
    x, ny = grid(cfg)
    dx = np.diff(x)
    dr = cfg["cellMm"]
    r = (np.arange(ny)+.5)[:,None]*dr
    a, rho, u, v, p = fields
    volume = 2*np.pi*r*dr*dx*a
    mass = volume*rho/1000  # mm³ * kg/m³ to mg
    wet = np.flatnonzero(a[:,0] >= .5)
    return dict(step=step, timeMs=step*cfg["timeStepUs"]/1000, volumeMm3=float(volume.sum()),
                massMg=float(mass.sum()), heightMm=float((mass*(x[:-1]+dx/2)).sum()/mass.sum()),
                downwardMS=float(-(mass*u).sum()/mass.sum()),
                wetDiameterMm=float(2*dr*(wet[-1]+1)) if wet.size else 0.,
                peakSpeedMS=float(np.hypot(u,v).max()), peakGaugePa=float(p.max()))


def evaluate(cfg, log):
    rows = residuals(cfg, log)
    write_csv("residuals.csv", rows)
    history = [metrics(cfg, i, field(cfg, f"frame{i:05d}.csv")) for i in snapshots(cfg)]
    write_csv("history.csv", history)
    initial = history[0]
    theoretical = np.pi*cfg["diameterMm"]**3/6
    initial_error = 100*abs(initial["volumeMm3"]/theoretical-1)
    if initial_error > 5 or abs(initial["heightMm"]-cfg["gapMm"]-cfg["diameterMm"]/2) > cfg["cellMm"]:
        raise ValueError("Initial drop size or position does not match settings")
    drift = max(100*abs(r["massMg"]/initial["massMg"]-1) for r in history)
    missed = [r["step"] for r in rows if r["maximum"] > .001]
    contact = next((i for i,r in enumerate(history) if r["wetDiameterMm"] > 0), None)
    widest = max(history,key=lambda r:r["wetDiameterMm"])
    x, ny = grid(cfg)
    result = dict(cells=(len(x)-1)*ny, steps=len(rows), frames=len(history),
                  durationMs=history[-1]["timeMs"], initialVolumeMm3=initial["volumeMm3"],
                  initialErrorPercent=initial_error, maxMassDriftPercent=drift,
                  massConserved=drift <= cfg["massTolerancePercent"],
                  stepsAboveTolerance=len(missed), worstResidual=max(r["maximum"] for r in rows),
                  converged=not missed and drift <= cfg["massTolerancePercent"],
                  firstContactMs=history[contact]["timeMs"] if contact is not None else None,
                  lastDryMs=history[contact-1]["timeMs"] if contact else None,
                  maxWetDiameterMm=widest["wetDiameterMm"],
                  maxWetTimeMs=widest["timeMs"] if contact is not None else None,
                  finalHeightMm=history[-1]["heightMm"])
    return result, history
