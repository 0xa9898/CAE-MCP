import assert from 'node:assert/strict';
import {session} from './client.js';

await session('ansys231',async ({call,execute})=>{
  console.log(await call('info'));
  const {result} = await execute('bar',{length:100,width:10,height:10,young:200000,poisson:0,
    force:1000,direction:'X',mesh:2.5});
  const expected = 1000*100/(10*10*200000);
  assert.ok(Math.abs(result.meanEndDisplacementMm/expected-1)<0.0001,'Check axial displacement vs FL/EA');
  if (process.argv[2]) await execute('project',{geometry:process.argv[2]});
});
