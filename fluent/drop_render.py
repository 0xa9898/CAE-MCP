"""Visualize Fluent cell data on the true meridional section, reflected about r=0."""
from functools import lru_cache
import os
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import map_coordinates

from drop_model import grid
from drop_results import field


BG, CARD, INK, MUTED = "#081624", "#112638", "#f2f8ff", "#aec6d6"
AQUA, GOLD, GRID = "#58e0df", "#ffbe75", "#264358"
SIZE = (1440,900)


@lru_cache(None)
def font(size,bold):
    root = Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"
    for name in (("msyhbd.ttc" if bold else "msyh.ttc"),"simhei.ttf","simsun.ttc"):
        if (root/name).is_file():
            return ImageFont.truetype(str(root/name), size)
    raise FileNotFoundError("Install Microsoft YaHei, SimHei or SimSun for Chinese captions")


def section(cfg):
    x, ny = grid(cfg)
    z = np.array(x[:-1])+np.diff(x)/2
    r = (np.arange(ny)+.5)*cfg["cellMm"]
    return z, r


def liquid(image, a, cfg, cx, base, scale, top, width, limit):
    # Interpolate the scalar before applying colors. Never interpolate between times.
    z, r = section(cfg)
    high = min(z[-1], (base-top)/scale)
    low = max(0, (base-limit)/scale)
    if high <= low:
        return
    x0, y0 = int(cx-width), max(top,round(base-high*scale))
    bottom = min(limit,round(base))
    xi = np.interp(np.abs(np.arange(x0,cx+width)-cx)/scale,r,np.arange(len(r)))
    yi = np.interp((base-np.arange(y0,bottom))/scale,z,np.arange(len(z)))
    alpha = map_coordinates(a,np.broadcast_arrays(xi[None,:],yi[:,None]),order=1,mode="nearest")
    # Piecewise linear alpha palette, with transparent air.
    rgb = np.stack([np.interp(alpha,[0,.5,1],v) for v in
                    ([23,66,100],[112,176,235],[178,220,227],[0,255,255])],axis=-1)
    image.alpha_composite(Image.fromarray(rgb.astype("uint8")),(x0,y0))


def draw_frame(cfg,history,index,a):
    im = Image.new("RGBA",SIZE,BG)
    g = ImageDraw.Draw(im)
    def label(x,y,s,size=22,color=INK,bold=False,anchor="lm"):
        g.text((x,y),s,font=font(size,bold),fill=color,anchor=anchor)
    row = history[index]
    t, d = row["timeMs"], cfg["diameterMm"]
    label(45,51,"水滴撞击水平板",36,INK,True)
    label(342,54,"FLUENT   /   VOF     •     二维轴对称",21,MUTED)
    label(1390,50,f"{t:07.3f}   ms",40,AQUA,True,"rm")
    for rect in [(40,104,480,854),(501,104,1400,560),(501,581,1400,854)]:
        g.rounded_rectangle(rect,22,CARD)
    label(70,147,"下落全程",24,INK,True)
    label(452,147,"高度  /  mm",19,MUTED,anchor="rm")
    full = cfg["gapMm"]+1.6*d
    scale = min(590/full, 320/(5*d))
    # Overview uses exactly the same physical scale along both axes.
    base, cx = 785, 282
    tick = next(v for v in [.25,.5,1,2,5,10,20] if full/v <= 7)
    for h in np.arange(0,full,tick):
        y = base-h*scale
        label(104,y,f"{h:g}",18,MUTED,anchor="rm")
        g.line((121,y,448,y),GRID,1)
    g.line((cx,195,cx,base),GRID,2)
    z,r = section(cfg)
    liquid(im,a,cfg,cx,base,scale,187, min(158,int((r[-1]+cfg["cellMm"]/2)*scale)),base)
    g.rectangle((121,base,448,base+9),MUTED)
    label(284,819,"水平板",18,MUTED,anchor="mm")
    label(536,146,"跟随水滴",24,INK,True)
    label(1364,147,"空气",18,MUTED,anchor="rm")
    g.rounded_rectangle((1194,136,1308,156),5,"#64ebe3")
    label(1251,146,"水相",16,BG,True,"mm")
    # Follow the centroid vertically until the plate enters the view.
    s = 172/d
    center = row["heightMm"]
    # With image coordinates increasing downward, a high drop implies a distant plate.
    base = max(506,338+center*s)
    for i in range(-2,3):
        x = 950+i*172
        g.line((x,183,x,505),GRID,1)
    liquid(im,a,cfg,950,base,s,181,412,506)
    if base <= 506:
        g.rectangle((536,506,1364,514),MUTED)
    length = min(1,d)
    g.line((548,532,548+length*s,532),AQUA,4)
    label(561+length*s,532,f"{length:g} mm",17,MUTED)
    label(1365,532,f"质心向下速度   {row['downwardMS']:+.3f} m/s",19,INK,anchor="rm")
    label(535,627,f"质心高度   {center:.2f} mm",23,AQUA,True)
    label(936,627,f"润湿直径   {row['wetDiameterMm']:.2f} mm",23,GOLD,True)
    left, right, y0 = 553,1350,795
    ymax = 1.08*max(max(q["heightMm"],q["wetDiameterMm"]) for q in history)
    def px(q):
        return left+(right-left)*q["timeMs"]/history[-1]["timeMs"]
    for frac in (0,.5,1):
        y = y0-126*frac
        g.line((left,y,right,y),GRID,1)
        label(543,y,f"{ymax*frac:.1f}",15,MUTED,anchor="rm")
    for frac in (0,.25,.5,.75,1):
        label(left+(right-left)*frac,821,f"{history[-1]['timeMs']*frac:g}",16,MUTED,anchor="mm")
    label(1390,821,"ms",15,MUTED,anchor="rm")
    g.line((px(row),663,px(row),798),MUTED,1)
    for key,color in [("heightMm",AQUA),("wetDiameterMm",GOLD)]:
        pts = [(px(q),y0-126*q[key]/ymax) for q in history[:index+1]]
        if index:
            g.line(pts,color,width=4,joint="curve")
        x,y = pts[-1]
        g.ellipse((x-5,y-5,x+5,y+5),fill=color)
    return im.convert("RGB")


