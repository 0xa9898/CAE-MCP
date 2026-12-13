"""Map Fluent fields by cell center. Inventories use the volumes of the actual swept mesh."""
from pathlib import Path
import re

import numpy as np
from scipy.spatial import cKDTree

from tank_journal import schedule,release
from drop_results import write_csv


def residuals(c,log):
    if re.search(r"invalid command|error:|floating point exception|divergence detected|"
                 r"mesh check failed|non-positive volume|interrupt occurred|invalid velocity",log,re.I):
        raise ValueError("Fluent error in transcript")
    expected = []
    for end,_,count,dt in schedule(c):
        expected.extend((end-j*dt)/1000 for j in reversed(range(count)))
    rows = []
    last = None
    for line in log.splitlines():
        m = re.match(r"^\s*\d+\s+((?:[0-9.eE+-]+\s+){4})\d+:",line)
        if m:
            last = list(map(float,m[1].split()))
        step = re.search(r"Flow time =\s*([\d.eE+-]+)s,\s*time step =\s*(\d+)",line)
        if step:
            t = float(step[1])*1000
            i = int(step[2])
            if (i!=len(rows)+1 or i>len(expected) or not last or not np.isfinite(last).all() or
                    not np.isclose(t,expected[i-1],rtol=1e-5,atol=1e-7)):
                raise ValueError(f"Incorrect time or missing residuals at step {i}")
            rows.append(dict(step=i,timeMs=t,continuity=last[0],x=last[1],y=last[2],
                             z=last[3],maximum=max(last)))
            last = None
    if len(rows)!=len(expected):
        raise ValueError(f"Only {len(rows)} of {len(expected)} steps finished")
    return rows


class Grid:
    def __init__(self,g):
        with np.load("grid.npz") as data:
            self.xyz = data["centers"]
            self.v = data["vol"]
            self.s,self.u = data["s"],data["u"]
            self.shape = data["shape"]
            self.edges = tuple(data[k+"Edges"] for k in "suz")
        self.lookup = cKDTree(self.xyz)
        self.g = g
        self.basin = (self.s>=0)&(self.s<g["length"])&(abs(self.u)<g["width"]/2)
        self.end = self.s>=g["length"]
        self.side = ~self.end & ((abs(self.u)>g["width"]/2+g["side"]) | (self.s< -g["side"]))
        self.lip = ~(self.basin|self.side|self.end)
        self.below = self.basin & (self.xyz[:,2]<g["rim"])
        self.top = self.xyz[:,2]>self.edges[2][-2]
        self.guard = ((self.s<self.edges[0][1])|(self.s>self.edges[0][-2])|
                      (self.u<self.edges[1][1])|(self.u>self.edges[1][-2]))

    def read(self,path):
        with Path(path).open(encoding="ascii") as f:
            names = [s.strip() for s in f.readline().split(",")]
            data = np.loadtxt(f,delimiter=",",usecols=[names.index(k) for k in
                ("x-coordinate","y-coordinate","z-coordinate","phase-2-vof",
                 "x-velocity","y-velocity","z-velocity","pressure")])
        if data.shape!=(len(self.v),8) or not np.isfinite(data).all():
            raise ValueError(f"Invalid values or cell count in {path}")
        dist,idx = self.lookup.query(data[:,:3]*1000)
        if dist.max()>.0001 or len(np.unique(idx))!=len(idx):
            raise ValueError(f"Incorrect cell positions in {path}")
        values = np.empty((len(idx),5))
        values[idx] = data[:,3:]
        if values[:,0].min() < -1e-6 or values[:,0].max()>1.000001:
            raise ValueError("Unphysical water fraction")
        return values

    def inventory(self,fields):
        a = fields[:,0]
        water = self.v*a
        def amount(mask):
            return float(water[mask].sum())
        contact = self.basin & (a>=.5) & (self.xyz[:,2]<np.min(self.xyz[self.basin,2])+1e-6)
        return dict(totalMm3=float(water.sum()),channelMm3=amount(self.below),
                    aboveMm3=amount(self.basin & ~self.below),lipMm3=amount(self.lip),
                    endMm3=amount(self.end),sideMm3=amount(self.side),topMm3=amount(self.top),
                    limitMm3=amount(self.guard),meanDepthMm=amount(self.below)/self.g["area"],
                    wetFrontMm=float(self.s[contact].max(initial=0)),
                    maxSpeedMS=float(np.linalg.norm(fields[:,1:4],axis=1).max()))


def evaluate(c,g,grid,log):
    rows = residuals(c,log)
    write_csv("residuals.csv",rows)
    volume = np.pi*c["diameterMm"]**3/6
    initial = grid.v[grid.basin & (grid.xyz[:,2]<g["floor"]+c["initialDepthMm"])].sum()
    unit = volume/100
    history = []
    x,y,z,v = release(c,g)
    entry_ms = v/9.81*1000
    supplied = 0.
    max_error = 0.
    for i,(t,n,steps,dt) in enumerate(schedule(c)):
        fields = grid.read(f"tank{i:05d}.csv")
        r = grid.inventory(fields)
        added = 0.
        if not steps:
            added = r["totalMm3"]-(history[-1]["totalMm3"] if history else initial)
            if not .8*volume<=added<=1.2*volume:
                raise ValueError("Drop overlaps existing water or is unresolved. Check mesh and release height.")
            if not i:
                ball = np.linalg.norm(grid.xyz-[x,y,z],axis=1)<c["diameterMm"]/2+c["cellMm"]*1.5
                weights = grid.v[ball]*fields[ball,0]
                if weights.sum()<.95*added or abs(np.average(fields[ball,3],weights=weights)+v)>.1:
                    raise ValueError("Initial drop position or velocity failed verification")
            supplied += added
            max_error = max(max_error,100*abs(added/volume-1))
        drift = 100*(r["totalMm3"]-initial-supplied)/(initial+supplied)
        history.append(dict(index=i,drop=n,timeMs=t/1000,fromReleaseMs=entry_ms+t/1000,
                            injectedMm3=float(added),massDriftPercent=float(drift),**r))
    write_csv("history.csv",history)
    def first(key):
        return next((r["timeMs"] for r in history if r[key]>=unit),None)
    drift = max(abs(r["massDriftPercent"]) for r in history)
    missed = sum(row["maximum"]>.001 for row in rows)
    cap = g["area"]*(g["rim"]-g["floor"])
    return dict(geometry=g,cells=len(grid.v),frames=len(history),steps=len(rows),
                entrySpeedMS=v,entryDelayMs=entry_ms,landingXYmm=[x,y],
                capacityMm3=cap,nominalDropMm3=volume,nominalRateMm3S=volume*c["frequencyHz"],
                noLossEquivalentSeconds=cap/volume/c["frequencyHz"],initialMm3=float(initial),
                injectedMm3=float(supplied),maxDropErrorPercent=float(max_error),
                maxMassDriftPercent=drift,stepsAboveTolerance=missed,
                worstResidual=max(r["maximum"] for r in rows),
                converged=bool(not missed and drift<=1 and max_error<=5),
                thresholdMm3=unit,firstEndMs=first("endMm3"),firstSideMs=first("sideMm3"),
                reachedAirBoundary=first("topMm3") is not None,
                reachedCollectorBoundary=first("limitMm3") is not None,
                peakSideMm3=max(r["sideMm3"] for r in history),
                peakEndMm3=max(r["endMm3"] for r in history),
                peakFrontMm=max(r["wetFrontMm"] for r in history),final=history[-1]),history
