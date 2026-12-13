"""Center-plane contours and streamlines evaluated from Fluent nodal velocities."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import Normalize
from matplotlib.ticker import MaxNLocator
import numpy as np
from scipy.spatial import cKDTree, Delaunay


def read_nodes(xyz):
    with open("field.csv",encoding="ascii") as f:
        names = [x.strip() for x in next(csv.reader(f))]
        matrix = np.loadtxt(f,delimiter=",")
    if not np.isfinite(matrix).all() or matrix.shape[0] != xyz.size//3:
        raise ValueError("Invalid nodal export")
    dist,idx = cKDTree(matrix[:,1:4]).query(xyz)
    if dist.max()>max(1e-9,np.abs(xyz).max()*1e-8) or np.unique(idx).size!=len(matrix):
        raise ValueError("Fluent nodes differ from generated mesh")
    # Parallel Fluent may renumber nodes and reverse the requested column order.
    return {name:matrix[idx,names.index(name)] for name in
            ["pressure","velocity-magnitude","x-velocity","y-velocity","z-velocity","temperature"]}


def interpolate(tri, values, points):
    simplex = tri.find_simplex(points,tol=1e-8)
    if np.any(simplex<0):
        raise ValueError("Sample lies outside the tube")
    t = tri.transform[simplex]
    b = np.einsum("nij,nj->ni",t[:,:2],points-t[:,2])
    weights = np.c_[b,1-b.sum(axis=1)]
    return np.einsum("ni,nij->nj",weights,values[tri.simplices[simplex]])


def streamlines(data,s,frames,xy,r):
    # Integrate dx_perp/ds on each cross section. The scale factor accounts
    # for shorter trajectories on the inside of a bend. Stop at reverse flow.
    tri = Delaunay(xy)
    vel = np.stack([data[a+"-velocity"] for a in "xyz"],axis=-1)
    center,tangent,side = frames.transpose(1,0,2)
    axis = np.cross(tangent,side)
    curvature = (np.gradient(tangent,s,axis=0)*side).sum(axis=1)
    offsets = r*np.array([[x,y] for y in [-.42,0,.42] for x in np.linspace(-.78,.78,7)])
    active = np.ones(len(offsets),dtype=bool)
    paths, speeds = [], []
    def derivative(i,points):
        u = interpolate(tri,vel[i],points)
        axial = u@tangent[i]
        scale = (1-curvature[i]*points[:,0])/np.maximum(1e-10,axial)
        return np.c_[u@side[i],u@axis[i]]*scale[:,None],axial,np.linalg.norm(u,axis=1)
    for i in range(len(s)):
        slope,forward,speed = derivative(i,offsets)
        active &= forward>1e-8
        pts = center[i]+offsets[:,0:1]*side[i]+offsets[:,1:2]*axis[i]
        pts[~active] = np.nan
        paths.append(pts)
        speeds.append(speed)
        if i+1==len(s):
            break
        ds = s[i+1]-s[i]
        trial = offsets+ds*slope
        active &= tri.find_simplex(trial)>=0
        trial[~active]=0
        next_slope,_,_ = derivative(i+1,trial)
        offsets += .5*ds*(slope+next_slope)
        active &= tri.find_simplex(offsets)>=0
        offsets[~active]=0
    return np.array(paths),np.array(speeds)


def save(fig,name):
    fig.savefig(name+".png",dpi=160,bbox_inches="tight",pad_inches=.18,facecolor="white")
    plt.close(fig)


def report(cfg,result,rows,grid):
    xyz,_,s,frames,xy = grid
    data = read_nodes(xyz)
    result["peakVelocityMS"] = float(data["velocity-magnitude"].max())
    result["temperatureRangeK"] = [float(data["temperature"].min()),float(data["temperature"].max())]
    r = result["diameterMm"]/2
    center,tangent,side = frames.transpose(1,0,2)
    axis = np.cross(tangent[0],side[0])
    base = np.array([tangent[0],side[0]]).T
    # Even quarter-cell counts place a full row of nodes in the bend plane.
    mid = np.where(abs(xy[:,1])<1e-8*r)[0]
    mid = mid[np.argsort(xy[mid,0])]
    if not np.allclose(xy[mid[[0,-1]],0],[-r,r]):
        raise ValueError("No diametral plane in mesh")
    plane = (xyz[:,mid]*1000-center[0])@base
    plt.rcParams.update({"font.size":10,"axes.edgecolor":"#9cb0bb","axes.labelcolor":"#29495e",
                         "axes.titleweight":"bold","text.color":"#163448","axes.titlecolor":"#163448"})
    def canvas(title):
        fig,ax = plt.subplots(figsize=(9,6),layout="constrained")
        ax.set_aspect("equal")
        ax.set_title(title,loc="left",pad=14)
        ax.set_xlabel("Inlet axis (mm)")
        ax.set_ylabel("In-plane transverse axis (mm)")
        ax.margins(.08)
        ax.set_facecolor("#f3f7fa")
        ax.xaxis.set_major_locator(MaxNLocator(6))
        return fig,ax
    for key,field,title,unit,cmap in [
            ("pressure","pressure","Static gauge pressure  /  center plane","Pa","coolwarm"),
            ("velocity","velocity-magnitude","Velocity magnitude  /  center plane","m/s","viridis")]:
        fig,ax = canvas(title)
        color = ax.contourf(*plane.transpose(2,0,1),data[field][:,mid],levels=80,cmap=cmap)
        for j in (0,-1):
            ax.plot(*plane[:,j].T,color="#1b3548",lw=.7)
        fig.colorbar(color,ax=ax,label=unit,shrink=.85,pad=.04)
        save(fig,key)
    # Oblique orthographic projection preserves the out-of-plane component.
    paths,speed = streamlines(data,s,frames,xy,r)
    proj = base+np.outer(axis,[.42,-.22])
    fig,ax = canvas("Streamlines  /  oblique projection")
    ax.set_xlabel("Projected position (mm)")
    ax.set_ylabel("Projected position (mm)")
    for j in (0,-1):
        ax.plot(*plane[:,j].T,color="#7a91a3",lw=.8)
    norm = Normalize(0,result["peakVelocityMS"])
    for points,mag in zip(paths.transpose(1,0,2),speed.T):
        q = (points-center[0])@proj
        lc = LineCollection(np.stack([q[:-1],q[1:]],axis=1),cmap="viridis",norm=norm,linewidths=1.6)
        lc.set_array(mag[:-1])
        ax.add_collection(lc)
    fig.colorbar(lc,ax=ax,label="Speed (m/s)",shrink=.85,pad=.04)
    save(fig,"streamlines")
    fig,ax = plt.subplots(figsize=(8.6,4.2),layout="constrained")
    matrix = np.asarray(rows)
    for k,label in enumerate(result["residuals"],1):
        ax.semilogy(matrix[:,0],np.maximum(matrix[:,k],1e-18),label=label,lw=1.5)
    ax.axhline(cfg["residual"],color="#364c5b",ls="--",lw=.8)
    ax.set(xlabel="Iteration",ylabel="Scaled residual")
    ax.grid(alpha=.18)
    ax.legend(ncols=2,fontsize=8)
    save(fig,"residuals")
    with open("residuals.csv","w",newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["iteration"]+list(result["residuals"]))
        writer.writerows(rows)
    html(cfg,result)


def html(c,d):
    mesh = c["mesh"]
    msg = "通过残差与质量守恒检查" if d["converged"] else "未通过收敛检查，请勿采信本次结果"
    medium = "液态水" if c["fluid"]=="water-liquid" else "空气"
    model = "SST k-ω" if c["viscous"]=="sst" else "层流"
    yplus = "不适用" if d["wallYPlus"] is None else f'{d["wallYPlus"]:.3f}'
    cards = [("静压差",d["pressureDropPa"],"Pa"),("入口质量流量",d["inletKgS"],"kg/s"),
             ("最大节点速度",d["peakVelocityMS"],"m/s"),("质量不平衡",d["massImbalancePercent"],"%")]
    figures = [("pressure","弯管中心面的静表压"),("velocity","弯管中心面的速度大小"),
               ("streamlines","入口 21 个种子点的三维流线投影"),("residuals","缩放残差历史")]
    stats = "".join(f"<div>{k}<strong>{v:.6g} <small>{u}</small></strong></div>" for k,v,u in cards)
    images = "".join(f'<figure><figcaption>{title}</figcaption><img src="{key}.png" alt="{title}"></figure>' for key,title in figures)
    Path("report.html").write_text(f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>管内流动 · Fluent 分析报告</title>
<style>body{{font:16px/1.7 "Microsoft YaHei",sans-serif;color:#1b3748;background:#edf3f6;margin:0}}
main{{max-width:1140px;margin:auto;padding:3%}}header{{border-top:5px solid #146960;padding:16px 0}}
h1{{margin:.2em 0}}h2{{font-size:18px}}section,article{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(450px,100%),1fr));gap:16px}}
article{{grid-template-columns:repeat(auto-fit,minmax(215px,1fr))}}strong{{font-size:23px;display:block}}
div,figure,aside{{background:white;padding:16px;margin:0;border-radius:9px;break-inside:avoid}}
aside{{margin:18px 0}}small{{font-size:14px}}b{{color:{"#096754" if d["converged"] else "#ad300d"}}}
img{{width:100%;display:block}}a{{color:#12615b}}figcaption{{font-weight:bold}}</style>
<main><header>CAE-MCP　 /　 ANSYS Fluent 2023 R1<h1>圆管内部稳态流动</h1>
<b>{msg}</b>　共 {d["iterations"]} 次迭代，连续性残差 {d["residuals"]["continuity"]:.3g}</header>
<article>{stats}</article><aside><h2>工况与边界条件</h2>
<p>内径 {d["diameterMm"]:.4g} mm，中心线长 {d["lengthMm"]:.3f} mm。{medium}，恒物性，{model}，单相稳态，忽略重力。
入口速度 {c["velocityMS"]} m/s，入口及出口回流温度 {c["temperatureK"]} K，出口表压 {c["pressurePa"]} Pa。管壁静止、无滑移、绝热。</p>
<p>入口和出口的面积平均静表压分别为 {d["pressureInPa"]:.6g} 和 {d["pressureOutPa"]:.6g} Pa。压差包含两段直管及弯曲段。
按流入为正，出口质量流量为 {d["outletKgS"]:.7g} kg/s。</p>
<h2>网格与数值检查</h2><p>流体域体积 {d["volumeMm3"]:.3f} mm³，网格体积 {d["meshVolumeMm3"]:.3f} mm³。
共 {d["cells"]:,} 个六面体，壁面 {mesh["layers"]} 层，首层 {mesh["firstLayerMm"]} mm，增长率 {mesh["growth"]}，壁面面积平均 y⁺ 为 {yplus}。</p>
<p>残差目标 {c["residual"]:.2g}，能量目标 {min(1e-6,c["residual"]):.2g}，质量不平衡限值 {c["massTolerancePercent"]}%。
收敛检查仅针对当前网格。流线按 Fluent 节点速度插值积分，遇到回流或越界时截断。使用前请复核网格、入口发展段和材料适用范围。</p>
<a href="settings.json">输入参数</a>　<a href="results.json">数值结果</a>　<a href="residuals.csv">残差记录</a>　<a href="field.csv">节点场</a>
</aside><section>{images}</section></main></html>""",encoding="utf-8")
