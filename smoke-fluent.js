import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {session} from './client.js';

const mesh={axialMm:2,quarterCells:10,layers:8,firstLayerMm:.035,growth:1.28};
await session('ansys231',async ({execute})=>{
  const args=process.argv[2]?{geometry:path.resolve(process.argv[2]),mesh}:{};
  const {result:r}=await execute('fluent',args);
  assert.ok(r.converged,'Review solver and flux reports');
  assert.ok(Math.abs(r.volumeMm3-Math.PI*100*(300+20*Math.PI))<.1);
  assert.ok(r.massImbalancePercent<.1 && Math.abs(r.inletKgS-.3136)<.005);
  assert.ok(r.pressureDropPa>0 && r.peakVelocityMS>1);
  for(const file of Object.values(r.files)) assert.ok(fs.statSync(file).size>0);
  const xml=fs.readFileSync(r.files['fluent.wbpj'],'utf8');
  for(const f of ['flow.cas.h5','flow.dat.h5']) assert.ok(xml.includes('$(ProjectName)_files\\user_files\\'+f));
});
