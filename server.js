import path from 'node:path';
import fs from 'node:fs';
import {z} from 'zod';
import {serve,submit,required,localFile,tail} from './jobs.js';
import {mechanical,mechanicalInput,geometryInput,repeatStudy,repeatInput} from './mechanical.js';
import {fluentTools} from './fluent.js';

const base = process.env.AWP_ROOT231 || 'C:/Program Files/ANSYS Inc/v231';
const mapdl = path.join(process.env.ANSYS231_DIR || path.join(base,'ANSYS'),'bin','winx64','ANSYS231.exe');
const wb = path.join(base,'Framework','bin','Win64','RunWB2.exe');
const args = ['-b','-smp','-np','2','-j','model','-i','input.dat','-o','solve.out'];
const wbArgs = dir => ['-B','-R',path.join(dir,'run.wbjn')];
const mm = z.number().min(0.01).max(100000);

function solve({length,width,height,force,young,poisson,direction,mesh}) {
  const size = mesh || Math.min(width,height)/4;
  const counts = [length,width,height].map(x=>Math.max(1,Math.ceil(x/size)));
  if (counts.reduce((a,b)=>a*b,1)>150000) throw Error('Increase mesh size. Limit is 150000 estimated elements.');
  return submit('bar',mapdl,dir=>{
    const input = [
      '/PREP7','ET,1,SOLID185','MP,EX,1,'+young,'MP,PRXY,1,'+poisson,
      'BLOCK,0,'+length+',0,'+width+',0,'+height,'MSHKEY,1','MSHAPE,0,3D','ESIZE,'+size,'VMESH,ALL',
      'NSEL,S,LOC,X,0','D,ALL,ALL,0','NSEL,S,LOC,X,'+length,
      '*GET,nend,NODE,0,COUNT',
      direction==='X' ? 'SF,ALL,PRES,'+(-force/(width*height)) : 'F,ALL,F'+direction+','+force+'/nend',
      'ALLSEL,ALL','FINISH','/SOLU','ANTYPE,STATIC','SOLVE','FINISH',
      '/POST1','SET,LAST','NSEL,S,LOC,X,'+length,'*GET,nend,NODE,0,COUNT',
      'nd=0','usum=0','*DO,ii,1,nend','nd=NDNEXT(nd)','usum=usum+U'+direction+'(nd)','*ENDDO',
      'umean=usum/nend','ALLSEL,ALL','*GET,nelem,ELEM,0,COUNT',
      '*CFOPEN,results,txt','*VWRITE,umean,nelem,nend','(3E24.15)','*CFCLOS','FINISH','/EXIT,NOSAVE',''
    ];
    fs.writeFileSync(path.join(dir,'input.dat'),input.join('\r\n'));
    return {args};
  },dir=>{
    const data = tail(required(dir,'results.txt')).trim().split(/\s+/).map(Number);
    if (data.length!==3 || !data.every(Number.isFinite) || data[1]<1 || data[2]<1 ||
        data[0]*force<=0) throw Error('Unexpected solver output. Check solve.out');
    return {meanEndDisplacementMm:data[0],direction,elements:data[1],endNodes:data[2],
      resultFile:required(dir,'model.rst')};
  });
}

function project({geometry,analysis}) {
  const src = localFile(geometry,['.stp','.step']);
  return submit('workbench',wb,dir=>{
    fs.copyFileSync(src,path.join(dir,'geometry.stp'));
    fs.copyFileSync(path.join(import.meta.dirname,'project.wbjn'),path.join(dir,'run.wbjn'));
    return {args:wbArgs(dir),env:{MCP_ANALYSIS:analysis}};
  },dir=> {
    required(dir,'saved.txt');
    return {project:required(dir,'analysis.wbpj'),analysis,geometry:path.join(dir,'geometry.stp'),solved:false};
  });
}

const cfd = fluentTools(base,wb);
const tools = [
  cfd.tool,
  cfd.vof,
  cfd.tank,
  ['repeat','Solve a previous completed Mechanical job again as a new project. Pass its id and optional replacement geometry, setup, mesh, material or contacts. Replace whole sections. Recheck IDs and remote force coordinates for new geometry. Poll ansys231_job.',
    repeatInput,input=>mechanical(wb,base,repeatStudy(input))],
  ['geometry','Inspect STEP solids in Workbench. Get face and edge IDs, bounds, centers and types in mm before choosing scopes. Poll ansys231_job.',
    geometryInput,input=>mechanical(wb,base,input)],
  ['mechanical','Solve an editable STEP project in Mechanical. Choose static, constrained modal or steady thermal. Specify coarsest to finest sizesMm. Select a unique planar side, a face by centerMm (including cylindrical walls), or explicit face/edge IDs. Default material comes from Workbench. Specify all bonded contacts for multiple solids. Returns project, mesh comparisons, plots and a Chinese report. Poll ansys231_job.',
    mechanicalInput,input=>mechanical(wb,base,input)],
  ['bar','MAPDL static solid rectangular bar along X, fixed at X=0. Total force as uniform axial traction or equal transverse forces on end nodes. mm, N, MPa. Poll ansys231_job for mean signed end displacement and .rst.',
    {length:mm,width:mm,height:mm,force:z.number().min(-1e10).max(1e10).refine(n=>n!==0),
      young:z.number().min(0.001).max(1e8).default(210000),poisson:z.number().min(0).max(0.49).default(0.3),
      direction:z.enum(['X','Y','Z']).default('Z'),mesh:mm.optional()},solve],
  ['project','Create an unsolved Workbench project linked to a copy of an absolute local STEP file. Poll ansys231_job.',
    {geometry:z.string().min(1),analysis:z.enum(['Static Structural','Modal','Steady-State Thermal']).default('Static Structural')},project]
];
if (process.env.ANSYS_TRUSTED_SCRIPTS) {
  const folder = fs.realpathSync(process.env.ANSYS_TRUSTED_SCRIPTS);
  tools.push(['script','Run a trusted APDL .dat or Workbench .wbjn file with full user privileges. Check logs and results after exit.',
    {name:z.string().regex(/^[A-Za-z0-9_-]+\.(dat|wbjn)$/i)},({name})=>{
      const file = localFile(path.join(folder,name),['.dat','.wbjn']);
      if (path.dirname(file) !== folder) throw Error('Outside trusted directory');
      const isWB = /\.wbjn$/i.test(name);
      return submit('script',isWB ? wb : mapdl,dir=>{
        fs.copyFileSync(file,path.join(dir,isWB?'run.wbjn':'input.dat'));
        return {args:isWB?wbArgs(dir):args};
      },()=>({check:'exit code only'}));
    }]);
}
await serve('ansys231',()=>({mapdl,mapdlInstalled:fs.existsSync(mapdl),wb,wbInstalled:fs.existsSync(wb),
  ...cfd.info,customScripts:!!process.env.ANSYS_TRUSTED_SCRIPTS}),tools);
