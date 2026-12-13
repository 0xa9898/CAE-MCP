"""Fluent 23.1 journal for periodic, already detached water drops."""
import math


def schedule(c):
    period = round(1e6/c["frequencyHz"])
    for n in range(c["dropCount"]):
        start = n*period
        yield start,n+1,0,0
        t = 0
        end = c["tailMs"]*1000 if n==c["dropCount"]-1 else period
        while t < end:
            fine = t < 20000
            sample = (c["sampleMs"] if fine else c["intervalMs"])*1000
            dt = c["timeStepUs"] if fine else c["relaxStepUs"]
            block = min(sample, end-t, 20000-t if fine else end-t)
            steps = math.ceil(block/dt)
            t += block
            yield start+t,n+1,steps,block/steps


def export(name):
    return f"/file/export/ascii {name}.csv () yes pressure x-velocity y-velocity z-velocity phase-2-vof () yes"


def release(c,g):
    gap = min(3.,c["heightMm"])
    speed = math.sqrt(2*9.81*(c["heightMm"]-gap)/1000)
    return g["x"],g["y"]-c["offsetMm"],g["floor"]+gap+c["diameterMm"]/2,speed


def journal(c,g):
    x,y,z,v = release(c,g)
    center = f"{x/1000} {y/1000} {z/1000}"
    r = c["diameterMm"]/2000
    setup = f"""/file/read-case tank.msh
/define/models/viscous/laminar yes
/define/models/unsteady-1st-order? yes
/mesh/check
/define/models/multiphase/model vof
/define/materials/copy fluid water-liquid
/define/operating-conditions/gravity yes 0 0 -9.81
/define/phases/set-domain-properties/phase-domains/phase-2 material yes water-liquid
/define/phases/set-domain-properties/interaction-domain/forces/surface-tension/sfc-tension-coeff yes constant 0.0728
/define/phases/set-domain-properties/interaction-domain/forces/surface-tension/sfc-modeling? yes
/define/phases/set-domain-properties/interaction-domain/forces/surface-tension/wall-adhesion? yes
/define/boundary-conditions/wall pp mixture no no no {c["contactAngleDeg"]}
/solve/cell-registers/add drop type sphere center {center} radius {r} q q
/solve/cell-registers/add momentum type sphere center {center} radius {r+c['cellMm']*.0005} q q
/solve/initialize/initialize-flow"""
    lines = [setup]
    if c["initialDepthMm"]:
        lines.append("/solve/patch phase-2 pool () () mp 1")
    for i,(_,n,steps,dt) in enumerate(schedule(c)):
        if not steps:
            lines += ["/solve/patch phase-2 () drop () mp 1",
                      f"/solve/patch mixture () momentum () z-velocity yes {-v}"]
        else:
            lines += [f"/solve/set/time-step {dt*1e-6:.14g}",
                      f"/solve/dual-time-iterate {steps} {c['iterations']}"]
        lines.append(export(f"tank{i:05d}"))
    return "\n".join(lines+["/file/write-case-data flow.cas.h5","/exit yes",""])
