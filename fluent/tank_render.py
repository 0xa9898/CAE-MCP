"""Render the real 3-D field in plan, oblique and longitudinal views."""
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image,ImageDraw

from drop_render import BG,CARD,INK,MUTED,AQUA,GOLD,GRID,font
from tank_mesh import position


def dense(grid,v):
    a = np.zeros(grid.shape.shape)
    a[grid.shape] = v
    return a


def footprint(g):
    s = np.r_[-g["side"],0,g["straight"],np.linspace(g["straight"],g["length"],70)[1:]]
    w = g["width"]/2
    def ring(t):
        seq = s if t else s[1:]
        x,y = position(g,np.r_[seq,seq[::-1]],np.r_[seq*0-w-t,seq*0+w+t])
        return np.column_stack([x,y])
    return ring(g["side"]),ring(0)


def map_view(canvas,g,grid,alpha):
    s,u,z = grid.edges
    depth = alpha@np.diff(z)
    k = min(389/(g["radius"]+g["width"]+2*g["side"]+11),655/(g["length"]+10))
    def point(x,y):
        return (76+(x-g["x"]+g["width"]/2+g["side"]+5)*k,163+(g["y"]+g["side"]+5-y)*k)
    out,inner = footprint(g)
    d = ImageDraw.Draw(canvas)
    d.polygon([point(*p) for p in out],fill="#7198af")
    d.polygon([point(*p) for p in inner],fill="#233e53")
    xx,yy = position(g,s[:,None],u[None,:])
    for i,j in np.argwhere(depth>.005):
        q = min(depth[i,j]/1.5,1.)
        color = tuple(int(v) for v in (27+82*q,105+140*q,175+66*q))
        d.polygon([point(xx[m,n],yy[m,n]) for m,n in
                   ((i,j),(i+1,j),(i+1,j+1),(i,j+1))],fill=color)
    return point


