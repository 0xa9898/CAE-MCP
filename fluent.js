import fs from 'node:fs';
import path from 'node:path';
import {z} from 'zod';
import {localFile,required,submit} from './jobs.js';
import {vofTool} from './vof.js';
import {tankTool} from './tank.js';

const positive=z.number().positive();
const input={
  geometry:z.string().min(1).optional().describe('Absolute local mm pipe .prt or .stp/.step. Omit to build the NX10 20 mm bore elbow example.'),
  inletCenterMm:z.array(z.number().min(-1e5).max(1e5)).length(3).default([0,0,0]),
  fluid:z.enum(['water-liquid','air']).default('water-liquid'),
  viscous:z.enum(['sst','laminar']).default('sst'),
  velocityMS:positive.max(100).default(1),
  pressurePa:z.number().min(-90000).max(1e7).default(0),
  temperatureK:z.number().min(200).max(1000).default(293.15),
  mesh:z.strictObject({
    axialMm:positive.min(.01).max(1000),
    quarterCells:z.number().int().min(4).max(32).multipleOf(2),
    layers:z.number().int().min(2).max(20),
    firstLayerMm:positive.min(.00001).max(100),
    growth:z.number().min(1).max(1.6)
  }).default({axialMm:3,quarterCells:8,layers:6,firstLayerMm:.06,growth:1.3}),
  maxIterations:z.number().int().min(1).max(3000).default(350),
  residual:positive.min(1e-7).max(.001).default(.0001),
  massTolerancePercent:positive.min(.0001).max(1).default(.1)
};
export const flowSchema=z.strictObject(input);

export function fluentTools(base,workbench) {
  const python=process.env.CAE_CFD_PYTHON||path.join(import.meta.dirname,'.venv-cfd','Scripts','python.exe');
  const fluent=path.join(base,'fluent','ntbin','win64','fluent.exe');
  const nxBase=process.env.UGII_BASE_DIR||'C:/Program Files/Siemens/NX 10.0';
  const nx=path.join(process.env.UGII_ROOT_DIR||path.join(nxBase,'UGII'),'run_journal.exe');
  const info={fluentInstalled:fs.existsSync(fluent),cfdPythonInstalled:fs.existsSync(python),nxJournalInstalled:fs.existsSync(nx)};
  function run({geometry,...settings}){
    const src=geometry&&localFile(geometry,['.step','.stp','.prt']);
    const native=!src||path.extname(src).toLowerCase()==='.prt';
    if(!info.fluentInstalled||!fs.existsSync(workbench)) throw Error('Check AWP_ROOT231 for Fluent and Workbench');
    if(native&&!info.nxJournalInstalled) throw Error('NX 10 required for PRT and sample. Supply STEP or configure UGII_BASE_DIR.');
    if(settings.fluid==='water-liquid'&&(settings.temperatureK<273.16||settings.temperatureK>373.15))
      throw Error('Use 273.16 to 373.15 K for this single-phase water workflow');
    return submit('fluent',python,dir=>{
      if(src) fs.copyFileSync(src,path.join(dir,native?'input.prt':'pipe.step'));
      fs.writeFileSync(path.join(dir,'settings.json'),JSON.stringify(settings,null,2));
      const folder=path.join(import.meta.dirname,'fluent');
      for(const file of ['link.wbjn','elbow.vb']) fs.copyFileSync(path.join(folder,file),path.join(dir,file));
      return {args:['-E','-s',path.join(folder,'run_flow.py'),fluent,workbench,nx],
        env:{UGII_BASE_DIR:nxBase,MPLCONFIGDIR:path.join(dir,'plot-cache')}};
    },dir=>{
      const read=name=>JSON.parse(fs.readFileSync(required(dir,name),'utf8'));
      const results=read('results.json');
      if(!Number.isFinite(results.pressureDropPa)||typeof results.converged!=='boolean')
        throw Error('Incomplete Fluent results');
      const files={};
      for(const name of ['pipe.step','fluid.step','pipe.msh','run.jou','flow.cas.h5','flow.dat.h5','fluent.wbpj',
        'pressure.png','velocity.png','streamlines.png','residuals.png','report.html','field.csv'])
        files[name]=required(dir,name);
      if(!src) files['elbow.prt']=required(dir,'elbow.prt');
      return {...results,files};
    });
  }
  return {info,vof:vofTool(python,fluent,workbench),tank:tankTool(python,fluent,workbench,nx,nxBase),
    tool:['fluent','Solve steady 3D single-phase water or air flow through a constant-bore round pipe with two straight ends and up to one planar circular bend. Supply a hollow NX STEP/PRT with annular ends and inlet center in mm, or omit geometry for the NX elbow. Velocity inlet, pressure outlet, adiabatic no-slip wall, graded hex layers, SST or laminar. Check converged and massImbalancePercent. Poll ansys231_job for editable Fluent and Workbench files, plots and Chinese report.',input,run]};
}
