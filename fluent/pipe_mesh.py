"""Recover the bore of a circular tube from STEP and sweep a conformal O-grid."""
from math import ceil, pi
from pathlib import Path

import gmsh
import numpy as np


def unit(v):
    n = np.linalg.norm(v)
    if n < 1e-8:
        raise ValueError("Degenerate centerline")
    return v / n


def extract(source, inlet):
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        return extract_occ(source, inlet)
    finally:
        gmsh.finalize()


def extract_occ(source, inlet):
    model = gmsh.model
    occ = model.occ
    solids = occ.importShapes(str(source))
    occ.synchronize()
    if len(solids) != 1 or solids[0][0] != 3:
        raise ValueError("Expected one solid pipe wall in STEP")
    ports, walls, circles = [], {}, {}
    for _, f in model.getBoundary(solids, oriented=False):
        loops = occ.getCurveLoops(f)[1]
        rings = []
        for loop in loops:
            for tag in loop:
                edge = abs(int(tag))
                if model.getType(1, edge) != "Circle":
                    continue
                lo, hi = model.getParametrizationBounds(1, edge)
                if abs(float((hi-lo)[0])-2*pi) > 1e-5:
                    continue
                center = np.array(occ.getCenterOfMass(1, edge))
                radius = occ.getMass(1, edge)/(2*pi)
                circles[edge] = (center, radius)
                rings.append(edge)
        if len(loops) == 2 and model.getType(2, f) == "Plane" and len(rings) == 2:
            e, outer = sorted(rings, key=lambda x: circles[x][1])
            if np.linalg.norm(circles[e][0]-circles[outer][0]) > 1e-4:
                raise ValueError("Nonconcentric pipe end")
            ports.append((e, unit(model.getNormal(f, [0., 0.]))))
        elif len(rings) == 2 and len(set(rings)) == 2:
            walls[f] = set(rings)
    if len(ports) != 2:
        raise ValueError("Expected two flat annular ends with unsplit circular rims")
    ports.sort(key=lambda p: np.linalg.norm(circles[p[0]][0]-inlet))
    (start, n0), (end, n1) = ports
    if np.linalg.norm(circles[start][0]-inlet) > .01:
        raise ValueError("inletCenterMm must match a port center within 0.01 mm")
    edges, bore = [start], []
    while edges[-1] != end:
        choices = [f for f, pair in walls.items() if edges[-1] in pair and f not in bore]
        if len(choices) != 1:
            raise ValueError("Unconnected or branching inner wall")
        bore.append(choices[0])
        edges.append(next(iter(walls[choices[0]] - {edges[-1]})))
    r = circles[start][1]
    if any(abs(circles[e][1]-r) > 1e-5 for e in edges):
        raise ValueError("Only constant diameter pipes are supported")
    centers = np.array([circles[e][0] for e in edges])
    # Every supported wall patch spans two circular sections. Infer its
    # tangent circular arc from the chord and the incoming tangent.
    tangent = -n0
    parts = []
    for f, a, b in zip(bore, centers[:-1], centers[1:]):
        chord = b-a
        along = np.dot(chord, tangent)
        lateral = chord-along*tangent
        if along <= 1e-7:
            raise ValueError("Invalid tube direction or bend of 180 degrees or more")
        if np.linalg.norm(lateral) < 1e-6:
            length, angle, normal = along, 0., np.zeros(3)
        else:
            normal = unit(lateral)
            angle = 2*np.arctan2(np.linalg.norm(lateral), along)
            bend = np.linalg.norm(chord)/(2*np.sin(angle/2))
            if bend <= r*1.05:
                raise ValueError("Bend radius too small for sweep")
            length = bend*angle
        if not np.isclose(occ.getMass(2, f), 2*pi*r*length, rtol=1e-5):
            raise ValueError("STEP wall differs from a circular tube sweep")
        parts.append((a, tangent, normal, angle, length))
        tangent = np.cos(angle)*tangent + np.sin(angle)*normal
    if np.linalg.norm(tangent-n1) > 1e-5:
        raise ValueError("Exit tangent differs from STEP")
    bends = [p for p in parts if p[3]]
    if len(bends)>1:
        raise ValueError("Expected a straight pipe or one planar circular bend")
    axis = unit(np.cross(bends[0][1], bends[0][2])) if bends else unit(np.cross(tangent, np.eye(3)[np.argmin(abs(tangent))]))
    caps = [occ.addPlaneSurface([occ.addCurveLoop([e])]) for e in (start,end)]
    domain = occ.addVolume([occ.addSurfaceLoop(bore+caps, sewing=True)])
    occ.remove(solids, recursive=True)
    occ.synchronize()
    volume = occ.getMass(3,domain)
    length = sum(p[-1] for p in parts)
    if not np.isclose(volume,pi*r*r*length,rtol=1e-5):
        raise ValueError("Extracted volume differs from the swept bore")
    gmsh.write("fluid.step")
    return parts, axis, r, dict(volumeMm3=volume, diameterMm=2*r, lengthMm=length,
                                inletMm=centers[0].tolist(),outletMm=centers[-1].tolist(),
                                bendsDeg=[float(np.degrees(p[3])) for p in bends])


