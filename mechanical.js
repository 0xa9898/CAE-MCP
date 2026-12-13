import {z} from 'zod';
import fs from 'node:fs';
import path from 'node:path';
import {localFile,required,submit,root} from './jobs.js';
import {writeReport} from './report.js';

const positive=z.number().positive().max(1e12);
const mm=z.number().min(.01).max(1e5);
const xyz=z.array(z.number().min(-1e8).max(1e8)).length(3);
const ids=z.array(z.number().int().positive()).min(1).max(128);
const scope=z.discriminatedUnion('by',[
  z.strictObject({by:z.literal('side'),side:z.enum(['Xmin','Xmax','Ymin','Ymax','Zmin','Zmax'])}),
  z.strictObject({by:z.literal('center'),centerMm:xyz,surface:z.enum(['plane','cylinder','any']).default('any'),toleranceMm:mm.default(.01)}),
  z.strictObject({by:z.literal('faces'),ids}),
  z.strictObject({by:z.literal('edges'),ids})
]);
const sizing=z.strictObject({scope,sizeMm:mm});
const mesh=z.strictObject({
  sizesMm:z.array(mm).min(1).max(4),
  local:z.array(sizing).max(24).default([]),
  tolerancePercent:z.number().positive().max(100).default(5)
});
const load=z.strictObject({scope,forceN:xyz,remote:z.strictObject({pointMm:xyz,radiusMm:mm}).optional()});
const material=z.strictObject({
  youngMPa:positive,poisson:z.number().min(-.99).max(.4999),
  densityKgM3:positive,conductivityWmK:positive.optional()
});
const condition=z.strictObject({scope,celsius:z.number().min(-273.15).max(1e4)});
const contact=z.strictObject({source:scope,target:scope,type:z.literal('bonded')});
const setup=z.discriminatedUnion('type',[
  z.strictObject({type:z.literal('static'),fixed:scope,loads:z.array(load).min(1).max(20)}),
  z.strictObject({type:z.literal('modal'),fixed:scope,modes:z.number().int().min(1).max(30).default(6)}),
  z.strictObject({type:z.literal('thermal'),temperatures:z.array(condition).min(2).max(20)})
]);
export const geometryInput={geometry:z.string().min(1)};
export const mechanicalInput={...geometryInput,setup,mesh,material:material.optional(),
  contacts:z.array(contact).max(32).default([])};
export const repeatInput={id:z.uuid(),geometry:geometryInput.geometry.optional(),setup:setup.optional(),
  mesh:mesh.optional(),material:material.optional(),contacts:z.array(contact).max(32).optional()};

// Parse again when reusing a saved study. Only input data is reused, never a job's scripts.
export function repeatStudy({id,...overrides}) {
  const dir=path.join(root,z.uuid().parse(id));
  const previous=read(dir,'status.json');
  if(previous.state!=='completed'||!previous.result?.solved) throw Error('Expected a completed Mechanical solve');
  const saved=read(dir,'study.json');
  if(overrides.geometry) {
    for(const key of ['setup','mesh','contacts']){
      if(overrides[key]!==undefined) continue;
      const usesIds=item=>item && typeof item==='object' &&
        (item.by==='faces'||item.by==='edges'||Object.values(item).some(usesIds));
      if(usesIds(saved[key])) throw Error('Provide updated '+key+' for the new STEP. IDs may change.');
    }
    if(!overrides.setup && saved.setup?.loads?.some(load=>load.remote))
      throw Error('Provide setup with the remote force point on the new geometry');
  }
  return z.strictObject(mechanicalInput).parse({...saved,geometry:path.join(dir,'geometry.stp'),...overrides});
}

export function validateStudy({setup,mesh,material,contacts}) {
  const sizes=mesh.sizesMm;
  if(sizes.some((x,i)=>i && x>=sizes[i-1])) throw Error('Mesh sizes must be strictly decreasing');
  if(setup.type==='static') for(const load of setup.loads) {
    if(!Math.hypot(...load.forceN)) throw Error('Force cannot be zero');
    if(load.remote && load.scope.by==='edges') throw Error('Use a face for remote forces');
  }
  if(setup.type==='thermal'){
    if(material && !material.conductivityWmK) throw Error('Thermal material requires conductivityWmK');
    if(new Set(setup.temperatures.map(t=>t.celsius)).size===1) throw Error('Specify different boundary temperatures');
  }
  for(const c of contacts) if(c.source.by==='edges'||c.target.by==='edges') throw Error('Contact requires faces');
}

const analyses={static:'Static Structural',modal:'Modal',thermal:'Steady-State Thermal',inspect:'Static Structural'};
export function mechanical(wb,base,input) {
  const type=input.setup?.type ?? 'inspect';
  if(input.setup) validateStudy(input);
  const source=localFile(input.geometry,['.stp','.step']);
  return submit('mechanical-'+type,wb,dir=>{
    const {geometry,...settings}=input;
    fs.copyFileSync(source,path.join(dir,'geometry.stp'));
    fs.writeFileSync(path.join(dir,'study.json'),JSON.stringify(settings,null,2));
    for(const file of ['mechanical.wbjn','mechanical.py'])
      fs.copyFileSync(path.join(import.meta.dirname,file),path.join(dir,file));
    const env={MCP_ANALYSIS:analyses[type]};
    const lang=path.join(base,'commonfiles','Language','en-us');
    if(fs.existsSync(path.join(lang,'fx0.msb')) && !fs.existsSync(path.join(process.env.CADOE_LIBDIR231||'','fx0.msb')))
      env.CADOE_LIBDIR231=lang;
    return {args:['-B','-R',path.join(dir,'mechanical.wbjn')],env};
  },dir=>verifyStudy(dir,input));
}

