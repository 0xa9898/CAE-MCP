"""Local, portable Chinese VOF report."""
from pathlib import Path

from drop_render import render


def report(c,r,history,ffmpeg):
    at = render(c,history,ffmpeg)
    wet = r["firstContactMs"] is not None
    contact = f'{r["lastDryMs"]:g}–{r["firstContactMs"]:g} ms' if wet else "未检测到"
    maximum = f'{r["maxWetDiameterMm"]:.2f} mm' if wet else "未检测到"
    if wet:
        last = next(q for q in history if q["timeMs"] == r["lastDryMs"])
        summary = (f'最后一个未润湿采样点的质心向下速度为 {last["downwardMS"]:.3f} m/s。'
                   f'在 {r["maxWetTimeMs"]:g} ms 首次记录到最大润湿直径，约为初始直径的 '
                   f'{r["maxWetDiameterMm"]/c["diameterMm"]:.2f} 倍。'
                   f'末帧润湿直径为 {history[-1]["wetDiameterMm"]:.2f} mm。')
    else:
        summary = "本时段的采样帧未检测到润湿。若需观察撞板，可延长计算时长或缩短采样间隔。"
    status = "残差和质量检查均通过" if r["converged"] else "检查未通过，请复核残差与质量记录"
    flag = "#036c68" if r["converged"] else "#b33e18"
    fine = (f'前 {c["nearWallLayers"]} 层沿高度二等分，最小高度 {c["cellMm"]/2:g} mm'
            if c["nearWallLayers"] else "未做近壁加密")
    html = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>水滴撞击水平板 · 瞬态 VOF 分析</title>
<style>
*{{box-sizing:border-box}}body{{background:#eef4f7;color:#132d40;font:16px/1.8 "Microsoft YaHei",sans-serif;margin:0}}
main{{max-width:1120px;margin:auto;padding:3%}}section{{background:white;padding:3%;margin:20px 0;border-radius:18px}}
header{{font-weight:bold;letter-spacing:2px;color:#086f78}}h1,h2,p{{margin:5px 0 14px}}h1{{font-size:clamp(24px,4vw,40px)}}
.metrics,.plots{{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(215px,1fr))}}
.metrics div{{padding:16px 20px;background:#10293b;color:#c8dcea;border-radius:12px}}
b{{display:block;font-size:24px;color:#6ce5db}}video,img{{width:100%;border-radius:12px}}
a{{color:#006a79;text-underline-offset:4px}}small{{color:#526a7a}}strong{{color:{flag}}}
@media print{{section{{break-inside:avoid}}video{{max-height:380px}}}}
</style><main><header>ANSYS FLUENT 2023 R1　 /　 瞬态气液两相流</header>
<h1>水滴撞击水平板</h1>
<div class="metrics"><div>首次润湿时间范围<b>{contact}</b></div>
<div>最大采样润湿直径<b>{maximum}</b></div><div>水质量最大相对漂移<b>{r["maxMassDriftPercent"]:.5f}%</b></div></div>
<section><h2>下落与铺展</h2><p>{summary}</p>
<video controls muted loop playsinline preload="metadata" poster="preview.png" src="drop.mp4"></video>
<a href="drop.mp4">打开 MP4</a>　<a href="preview.png">查看代表帧</a>　<a href="history.csv">逐帧数据</a>
<p><small>视频共 {r["frames"]} 帧，以 24 帧/秒播放。每 {c["frameEvery"]} 步采样一次，另保留末帧。
画面反映水相体积分数，轴线两侧镜像。近壁首排中水相体积分数 ≥ 0.5 的最外单元外缘半径乘二，作为润湿直径。
径向网格使直径读数以 {2*c["cellMm"]:g} mm 为间隔。首次润湿时间由相邻采样帧估计。</small></p></section>
<section><h2>瞬态场　{at:g} ms</h2><p>依次为水相体积分数、混合相表压（Pa）和速度大小（m/s）。细线为水相体积分数 0.5 的等值线，点击可放大。</p>
<div class="plots">{"".join(f'<a href="{name}.png"><img alt="{name}" src="{name}.png"></a>' for name in ("fraction","pressure","velocity"))}</div></section>
<section><h2>数值检查</h2><strong>{status}</strong>
<p>完成 {r["steps"]} 步，物理时间 {r["durationMs"]:g} ms。每步最多迭代 {c["maxIterations"]} 次。
连续性及两个方向速度的步末残差以 0.001 为限，超限 {r["stepsAboveTolerance"]} 步，最大值 {r["worstResidual"]:.5g}。</p>
<p>初始水体积 {r["initialVolumeMm3"]:.5f} mm³，相对理论球体偏差 {r["initialErrorPercent"]:.3f}%。
按轴对称环形体积、水相体积分数和密度积分，水质量从 {history[0]["massMg"]:.6f} mg 变为 {history[-1]["massMg"]:.6f} mg。
采样帧相对初始质量的最大偏差限值为 {c["massTolerancePercent"]:g}%。</p>
<a href="residuals.csv">逐步残差</a>　<a href="settings.json">输入参数</a>　<a href="results.json">数值摘要</a></section>
<section><h2>模型及使用范围</h2>
<p>直径 {c["diameterMm"]:g} mm 的球形水滴从静止释放，初始最低点距水平板 {c["gapMm"]:g} mm。
重力 {c["gravityMS2"]:g} m/s²，表面张力 {c["surfaceTensionNm"]:g} N/m，平板静态接触角 {c["contactAngleDeg"]:g}°。
按约 20 ℃ 的空气和水采用恒物性，不求解温度变化。封闭气室，层流，固定无滑移壁面。</p>
<p>二维轴对称网格共 {r["cells"]:,} 个单元，基准尺寸 {c["cellMm"]:g} mm，{fine}。一阶瞬态，时间步长 {c["timeStepUs"]} μs。
未计接触角滞后、蒸发和不对称飞溅。用于观察正撞过程，工程定量应用前还需检验网格、时间步和气室尺寸敏感性，并核对实测润湿性。</p>
<p>Fluent 中用 Read → Case &amp; Data 载入 flow.cas.h5 和同名数据文件。Workbench 中打开 fluent.wbpj，保留同目录 fluent_files 文件夹。
Solution 使用最终场作为初始数据。</p></section></main></html>"""
    Path("report.html").write_text(html,encoding="utf-8")
