import fs from 'node:fs';
import path from 'node:path';
import {z} from 'zod';
import {localFile, required, submit} from './jobs.js';

const input = {
  geometry:z.string().min(1).describe('Absolute mm NX10 PRT or STEP. Horizontal trough, straight along -Y, then 90 degree bend to +X.'),
  diameterMm:z.number().min(1).max(5).default(3),
  frequencyHz:z.number().min(1).max(20).default(5),
  heightMm:z.number().min(3).max(200).default(50).describe('Initial gap, lower surface of drop to channel floor'),
  offsetMm:z.number().min(.5).max(100).default(3.5).describe('On centerline from inner face of closed end'),
  contactAngleDeg:z.number().min(5).max(175).default(100),
  initialDepthMm:z.number().min(0).max(3).default(0),
  cellMm:z.number().min(.2).max(.8).default(.5),
  timeStepUs:z.number().int().min(20).max(250).default(200),
  relaxStepUs:z.number().int().min(20).max(600).default(500),
  dropCount:z.number().int().min(1).max(120).default(2),
  tailMs:z.number().int().min(1).max(500).default(24),
  sampleMs:z.number().int().min(1).max(20).default(2),
  intervalMs:z.number().int().min(1).max(200).default(10),
  iterations:z.number().int().min(5).max(80).default(35),
  prepareOnly:z.boolean().default(false).describe('Make a mesh and journal without starting Fluent. Useful for long campaigns.')
};

export function tankTool(python,fluent,workbench,nx,nxBase) {
  return ['vof_tank','3D transient Fluent water drops in a PP open-ended bent trough. Periodic spherical injection, shortened ballistic fall, no nozzle. Check mass balance, detection thresholds, time horizon and initialDepthMm before interpreting outlet/side inventories. Use ansys231_job.',input,c=>{
    const source = localFile(c.geometry,['.prt','.stp','.step']);
    const native = path.extname(source).toLowerCase()==='.prt';
    if (native && !fs.existsSync(nx)) throw Error('NX10 required for PRT');
    if (!c.prepareOnly && (!fs.existsSync(fluent)||!fs.existsSync(workbench))) throw Error('Check AWP_ROOT231');
    if (c.diameterMm<6*c.cellMm || c.offsetMm<c.diameterMm/2)
      throw Error('Resolve the drop with 6 cells or more and keep it inside the end wall');
    const {geometry,...settings} = c;
    const folder = path.join(import.meta.dirname,'fluent');
    return submit('vof_tank',python,dir=>{
      fs.copyFileSync(source,path.join(dir,native?'input.prt':'tank.step'));
      fs.writeFileSync(path.join(dir,'settings.json'),JSON.stringify(settings,null,2));
      for (const file of ['elbow.vb','link.wbjn']) fs.copyFileSync(path.join(folder,file),path.join(dir,file));
      return {args:['-E','-s',path.join(folder,'run_tank.py'),fluent,workbench,nx],
        env:{UGII_BASE_DIR:nxBase,MPLCONFIGDIR:path.join(dir,'plot-cache')}};
    },dir=>{
      const files = {};
      for(const file of ['tank.step','tank.msh','settings.json','grid.npz','plan.json','run.jou'])
        files[file] = required(dir,file);
      const plan = JSON.parse(fs.readFileSync(files['plan.json'],'utf8'));
      if(c.prepareOnly) return {preparedOnly:true,plan,files};
      for(const file of ['flow.cas.h5','flow.dat.h5','fluent.wbpj','tank.mp4','preview.png',
        'report.html','history.csv','residuals.csv','results.json','pressure.png','velocity.png','fraction.png'])
        files[file] = required(dir,file);
      const r = JSON.parse(fs.readFileSync(files['results.json'],'utf8'));
      if(r.steps!==plan.steps || r.frames!==plan.frames || typeof r.converged!=='boolean' ||
        !Number.isFinite(r.maxMassDriftPercent)) throw Error('Incomplete tank results');
      return {...r,files};
    });
  }];
}