def fields(cfg,row):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    a, _, u, v, p = field(cfg,f"frame{row['step']:05d}.csv")
    z,r = section(cfg)
    d = cfg["diameterMm"]
    bottom = max(0,row["heightMm"]-1.3*d)
    upper = min(z[-1],bottom+2.25*d)
    def mirror(m):
        return np.vstack([m[::-1],m]).T
    radii = np.r_[-r[::-1],r]
    for data,file,title,colors in [(a,"fraction","Water volume fraction","Blues"),
                                    (p,"pressure","Gauge pressure  /  Pa","coolwarm"),
                                    (np.hypot(u,v),"velocity","Speed  /  m/s","viridis")]:
        fig,ax = plt.subplots(figsize=(8,4.8),layout="constrained")
        limits = {"vmin":0,"vmax":1} if file=="fraction" else {}
        layer = ax.pcolormesh(radii,z,mirror(data),cmap=colors,shading="nearest",**limits)
        if a.max()>.5:
            ax.contour(radii,z,mirror(a),[.5],colors="#112338" if file=="fraction" else "white",linewidths=.8)
        ax.set(xlabel="Radial position  /  mm",ylabel="Height  /  mm",ylim=(bottom,upper),
               aspect="equal",xlim=(-2.5*d,2.5*d))
        ax.set_title(title,loc="left",pad=12,weight="bold")
        ax.set_title(f"{row['timeMs']:g} ms",loc="right",pad=12)
        fig.colorbar(layer,ax=ax,shrink=.78)
        fig.savefig(file+".png",dpi=155)
        plt.close(fig)


def render(cfg,history,ffmpeg):
    # Use the widest sampled footprint for the still. Before impact use the final frame.
    key = max(range(len(history)),key=lambda i:history[i]["wetDiameterMm"]) or len(history)-1
    fields(cfg,history[key])
    args = [ffmpeg,"-v","error","-nostdin","-y","-f","rawvideo","-pixel_format","rgb24",
            "-video_size","1440x900","-framerate","24","-i","pipe:0","-an","-c:v","libx264",
            "-crf","16","-pix_fmt","yuv420p","-movflags","+faststart","drop.mp4"]
    with subprocess.Popen(args,stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        for i,row in enumerate(history):
            a = field(cfg,f"frame{row['step']:05d}.csv")[0]
            im = draw_frame(cfg,history,i,a)
            if i == key:
                im.save("preview.png")
            proc.stdin.write(im.tobytes())
        proc.stdin.close()
        if proc.wait(timeout=120):
            raise RuntimeError("Failed to encode MP4. Check libx264 support")
    return history[key]["timeMs"]