def section(radius, mesh):
    n, layers = mesh["quarterCells"], mesh["layers"]
    heights = mesh["firstLayerMm"]*mesh["growth"]**np.arange(layers)
    if heights.sum() >= .38*radius:
        raise ValueError("Boundary layers occupy too much of the bore radius")
    grid = np.linspace(-.38*radius, .38*radius, n+1)
    xy = np.array([[x,y] for y in grid for x in grid])
    core = np.arange((n+1)**2).reshape((n+1,n+1))
    quads = [[i,i+1,i+n+2,i+n+1] for i in core[:-1,:-1].ravel()]
    last = np.r_[core[0,:-1],core[:-1,-1],core[-1,:0:-1],core[:0:-1,0]]
    angle = np.linspace(-.75*pi,1.25*pi,4*n,endpoint=False)
    radial = np.stack([np.cos(angle),np.sin(angle)],axis=1)
    inner = (radius-heights.sum())*radial
    rings = [xy[last]+t*(inner-xy[last]) for t in np.linspace(0,1,n//2+2)[1:]]
    rings += [(radius-d)*radial for d in np.r_[np.cumsum(heights)[:-1][::-1],0]]
    for ring in rings:
        next_ring = len(xy)+np.arange(len(ring))
        quads.extend(zip(last,next_ring,np.roll(next_ring,-1),np.roll(last,-1)))
        xy = np.vstack([xy,ring])
        last = next_ring
    return xy,np.asarray(quads,dtype=int)


def sweep(parts, axis, radius, mesh):
    xy, quads = section(radius,mesh)
    xyz, station, vectors = [], [], []
    offset = 0.
    counts = [max(2,ceil(length/mesh["axialMm"]),ceil(angle/.10)) for _,_,_,angle,length in parts]
    if sum(counts)*len(quads) > 500000:
        raise ValueError("Exceeds 500000 cells, increase axialMm or reduce quarterCells")
    for (start, tangent, normal, angle, length),count in zip(parts,counts):
        for i in range(0 if not xyz else 1,count+1):
            t = i/count
            a = t*angle
            center = start+length*t*tangent if not angle else start+length/angle*(
                np.sin(a)*tangent+(1-np.cos(a))*normal)
            direction = np.cos(a)*tangent+np.sin(a)*normal
            side = np.cross(axis,direction)
            xyz.append(center+xy[:,0:1]*side+xy[:,1:2]*axis)
            station.append(offset+t*length)
            vectors.append([center, direction, side])
        offset += length
    return np.array(xyz)*.001,quads,np.array(station),np.array(vectors),xy


def write_mesh(xyz, quads):
    # Fluent ASCII face-based format. A face normal points into its first cell.
    nz, nn, _ = xyz.shape
    nq = len(quads)
    nc = (nz-1)*nq
    edges = {}
    for j,q in enumerate(quads.tolist(),1):
        for a,b in zip(q,q[1:]+q[:1]):
            key = tuple(sorted((a,b)))
            if key in edges:
                edges[key][3] = j
            else:
                edges[key] = [a,b,j,0]
    wall = [v for v in edges.values() if v[3]==0]
    inside = [v for v in edges.values() if v[3]]
    nw = len(wall)*(nz-1)
    nf = (nz-1)*len(edges)+nz*nq
    with Path("pipe.msh").open("w",encoding="ascii") as f:
        def line(text):
            f.write(text+"\n")
        line('(0 "CAE-MCP circular tube, dimensions in meters")')
        line('(2 3)')
        line(f'(10 (0 1 {nz*nn:x} 0 3))\n(12 (0 1 {nc:x} 0))\n(13 (0 1 {nf:x} 0))')
        line(f'(10 (1 1 {nz*nn:x} 1 3)(')
        np.savetxt(f,xyz.reshape(-1,3),fmt="%.13g")
        line('))')
        line(f'(12 (2 1 {nc:x} 1 4))')
        def zone(tag,lo,hi,bc):
            line(f'(13 ({tag} {lo:x} {hi:x} {bc:x} 4)(')
        def face(nodes,c0,c1):
            line("%x %x %x %x %x %x" % (*nodes,c0,c1))
        zone(3,1,nq,10)
        for j,q in enumerate(quads+1,1):
            face(q,j,0)
        line('))')
        zone(4,nq+1,2*nq,5)
        for j,q in enumerate(quads[:,::-1]+1+(nz-1)*nn,1):
            face(q,nc-nq+j,0)
        line('))')
        for group in (wall,inside):
            if group is wall:
                zone(5,2*nq+1,2*nq+nw,3)
            else:
                zone(6,2*nq+nw+1,nf,2)
                for z in range(1,nz-1):
                    for j,q in enumerate(quads+1+z*nn,1):
                        face(q,z*nq+j,(z-1)*nq+j)
            for z in range(nz-1):
                for a,b,l,r in group:
                    u,v = z*nn+a+1,z*nn+b+1
                    face([u,u+nn,v+nn,v],z*nq+l,z*nq+r if r else 0)
            line('))')
        for zone in ["2 fluid fluid-zone","3 velocity-inlet inlet","4 pressure-outlet outlet","5 wall pipe-wall","6 interior inside"]:
            line("(45 ("+zone+")())")
    return nc
