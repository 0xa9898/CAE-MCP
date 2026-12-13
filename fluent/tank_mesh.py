"""Body-fitted mesh for a horizontal open U-section with a straight and a quarter turn.
All CAD coordinates in mm. s increases from the closed end towards the outlet.
"""
from math import pi, ceil
from pathlib import Path

import gmsh
import numpy as np


def inspect(path):
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal",0)
        gmsh.option.setString("Geometry.OCCTargetUnit","MM")
        model = gmsh.model
        occ = model.occ
        bodies = occ.importShapes(str(path))
        occ.synchronize()
        faces = model.getEntities(2)
        if len(bodies)!=1 or bodies[0][0]!=3 or len(faces)!=14:
            raise ValueError("Expected one unfilleted 14-face quarter-turn trough")
        planes = []
        circles = []
        for _,f in faces:
            box = np.array(model.getBoundingBox(2,f)).round(5)
            kind = model.getType(2,f)
            if kind == "Plane":
                planes.append((box,occ.getMass(2,f)))
            elif kind == "Cylinder":
                circles.append(box)
        if len(planes)!=10 or len(circles)!=4:
            raise ValueError("Expected four cylindrical walls")
        x0,y0,z0,x1,y1,z1 = np.round(model.getBoundingBox(*bodies[0]),5)
        if abs(z0)>1e-4:
            raise ValueError("Place underside on Z=0")
        # For this orientation each bend runs from -X to -Y about the same center.
        if any(abs(b[3]-x1)>1e-4 or abs(b[4]-y0-x1+x0)>1e-4 or
               abs(b[3]-b[0]-b[4]+b[1])>1e-4 or abs(b[5]-z1)>1e-4 for b in circles):
            raise ValueError("Expected a 90-degree outlet facing +X with the straight along -Y")
        outer, left, right, inner = sorted(circles,key=lambda b:b[0])
        side = left[0]-outer[0]
        width = right[0]-left[0]
        center = (left[0]+right[0])/2
        radius = x1-center
        floor = left[2]
        seam = left[4]
        straight = y1-side-seam
        length = straight+radius*pi/2
        floor_area = width*length
        volume = (width+2*side)*(length+side)*z1-floor_area*(z1-floor)
        if (min(side,width,floor,z1-floor,straight,radius-width/2-side-5)<=0
            or abs(inner[0]-right[0]-side)>1e-4 or abs(right[2]-floor)>1e-4
            or not np.isclose(occ.getMass(*bodies[0]),volume,rtol=1e-5)
            or not any(np.allclose(b,[left[0],left[1],floor,x1,y1-side,floor],atol=1e-4)
                       and abs(area-floor_area)<.01 for b,area in planes)):
            raise ValueError("Unsupported cross section, end walls, dimensions or orientation")
        return dict(x=center,y=y1-side,radius=radius,straight=straight,length=length,
                    width=width,side=side,floor=floor,rim=z1,area=floor_area)
    finally:
        gmsh.finalize()


def position(g,s,u):
    a = np.clip((s-g["straight"])/g["radius"],0,pi/2)
    x = g["x"]+g["radius"]-(g["radius"]-u)*np.cos(a)+np.maximum(0,s-g["length"])
    y = g["y"]-np.minimum(s,g["straight"])-(g["radius"]-u)*np.sin(a)
    return x,y


def spaced(*segments):
    edges = [segments[0]]
    for end,step in segments[1:]:
        if end > edges[-1]:
            edges.extend(np.linspace(edges[-1],end,ceil((end-edges[-1])/step)+1)[1:])
    return np.array(edges)


