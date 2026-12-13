import fs from 'node:fs';
import path from 'node:path';
import {z} from 'zod';
import {required, submit} from './jobs.js';

const input = {
  diameterMm:z.number().min(.5).max(6).default(3),
  gapMm:z.number().min(.1).max(80).default(20).describe('Initial gap from bottom of drop to plate'),
  cellMm:z.number().min(.01).max(.5).default(.15),
  nearWallLayers:z.number().int().min(0).max(30).default(4).describe('Number of base rows to split in half at plate'),
  contactAngleDeg:z.number().min(5).max(175).default(90),
  gravityMS2:z.number().positive().max(30).default(9.81),
  surfaceTensionNm:z.number().min(.01).max(.1).default(.0728),
  timeStepUs:z.number().int().min(1).max(200).default(100),
  durationMs:z.number().positive().max(300).default(80),
  frameEvery:z.number().int().min(1).max(200).default(5),
  maxIterations:z.number().int().min(5).max(100).default(30),
  massTolerancePercent:z.number().min(.001).max(2).default(1)
};

export function validateDrop(cfg) {
  const {diameterMm:d, gapMm:h, cellMm:dx, nearWallLayers:k, durationMs, timeStepUs, frameEvery} = cfg;
  const n = durationMs*1000/timeStepUs;
  const cells = (Math.ceil((h+2.5*d)/dx)+k)*Math.ceil(2.5*d/dx);
  if (d < 12*dx || h < 2*dx || k*dx > h)
    throw Error('Require at least 12 cells across diameter, 2 in gap and refinement within gap');
  if (Math.abs(n-Math.round(n))>1e-7 || Math.round(n)<1 || Math.round(n)>10000)
    throw Error('durationMs must cover 1 to 10000 whole time steps');
  const frames = Math.ceil(Math.round(n)/frameEvery)+1;
  if (cells>100000 || frames>601 || frames*cells>8000000)
    throw Error('Limit 100000 cells, 601 frames and 8 million exported cell records');
}

export function vofTool(python, fluent, workbench) {
  function run(settings) {
    validateDrop(settings);
    if (!fs.existsSync(fluent) || !fs.existsSync(workbench))
      throw Error('Check AWP_ROOT231 for Fluent and Workbench');
    return submit('vof',python,dir=>{
      fs.writeFileSync(path.join(dir,'settings.json'),JSON.stringify(settings,null,2));
      const folder = path.join(import.meta.dirname,'fluent');
      fs.copyFileSync(path.join(folder,'link.wbjn'),path.join(dir,'link.wbjn'));
      return {args:['-E','-s',path.join(folder,'run_drop.py'),fluent,workbench],
        env:{MPLCONFIGDIR:path.join(dir,'plot-cache')}};
    },dir=>{
      const result = JSON.parse(fs.readFileSync(required(dir,'results.json'),'utf8'));
      if (typeof result.converged!=='boolean' || !Number.isFinite(result.maxMassDriftPercent) ||
          result.steps!==Math.round(settings.durationMs*1000/settings.timeStepUs))
        throw Error('Incomplete VOF results');
      const files = {};
      for (const name of ['settings.json','drop.msh','run.jou','flow.cas.h5','flow.dat.h5','fluent.wbpj',
        'fraction.png','pressure.png','velocity.png','drop.mp4','preview.png','report.html',
        'results.json','history.csv','residuals.csv']) files[name]=required(dir,name);
      return {...result,files};
    });
  }
  return ['vof','Transient axisymmetric Fluent VOF. A spherical water drop falls from rest in still air onto a horizontal plate. Constant room-temperature properties, static contact angle, closed chamber. Poll ansys231_job for MP4, Mandarin report and restart files. Inspect converged, mass drift and firstContactMs (null if no wet frame).',input,run];
}
