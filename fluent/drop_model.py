"""Structured Fluent mesh. X is height above the plate, Y is radius."""
import math
from pathlib import Path


def grid(cfg):
    h, d, dx = cfg["gapMm"], cfg["diameterMm"], cfg["cellMm"]
    nx = math.ceil((h+2.5*d)/dx)
    ny = math.ceil(2.5*d/dx)
    k = cfg["nearWallLayers"]
    x = [i*dx/2 for i in range(2*k)] + [i*dx for i in range(k,nx+1)]
    return x, ny


def make_mesh(cfg):
    x, ny = grid(cfg)
    nx, dx = len(x)-1, cfg["cellMm"]
    if nx*ny > 100000:
        raise ValueError("More than 100000 cells. Increase cellMm.")
    def node(i,j):
        return 1+i+j*(nx+1)
    def cell(i,j):
        return 1+i+j*nx
    with Path("drop.msh").open("w",encoding="ascii") as f:
        def line(s):
            f.write(s+"\n")
        def edge(a,b,c,n=0):
            line("%x %x %x %x" % (a,b,c,n))
        nodes, cells, faces = (nx+1)*(ny+1), nx*ny, 2*nx*ny+nx+ny
        line('(0 "Axisymmetric droplet. Distances in m")')
        line('(2 2)')
        line(f'(10 (0 1 {nodes:x} 0 2))\n(12 (0 1 {cells:x} 0))\n(13 (0 1 {faces:x} 0))')
        line(f'(10 (1 1 {nodes:x} 1 2)(')
        for j in range(ny+1):
            for i in range(nx+1):
                line(f"{x[i]*.001:.12g} {j*dx*.001:.12g}")
        line('))')
        line(f'(12 (2 1 {cells:x} 1 3))')
        line(f'(13 (3 1 {nx:x} 25 2)(')
        for i in range(nx):
            edge(node(i,0),node(i+1,0),cell(i,0))
        line('))')
        line(f'(13 (4 {nx+1:x} {nx+ny:x} 3 2)(')
        for j in range(ny):
            edge(node(0,j+1),node(0,j),cell(0,j))
        line('))')
        line(f'(13 (5 {nx+ny+1:x} {2*(nx+ny):x} 3 2)(')
        for i in range(nx):
            edge(node(i+1,ny),node(i,ny),cell(i,ny-1))
        for j in range(ny):
            edge(node(nx,j),node(nx,j+1),cell(nx-1,j))
        line('))')
        line(f'(13 (6 {2*(nx+ny)+1:x} {faces:x} 2 2)(')
        for j in range(1,ny):
            for i in range(nx):
                edge(node(i,j),node(i+1,j),cell(i,j),cell(i,j-1))
        for j in range(ny):
            for i in range(1,nx):
                edge(node(i,j),node(i,j+1),cell(i-1,j),cell(i,j))
        line('))')
        for zone in ("2 fluid fluid","3 axis axis","4 wall plate","5 wall chamber","6 interior inside"):
            line("(45 ("+zone+")())")
    return nx,ny


def steps(cfg):
    return round(cfg["durationMs"]*1000/cfg["timeStepUs"])


def snapshots(cfg):
    return [*range(0, steps(cfg), cfg["frameEvery"]), steps(cfg)]


def export(name):
    return f"/file/export/ascii {name}.csv () yes pressure axial-velocity radial-velocity phase-2-vof phase-2-density () yes"


def journal(cfg):
    radius = cfg["diameterMm"]/2000
    center = cfg["gapMm"]/1000 + radius
    setup = f"""/file/read-case drop.msh
/define/models/viscous/laminar yes
/define/models/unsteady-1st-order? yes
/define/models/axisymmetric? yes
/mesh/check
/define/models/multiphase/model vof
/define/materials/copy fluid water-liquid
/define/operating-conditions/gravity yes -{cfg['gravityMS2']}
/define/phases/set-domain-properties/phase-domains/phase-2 material yes water-liquid
/define/phases/set-domain-properties/interaction-domain/forces/surface-tension/sfc-tension-coeff yes constant {cfg['surfaceTensionNm']}
/define/phases/set-domain-properties/interaction-domain/forces/surface-tension/sfc-modeling? yes
/define/phases/set-domain-properties/interaction-domain/forces/surface-tension/wall-adhesion? yes
/define/boundary-conditions/wall plate mixture no no no {cfg['contactAngleDeg']}
/solve/cell-registers/add drop type sphere center {center} 0 radius {radius} q q
/solve/initialize/initialize-flow
/solve/patch phase-2 () drop () mp 1
/solve/set/time-step {cfg['timeStepUs']/1e6}"""
    commands = [setup]
    previous = 0
    for step in snapshots(cfg):
        if step:
            commands.append(f"/solve/dual-time-iterate {step-previous} {cfg['maxIterations']}")
        commands.append(export(f"frame{step:05d}"))
        previous = step
    return "\n".join(commands+["/file/write-case-data flow.cas.h5","/exit yes",""])
