import {session} from './client.js';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const geometry=process.argv[2];
await session('ansys231',async ({execute})=>{
  const {result}=await execute('geometry',{geometry});
  const bodies=JSON.parse(fs.readFileSync(result.geometryFile));
  assert.equal(bodies.length,2);
  const sides=bodies.map(body=>({by:'faces',ids:body.faces.filter(f=>Math.abs(f.centerMm[0]-40)<.001).map(f=>f.id)}));
  const {result:solved}=await execute('mechanical',{geometry,setup:{type:'static',fixed:{by:'side',side:'Xmin'},loads:[{scope:{by:'side',side:'Xmax'},forceN:[1000,0,0]}]},mesh:{sizesMm:[3]},contacts:[{type:'bonded',source:sides[0],target:sides[1]}]});
  assert.ok(Math.abs(solved.rows[0].reactionN[0]+1000)<.1);
  assert.ok(Math.abs(solved.rows[0].displacementMm-.002)<.0002);
});
