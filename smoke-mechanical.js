import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {session} from './client.js';

if(!process.argv[2]) throw Error('Pass the four-hole 200 x 100 x 15 mm plate STEP path');
const geometry=path.resolve(process.argv[2]);
const fixed={by:'side',side:'Xmin'};
const right={by:'side',side:'Xmax'};
const material={youngMPa:70000,poisson:.33,densityKgM3:2700,conductivityWmK:155};
const plate=JSON.parse(fs.readFileSync(new URL('./plate-study.json',import.meta.url)));
const cases={
  static:{...plate,geometry},
  modal:{geometry,setup:{type:'modal',fixed,modes:4},mesh:{sizesMm:[5],
    local:[{scope:{by:'center',surface:'cylinder',centerMm:[15,15,7.5]},sizeMm:2.5}]}},
  thermal:{geometry,material,setup:{type:'thermal',temperatures:[
    {scope:fixed,celsius:20},{scope:right,celsius:100}
  ]},mesh:{sizesMm:[5]}}
};
await session('ansys231',async ({execute})=>{
  for(const key of process.argv[3]?[process.argv[3]]:Object.keys(cases)){
    const {result:r}=await execute('mechanical',cases[key]);
    assert.equal(r.solved,true);
    assert.equal(r.bodies[0].faces,10);
    assert.ok(fs.existsSync(r.report));
    assert.ok(r.images.every(file=>fs.statSync(file).size>1000));
    const last=r.rows.at(-1);
    if(key==='static'){
      assert.ok(Math.abs(last.reactionN[2]-1000)<.1);
      assert.ok(Math.abs(last.displacementMm-.154)<.01);
      assert.ok(r.rows.length>=2);
    } else if(key==='modal'){
      assert.ok(last.frequenciesHz[0]>300&&last.frequenciesHz[0]<310);
      assert.equal(last.frequenciesHz.length,4);
    } else {
      assert.equal(r.bodies[0].material,'MCP Solid');
      assert.ok(Math.abs(last.minC-20)<.01&&Math.abs(last.maxC-100)<.01);
      assert.ok(last.heatFluxWmm2>.12 && last.heatFluxWmm2<.14);
    }
  }
});
