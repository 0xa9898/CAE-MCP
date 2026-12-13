import assert from 'node:assert/strict';
import {session} from './client.js';

const [geometry,mode='empty'] = process.argv.slice(2);
if(!geometry || !['empty','brim','plan','long'].includes(mode))
  throw Error('Supply an absolute path to the 7 mm wide example PRT or STEP, then empty | brim | plan | long');
const extra = {
  empty:{},
  brim:{initialDepthMm:1.5,dropCount:1,tailMs:20,sampleMs:1,iterations:42},
  plan:{dropCount:65,sampleMs:4,intervalMs:30,tailMs:200,prepareOnly:true},
  long:{dropCount:65,sampleMs:4,intervalMs:30,tailMs:200}
};
await session('ansys231',async ({execute})=>{
  const {result:r} = await execute('vof_tank',{geometry,...extra[mode]});
  if(mode==='plan') {
    assert.equal(r.plan.steps,29900);
    assert.equal(r.plan.durationMs,13000);
    return;
  }
  assert.equal(r.steps,{empty:568,brim:100,long:29900}[mode]);
  assert.ok(Math.abs(r.capacityMm3-828.53)<.1);
  assert.ok(r.converged,'Inspect results.json, residuals.csv and history.csv');
});