def oblique(canvas,grid,g,a):
    # Boundary faces of cells with >= 50% water. The translucent trough is a wireframe.
    s,u,z = grid.edges
    w = g["width"]/2+g["side"]
    def proj(x,y,h):
        X,Y = x-g["x"],g["y"]-y
        return (597+scale*(X+.68*Y),196+scale*(.345*Y-.30*X-.96*h))
    scale = min(8.65,720/(1.68*g["radius"]+.68*g["straight"]+20))
    d = ImageDraw.Draw(canvas)
    for ring in footprint(g):
        for high in (g["floor"],g["rim"]):
            d.line([proj(x,y,high) for x,y in ring],fill="#718fa5",width=2)
        for x,y in [ring[0],ring[-1],ring[len(ring)//2-1],ring[len(ring)//2]]:
            d.line([proj(x,y,g["floor"]),proj(x,y,g["rim"])],fill=MUTED,width=1)
    wet = a>=.5
    faces = []
    for axis in range(3):
        for sign in (-1,1):
            neighbor = np.roll(wet,-sign,axis=axis)
            edge = [slice(None)]*3
            edge[axis] = 0 if sign==-1 else -1
            neighbor[tuple(edge)] = False
            ijk = np.argwhere(wet & ~neighbor)
            if not len(ijk):
                continue
            e,f,h = np.eye(3,dtype=int)[[axis,(axis+1)%3,(axis+2)%3]]
            q = ijk[:,None,:]+(e if sign>0 else 0)+np.array([e*0,f,f+h,h])
            x,y = position(g,s[q[:,:,0]],u[q[:,:,1]])
            height = z[q[:,:,2]]
            px,py = proj(x,y,height)
            key = (height-y-.68*x).mean(axis=1)
            colors = ["#239ad1","#117cb1","#61e7e5"]
            for depth,a1,b1 in zip(key,px,py):
                faces.append((depth,list(zip(a1,b1)),colors[axis]))
    for _,poly,color in sorted(faces,key=lambda f:f[0]):
        d.polygon(poly,fill=color)


def frame(c,r,row,grid,values):
    im = Image.new("RGB",(1440,900),BG)
    d = ImageDraw.Draw(im)
    def text(x,y,s,n=20,color=INK,b=False,anchor="lm"):
        d.text((x,y),s,font=font(n,b),fill=color,anchor=anchor)
    g = grid.g
    a = dense(grid,values[:,0])
    text(38,49,"弯槽滴水  /  三维 VOF",34,INK,True)
    start = "空槽起算" if not c["initialDepthMm"] else f"预置水深 {c['initialDepthMm']:g} mm"
    text(438,51,start,23,GOLD,True)
    text(1395,49,f"第 {row['drop']} 滴     {row['timeMs']:.1f} ms",33,AQUA,True,"rm")
    for box in [(34,98,480,852),(502,98,1404,457),(502,476,1404,852)]:
        d.rounded_rectangle(box,20,CARD)
    text(60,135,"俯视  /  水相柱厚度",23,INK,True)
    point = map_view(im,g,grid,a)
    x,y = point(*r["landingXYmm"])
    d.ellipse((x-5,y-5,x+5,y+5),outline=GOLD,width=2)
    text(x+48,y,"← 滴落点",18,GOLD)
    x,y = point(g["x"]+g["radius"],g["y"]-g["straight"]-g["radius"])
    text(x,y-60,"出口 →",18,MUTED,False,"mm")
    text(61,815,"蓝色至青色  /  0 – 1.5 mm 及以上",17,MUTED)
    text(532,134,"三维视图",23,INK,True)
    text(1372,135,"水相占比 ≥ 50% 的单元",18,MUTED,False,"rm")
    oblique(im,grid,g,a)
    text(534,424,f"畅通端外   {row['endMm3']:.3f} mm³",21,AQUA,True)
    text(990,424,f"侧壁及封闭端外   {row['sideMm3']:.3f} mm³",21,GOLD,True)
    text(532,516,"落点纵剖面",23,INK,True)
    text(1372,516,"沿中心线展开  /  mm",18,MUTED,False,"rm")
    s,u,z = grid.edges
    mid = np.where(np.isclose(abs((u[1:]+u[:-1])/2),np.min(abs((u[1:]+u[:-1])/2))))[0]
    section = a[:,mid,:].mean(axis=1)
    k = min(25.,220/z[-1],730/(c["offsetMm"]+10))
    def view(t,h):
        return 620+t*k,781-h*k
    d.rectangle((*view(-g["side"],g["floor"]),*view(745/k,0)),fill="#708da0")
    d.rectangle((*view(-g["side"],g["rim"]),*view(0,g["floor"])),fill="#9cb6c6")
    for i in range(0,int(740/k),5):
        x,y = view(i,0)
        d.line((x,555,x,780),GRID,1)
        text(x,y+18,str(i),16,MUTED,False,"mm")
    for i,j in np.argwhere(section>.001):
        if s[i]<-72/k or s[i+1]>745/k:
            continue
        q = section[i,j]
        d.rectangle((*view(s[i],z[j+1]),*view(s[i+1],z[j])),
                    fill=(int(18+80*q),int(40+195*q),int(65+170*q)))
    text(532,829,f"槽沿以下存水   {row['channelMm3']:.2f} mm³",18,MUTED)
    text(1372,829,f"域内总水量   {row['totalMm3']:.2f} mm³",18,MUTED,False,"rm")
    return im


def contours(grid,fields,row):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    s,u,z = grid.edges
    alpha = dense(grid,fields[:,0])
    for file,data,title,cmap in [
        ("fraction",alpha.max(axis=2),"Peak water fraction","Blues"),
        ("pressure",dense(grid,fields[:,4])[:,:,np.searchsorted(z,grid.g["floor"])],"Floor layer gauge pressure / Pa","coolwarm"),
        ("velocity",dense(grid,np.linalg.norm(fields[:,1:4],axis=1)).max(axis=2),"Peak speed / m/s","viridis")]:
        fig,ax = plt.subplots(figsize=(10,3.4),layout="constrained")
        if file=="pressure":
            data = np.ma.masked_array(data,~grid.shape[:,:,np.searchsorted(z,grid.g["floor"])])
        layer = ax.pcolormesh(s,u,data.T,cmap=cmap,shading="flat")
        w2 = grid.g["width"]/2
        length = grid.g["length"]
        ax.plot([length,0,0,length],[-w2,-w2,w2,w2],"--",color="#ed9857",lw=1)
        ax.set(xlabel="Unwrapped distance from closed end / mm",ylabel="Offset / mm",aspect="equal")
        ax.set_title(title,loc="left",weight="bold")
        ax.set_title(f"{row['timeMs']:g} ms",loc="right")
        fig.colorbar(layer,ax=ax,shrink=.8)
        fig.savefig(file+".png",dpi=135)
        plt.close(fig)


def movie(c,r,history,grid,ffmpeg):
    key = min(range(len(history)),key=lambda i:abs(history[i]["timeMs"]-
              (history[-1]["timeMs"]-c["tailMs"]+min(c["tailMs"],4))))
    args = [ffmpeg,"-v","error","-nostdin","-y","-f","rawvideo","-pixel_format","rgb24",
            "-video_size","1440x900","-framerate","24","-i","pipe:0","-an","-c:v","libx264",
            "-crf","16","-pix_fmt","yuv420p","-movflags","+faststart","tank.mp4"]
    with subprocess.Popen(args,stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        for i,row in enumerate(history):
            values = grid.read(f"tank{i:05d}.csv")
            im = frame(c,r,row,grid,values)
            if i==key:
                im.save("preview.png")
                contours(grid,values,row)
            for _ in range(4 if len(history)<100 else 1):
                proc.stdin.write(im.tobytes())
        proc.stdin.close()
        if proc.wait(timeout=120):
            raise RuntimeError("MP4 encoding failed")
    return history[key]["timeMs"]
