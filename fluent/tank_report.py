"""Chinese report of one independent initial-value problem."""
from pathlib import Path
from tank_render import movie


def report(c,r,history,grid,ffmpeg):
    at = movie(c,r,history,grid,ffmpeg)
    g = grid.g
    last = r["final"]
    status = "数值检查通过" if r["converged"] else "有检查项未通过，请复核"
    mode = "空槽起算" if not c["initialDepthMm"] else "预置水位对照"
    caveat = ("仅覆盖下列时段。未检测到槽外积水，不能推断持续供水下不会外溢。"
              if r["firstEndMs"] is None and r["firstSideMs"] is None else
              "达到阈值仅表明有水到达相应区域，可能包含飞溅。尚不能判定是否形成持续溢流。")
    if c["initialDepthMm"]:
        caveat += " 此算例初始水位人为指定，开放端会从静止初态自行排水。时间从本次入场计，不代表空槽蓄满时间。"
    if r["reachedCollectorBoundary"] or r["reachedAirBoundary"]:
        caveat += " 水已进入外围边界相邻单元。需要扩大外部区域以排除边界影响。"
    def event(key):
        t = r[key]
        return "未检测到" if t is None else f"{t:g} ms"
    samples = [q for i,q in enumerate(history) if i%max(1,len(history)//9)==0 or q==last or q["injectedMm3"]]
    rows = "".join(f"""<tr><td>{q["timeMs"]:g}</td><td>{q["drop"]}</td>
<td>{q["channelMm3"]:.3f}</td><td>{q["aboveMm3"]:.3f}</td><td>{q["lipMm3"]:.3f}</td>
<td>{q["endMm3"]:.3f}</td><td>{q["sideMm3"]:.3f}</td><td>{q["totalMm3"]:.3f}</td></tr>""" for q in samples)
    charts = "".join(f'<a href="{key}.png"><img src="{key}.png" alt="{key}"></a>'
                     for key in ("fraction","pressure","velocity"))
    html = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PP 弯槽滴水 · {mode}</title>
<style>
*{{box-sizing:border-box}}body{{background:#eff5f6;color:#132e41;font:16px/1.8 "Microsoft YaHei",sans-serif;margin:0}}
main{{max-width:1150px;margin:auto;padding:3%}}section{{background:white;padding:3%;margin:20px 0;border-radius:15px;overflow:auto}}
header,h2,a{{color:#076b70}}h1,h2,p{{margin:6px 0 12px}}.metrics{{display:flex;gap:12px;flex-wrap:wrap}}
.metrics div{{flex:1;min-width:220px;padding:16px 19px;background:#10293b;color:#c8dcea;border-radius:12px}}
b{{display:block;font-size:24px;color:#6ce5db}}video,img,table{{width:100%}}
table{{white-space:nowrap;border-collapse:collapse;text-align:right}}td,th{{padding:6px;border-bottom:1px solid #cee0e5}}
th{{background:#eef6f9}}a{{text-underline-offset:4px}}small{{color:#526a7a}}strong{{color:#b45317}}
</style><main><header>ANSYS FLUENT 2023 R1　 /　 三维瞬态气液两相流</header>
<h1>PP 弯槽滴水　·　{mode}</h1>
<div class="metrics"><div>入场后观测时长<b>{last["timeMs"]:g} ms</b></div>
<div>畅通端外首次达到阈值<b>{event("firstEndMs")}</b></div>
<div>侧壁或封闭端外首次达到阈值<b>{event("firstSideMs")}</b></div></div>
<section><h2>水流去向</h2>
<p>本次投入 {c["dropCount"]} 滴。畅通端外最大采样存水量 {r["peakEndMm3"]:.4f} mm³，
侧壁及封闭端外最大采样存水量 {r["peakSideMm3"]:.4f} mm³。最远润湿单元中心距封闭端 {r["peakFrontMm"]:.2f} mm。</p>
<strong>{caveat}</strong>
<video controls muted loop playsinline preload="metadata" poster="preview.png" src="tank.mp4"></video>
<p><a href="tank.mp4">播放视频</a>　<a href="history.csv">逐帧数据</a>　<a href="preview.png">代表帧</a></p>
<small>俯视图按水相体积分数沿高度积分。三维图显示体积分数至少为 0.5 的单元，线框表示槽内外边缘。
剖面取中心线邻近列。视频等时展示每个采样点，物理帧间隔随滴落阶段变化，请看画面时间。每次补滴前后在同一时刻分别采样。</small></section>
<section><h2>分区水量　/　mm³</h2>
<table><tr><th>时间 ms</th><th>滴数</th><th>槽内沿下</th><th>槽内上空</th><th>壁顶上方</th><th>畅通端外</th><th>其余槽外</th><th>域内总量</th></tr>{rows}</table>
<p>以畅通端末截面和外壁轮廓划分两个外部区域。表中为各区瞬时存量，非穿过截面的累计流量。
首次检出取区域水量达到一滴理论体积的 1%（{r["thresholdMm3"]:.4f} mm³）的第一帧。
润湿前沿以贴底层水相占比 ≥ 0.5 的最远单元为准。等效平均水深为槽内沿下水量除以槽底面积，局部水面可高出槽沿。</p></section>
<section><h2>几何与工况</h2>
<p>NX 模型内宽 {g["width"]:g} mm、槽深 {g["rim"]-g["floor"]:g} mm，直段 {g["straight"]:g} mm、弯道中心半径 {g["radius"]:.3f} mm，中心线全长 {g["length"]:.3f} mm。
槽底水平，畅通端齐底开放。槽沿以下几何体积 {r["capacityMm3"]:.2f} mm³。
理论单滴体积 {r["nominalDropMm3"]:.3f} mm³，平均供水量 {r["nominalRateMm3S"]:.3f} mm³/s。
等量供水需 {r["noLossEquivalentSeconds"]:.2f} s，未扣除排水和飞溅，不能用作实际满槽时间。</p>
<p>初始水深 {c["initialDepthMm"]:g} mm，PP 静态接触角暂取 {c["contactAngleDeg"]:g}°。直径 {c["diameterMm"]:g} mm，频率 {c["frequencyHz"]:g} 滴/s，
中心线落点距封闭端内壁 {c["offsetMm"]:g} mm，NX 坐标 X={g["x"]:g}、Y={g["y"]-c["offsetMm"]:g} mm。
水滴最低点距槽底 {c["heightMm"]:g} mm。前段按无阻力自由落体折算为 {r["entryDelayMs"]:.2f} ms，
最低点距槽底 3 mm 时按 {r["entrySpeedMS"]:.4f} m/s 向下置入液滴，同时初始化半格缓冲范围的速度。
模型不含喷嘴、断滴、蒸发、接触角滞后或表面粗糙度。</p>
<p>空气和水采用常温恒物性，重力 9.81 m/s²，表面张力 0.0728 N/m，层流，压力出口通大气。
外围设有限收集区，侧向约 5 mm、出口下游 6 mm，底面与水槽外底齐平，外围及底面为固壁。此区域用于短时识别流向。</p></section>
<section><h2>数值检查　·　{status}</h2>
<p>网格 {r["cells"]:,} 个六面体，撞击区基准边长 {c["cellMm"]:g} mm，远端沿程放粗。共 {r["steps"]} 步、{r["frames"]} 帧。
每滴前 20 ms 步长至多 {c["timeStepUs"]} μs，其余至多 {c["relaxStepUs"]} μs。四项步末残差最大 {r["worstResidual"]:.5g}，超过 0.001 共 {r["stepsAboveTolerance"]} 步。</p>
<p>初始水量 {r["initialMm3"]:.3f} mm³，按置入前后差值统计供水 {r["injectedMm3"]:.3f} mm³。
单滴与理论体积最大相对偏差 {r["maxDropErrorPercent"]:.3f}%（检查限 5%）。
按初始量加实际置入量核算，采样水质量最大漂移 {r["maxMassDriftPercent"]:.4f}%（检查限 1%）。
当前为粗网格趋势验证，需继续核对网格、时间步、外部边界和 PP 实测润湿性，不能据此确定长期排水能力。</p>
<a href="residuals.csv">残差</a>　<a href="settings.json">参数</a>　<a href="results.json">摘要</a></section>
<section><h2>沿中心线展开的场图　{at:g} ms</h2>
<p>依次为各柱最大水相占比、槽底高度上方第一层表压（Pa）、各柱最大速度（m/s）。虚线标出槽内边缘。</p>{charts}</section></main></html>"""
    Path("report.html").write_text(html,encoding="utf-8")
