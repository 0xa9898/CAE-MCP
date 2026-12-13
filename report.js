import fs from 'node:fs';
import path from 'node:path';

const escape=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const fmt=n=>Number(n.toPrecision(6)).toString();
const vec=v=>v.map(fmt).join(' / ');
const labels={static:'线性静力分析',modal:'约束模态分析',thermal:'稳态热分析'};
const captions={deformation:'总变形',stress:'等效应力',temperature:'温度',flux:'总热流密度'};
const names={displacementMm:'总变形',stressMPa:'等效应力',heatFluxWmm2:'热流密度'};
const describe=scope=>scope.by==='side'?scope.side:scope.by==='center'?
  '面心 ('+vec(scope.centerMm)+') mm':(scope.by==='edges'?'边 ':'面 ')+scope.ids.join(', ');
function conditions(setup) {
  if(setup.type==='thermal') return setup.temperatures.map(t=>describe(t.scope)+' 设为 '+fmt(t.celsius)+' °C');
  const lines=[describe(setup.fixed)+' 全固定'];
  if(setup.type==='modal') return [...lines,'提取前 '+setup.modes+' 阶固有频率'];
  return [...lines,...setup.loads.map(l=>describe(l.scope)+' 的 XYZ 分力为 ('+vec(l.forceN)+') N'+
    (l.remote?'，可变形远程力作用点 ('+vec(l.remote.pointMm)+') mm，影响半径 '+fmt(l.remote.radiusMm)+' mm':''))];
}
function columns(type,r) {
  if(type==='static') return {'最大总变形 (mm)':fmt(r.displacementMm),'最大等效应力 (MPa)':fmt(r.stressMPa),
    '反力 XYZ (N)':vec(r.reactionN),'力不平衡 (%)':fmt(r.forceResidualPercent)};
  if(type==='thermal') return {'最低温度 (°C)':fmt(r.minC),'最高温度 (°C)':fmt(r.maxC),'最大总热流密度 (W/mm²)':fmt(r.heatFluxWmm2)};
  return {'各阶频率 (Hz)':r.frequenciesHz.map((f,i)=>(i+1)+' 阶 '+fmt(f)).join('　')};
}
function table(rows){
  const keys=Object.keys(rows[0]);
  return '<table><thead><tr>'+keys.map(k=>'<th>'+escape(k)+'</th>').join('')+'</tr></thead><tbody>'+
    rows.map(r=>'<tr>'+keys.map(k=>'<td>'+escape(r[k])+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
}
const list=items=>'<ul>'+items.map(item=>'<li>'+escape(item)+'</li>').join('')+'</ul>';
export function writeReport(dir,input,result){
  const {analysis,rows,convergence:c}=result;
  const title=labels[analysis]+' · '+path.basename(input.geometry);
  const material=input.material;
  const notes=conditions(input.setup);
  if(material) notes.push('弹性模量 '+material.youngMPa+' MPa，泊松比 '+material.poisson+'，密度 '+material.densityKgM3+' kg/m³'+
    (material.conductivityWmK?'，导热系数 '+material.conductivityWmK+' W/(m·K)':''));
  for(const sizing of input.mesh.local) notes.push(describe(sizing.scope)+' 的局部单元尺寸为 '+sizing.sizeMm+' mm');
  for(const pair of input.contacts) notes.push('绑定接触 '+describe(pair.source)+' 与 '+describe(pair.target));
  const checks=c.changes.map(change=>change.sizeMm+' mm 网格与上一级相比，'+Object.entries(change.percent)
    .map(([key,v])=>(names[key]||key.replace(/mode(\d+)Hz/,'第 $1 阶频率'))+' '+(v===null?'无法计算':fmt(v)+'%')).join('，'));
  const status=c.lastPairWithinTolerance===null?'仅计算一档网格，未评估网格敏感性。':
    '末两档网格'+(c.lastPairWithinTolerance?'通过':'未通过')+' '+c.tolerancePercent+'% 变化率检查。';
  const html=`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>${escape(title)}</title><style>
body{max-width:1080px;margin:auto;padding:4%;font:16px/1.65 "Microsoft YaHei",sans-serif;color:#173549}
header{border-top:5px solid #147976;padding-top:18px}h1{font-size:26px}h2{font-size:19px;margin-top:1.6em}
small{color:#426777;letter-spacing:1px}table{width:100%;border-collapse:collapse;font-size:14px}td,th{padding:10px;border-bottom:1px solid #ccdcdf;text-align:left}
th{background:#e8f3f3}aside{background:${c.lastPairWithinTolerance?'#e1f4ec':'#fff2d9'};padding:12px 18px}
img{max-width:100%}figure{margin:18px 0;break-inside:avoid}figcaption{font-weight:bold}a{color:#126462}
</style><header><small>ANSYS 2023 R1　/　CAE-MCP</small><h1>${escape(title)}</h1></header>
<h2>模型与边界条件</h2>
${table(result.bodies.map(b=>({'实体':b.body,'材料':b.material,'体积 (mm³)':fmt(b.volumeMm3),'面数':b.faces,'边数':b.edges})))}
${list(notes)}
<h2>网格与求解结果</h2>${table(rows.map(r=>({'网格 (mm)':r.sizeMm,'节点':r.nodes,'单元':r.elements,...columns(analysis,r)})))}
<h2>网格敏感性</h2><aside>${escape(status)}${checks.length?list(checks):''}</aside>
<p>变化率取相邻两次结果的差值绝对值除以较细网格的结果绝对值。检查要求单元数量增加。局部尺寸保持不变，峰值可能受载荷、约束和几何突变影响。请结合局部细化和边界条件复核结果。</p>
${analysis==='modal'?'<p>按频率次序比较，未做振型配对。振型图只表示相对形状，不能据此读取实际振幅。</p>':''}
${result.messages.length?'<h2>Mechanical 消息</h2>'+list(result.messages.map(m=>m.severity+' '+m.message)):''}
<h2>最终网格云图</h2>${result.images.map((file,i)=>'<figure><figcaption>'+escape(captions[path.parse(file).name]||'第 '+(i+1)+' 阶振型')+'</figcaption><img src="'+escape(path.basename(file))+'" alt="结果云图"></figure>').join('')}
<p><a href="study.json">计算参数</a>　<a href="geometry.json">几何清单</a>　<a href="scopes.json">选取对象</a>　<a href="results.json">原始数据</a></p></html>`;
  const file=path.join(dir,'report.html');
  fs.writeFileSync(file,html);
  return file;
}