def mesh(c,g):
    dx = c["cellMm"]
    w,t,b,h = g["width"]/2,g["side"],g["floor"],g["rim"]
    L,S = g["length"],g["straight"]
    depth = c["initialDepthMm"]
    if not (0 <= depth <= h-b) or min(w,c["offsetMm"],S-c["offsetMm"]) < c["diameterMm"]/2:
        raise ValueError("Initial water or droplet outside channel")
    if h-b >= min(c["heightMm"],3.):
        raise ValueError("Need clearance above the rim and a resolvable section")
    if min(b,t,h-b)<2*dx or c["diameterMm"]<6*dx:
        raise ValueError("Refine mesh for section thickness or drop")
    if any(0<value<dx/2 for value in (depth,h-b-depth)):
        raise ValueError("Initial level would produce a thin layer. Refine cellMm")
    end = min(S,c["offsetMm"]+5)
    s = spaced(-t-5,(-t,2*dx),(0,dx),(end,dx),(S,2.5*dx),(L,2.5*dx),(L+6,1.5*dx))
    u = spaced(-w-t-5,(-w-t,2*dx),(-w,dx),(w,dx),(w+t,dx),(w+t+5,2*dx))
    z = spaced(0,(b,dx),(b+depth,dx),(h,dx),(b+3+c["diameterMm"],dx),(b+6+c["diameterMm"],2*dx))
    if (len(s)-1)*(len(u)-1)*(len(z)-1)>600000:
        raise ValueError("Mesh exceeds allocation limit")
    si,ui,zi = np.meshgrid(s,u,z,indexing="ij")
    x,y = position(g,si,ui)
    xyz = np.stack([x,y,zi],axis=-1)
    center = lambda a:(a[1:]+a[:-1])/2
    sc,uc,zc = np.meshgrid(center(s),center(u),center(z),indexing="ij")
    footprint = (sc>=-t)&(sc<L)&(abs(uc)<w+t)
    channel = (sc>=0)&(sc<L)&(abs(uc)<w)
    fluid = ~footprint | (zc>h) | (channel & (zc>b))
    count = int(fluid.sum())
    if count>400000:
        raise ValueError("More than 400000 cells. Increase cellMm")
    # Hex centroids and volumes from the exact planar trapezoids of the sweep.
    quad = np.stack([xyz[:-1,:-1,0,:2],xyz[1:,:-1,0,:2],xyz[1:,1:,0,:2],xyz[:-1,1:,0,:2]],axis=2)
    nxt = np.roll(quad,-1,axis=2)
    cross = quad[...,0]*nxt[...,1]-quad[...,1]*nxt[...,0]
    area = cross.sum(axis=2)/2
    xy = ((quad+nxt)*cross[...,None]).sum(axis=2)/(6*area[...,None])
    centers = np.stack([np.broadcast_to(xy[:,:,j,None],fluid.shape) for j in (0,1)]+[zc],axis=-1)
    vol = area[...,None]*np.diff(z)
    if vol.min()<=0:
        raise ValueError("Invalid hexahedra")
    np.savez("grid.npz",centers=centers[fluid],vol=vol[fluid],s=sc[fluid],u=uc[fluid],
             shape=fluid,sEdges=s,uEdges=u,zEdges=z)
    pool = channel & (zc>b) & (zc<b+depth)
    write_hex(xyz,fluid,pool)
    return count


def write_hex(xyz,fluid,pool):
    ids = np.zeros(fluid.shape,dtype=int)
    dry = fluid & ~pool
    ids[dry] = np.arange(1,dry.sum()+1)
    ids[pool] = dry.sum()+np.arange(1,pool.sum()+1)
    ids = np.pad(ids,1)
    nodes = np.zeros(xyz.shape[:3],dtype=int)
    # Cyclic coordinates (s,u,z) form a right-handed frame.
    groups = {"pp":[],"base":[],"air":[],"inside":[]}
    offsets = np.eye(3,dtype=int)
    for axis,n in enumerate(offsets):
        a,b = offsets[(axis+1)%3],offsets[(axis+2)%3]
        for sign in (1,-1):
            neighbor = np.roll(ids,-sign,axis=axis)[1:-1,1:-1,1:-1]
            mask = fluid if sign==1 else fluid & (neighbor==0)
            index = np.array(np.nonzero(mask)).T
            start = index+(n if sign==1 else 0)
            corners = np.stack([start,start+a,start+a+b,start+b],axis=1)
            if sign==1:
                corners = corners[:,::-1]
            keys = np.ravel_multi_index(corners.transpose(2,0,1),nodes.shape)
            nodes.flat[keys] = 1
            rows = np.column_stack([keys,ids[1:-1,1:-1,1:-1][mask],neighbor[mask]])
            internal = rows[:,5]!=0
            exterior = (start[:,axis]==(fluid.shape[axis] if sign==1 else 0))
            groups["inside"].append(rows[internal])
            groups["pp"].append(rows[~internal & ~exterior])
            groups["air" if axis==2 and sign==1 else "base"].append(rows[exterior])
    points = xyz[nodes>0]*.001
    nodes[nodes>0] = np.arange(1,len(points)+1)
    nf = sum(len(a) for group in groups.values() for a in group)
    with Path("tank.msh").open("w",encoding="ascii") as f:
        def line(s):
            f.write(s+"\n")
        line('(0 "Open bent trough, SI")\n(2 3)')
        line(f'(10 (0 1 {len(points):x} 0 3))\n(12 (0 1 {fluid.sum():x} 0))\n(13 (0 1 {nf:x} 0))')
        line(f'(10 (1 1 {len(points):x} 1 3)(')
        np.savetxt(f,points,fmt="%.13g")
        line(f'))\n(12 (2 1 {dry.sum():x} 1 4))')
        if pool.any():
            line(f'(12 (7 {dry.sum()+1:x} {fluid.sum():x} 1 4))')
        first = 1
        zones = ["2 fluid fluid-zone"]
        if pool.any():
            zones.append("7 fluid pool")
        for tag,(name,group) in enumerate(groups.items(),3):
            bc,kind = {"inside":(2,"interior"),"air":(5,"pressure-outlet")}.get(name,(3,"wall"))
            rows = np.vstack(group)
            last = first+len(rows)-1
            line(f'(13 ({tag} {first:x} {last:x} {bc:x} 4)(')
            rows[:,:4] = nodes.flat[rows[:,:4]]
            np.savetxt(f,rows,fmt="%x")
            line('))')
            first = last+1
            zones.append(f"{tag} {kind} {name}")
        for zone in zones:
            line("(45 ("+zone+")())")