const read=(dir,file)=>JSON.parse(fs.readFileSync(required(dir,file),'utf8'));
const finite=(...values)=>values.every(Number.isFinite);

function metrics(type,row) {
  if(type==='modal') return Object.fromEntries(row.frequenciesHz.map((f,i)=>['mode'+(i+1)+'Hz',f]));
  if(type==='thermal') return {heatFluxWmm2:row.heatFluxWmm2};
  return {displacementMm:row.displacementMm,stressMPa:row.stressMPa};
}

export function assess({setup,mesh}, rows) {
  if(!Array.isArray(rows)||rows.length!==mesh.sizesMm.length) throw Error('Incomplete mesh sequence');
  let last;
  const changes=[];
  for(const [i,row] of rows.entries()){
    if(row.sizeMm!==mesh.sizesMm[i]||![row.nodes,row.elements].every(n=>Number.isInteger(n)&&n>0))
      throw Error('Invalid mesh output');
    if(setup.type==='static'){
      if(!finite(row.displacementMm,row.stressMPa)||row.displacementMm<0||row.stressMPa<0||
        !Array.isArray(row.reactionN)||row.reactionN.length!==3||!finite(...row.reactionN)) throw Error('Invalid static results');
      const residual=row.reactionN.map((r,k)=>setup.loads.reduce((sum,load)=>sum+load.forceN[k],r));
      const total=setup.loads.reduce((n,load)=>n+Math.hypot(...load.forceN),0);
      row.forceResidualPercent=100*Math.hypot(...residual)/total;
      if(row.forceResidualPercent>0.5) throw Error('Force imbalance exceeds 0.5%. Check constraints and load scopes.');
    } else if(setup.type==='modal'){
      const f=row.frequenciesHz;
      if(!Array.isArray(f)||f.length!==setup.modes||!f.every((x,j)=>Number.isFinite(x)&&x>0&&(!j||x>=f[j-1])))
        throw Error('Expected ordered positive natural frequencies');
    } else {
      const t=setup.temperatures.map(b=>b.celsius);
      if(!finite(row.minC,row.maxC,row.heatFluxWmm2)||row.heatFluxWmm2<0||
        row.minC>Math.min(...t)+.01||row.maxC<Math.max(...t)-.01)
        throw Error('Invalid thermal results or boundary temperatures');
    }
    const current=metrics(setup.type,row);
    if(last){
      const percent={};
      for(const [key,x] of Object.entries(current)){
        const prev=last[key];
        percent[key]=x===prev?0:x===0?null:100*Math.abs(x-prev)/Math.abs(x);
      }
      changes.push({sizeMm:row.sizeMm,percent,
        withinTolerance:row.elements>rows[i-1].elements&&Object.values(percent).every(n=>Number.isFinite(n)&&n<=mesh.tolerancePercent)});
    }
    last=current;
  }
  return {tolerancePercent:mesh.tolerancePercent,changes,lastPairWithinTolerance:changes.at(-1)?.withinTolerance??null};
}

export function verifyStudy(dir,input) {
  required(dir,'saved.txt');
  const project=required(dir,'analysis.wbpj');
  const geometryFile=required(dir,'geometry.json');
  const bodies=read(dir,'geometry.json');
  if(!bodies.length || bodies.some(b=>!b.faces.length||!(b.volumeMm3>0))) throw Error('Missing solid geometry');
  const analysis=input.setup?.type??'inspect';
  const baseResult={analysis,project,geometryFile,solved:false,bodies:bodies.map(b=>({
    body:b.body,name:b.name,material:b.material,volumeMm3:b.volumeMm3,boundsMm:b.boundsMm,faces:b.faces.length,edges:b.edges.length
  }))};
  if(analysis==='inspect') return {...baseResult,preview:bodies[0].faces.slice(0,40),edgePreview:bodies[0].edges.slice(0,40)};
  const rows=read(dir,'results.json');
  const convergence=assess(input,rows);
  const plots=analysis==='static'?['deformation','stress']:analysis==='thermal'?['temperature','flux']:
    Array.from({length:Math.min(input.setup.modes,3)},(_,i)=>'mode'+(i+1));
  const images=plots.map(name=>required(dir,name+'.png'));
  const solver=path.join(dir,'analysis_files','dp0','SYS','MECH');
  const resultFile=required(solver,analysis==='thermal'?'file.rth':'file.rst');
  const solverLog=required(solver,'solve.out');
  if(/\*\*\*\s*(FATAL|ERROR)\s*\*\*\*/i.test(fs.readFileSync(solverLog,'utf8'))) throw Error('Solver errors in '+solverLog);
  const messages=read(dir,'messages.json');
  const result={...baseResult,solved:true,rows,convergence,images,resultFile,solverLog,
    scopes:read(dir,'scopes.json'),messages};
  result.report=writeReport(dir,input,result);
  return result;
}
