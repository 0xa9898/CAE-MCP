import assert from 'node:assert/strict';
import {session} from './client.js';

await session('ansys231',async ({execute})=>{
  const quick = process.argv.includes('--quick');
  const {result:r} = await execute('vof',quick ? {durationMs:2,frameEvery:2,contactAngleDeg:75} : {});
  assert.equal(r.steps,quick ? 20 : 800);
  assert.equal(r.frames,quick ? 11 : 161);
  assert.ok(r.initialErrorPercent<1 && r.massConserved);
  if (quick) {
    assert.equal(r.firstContactMs,null);
    assert.ok(r.finalHeightMm<21.5 && r.finalHeightMm>21.45);
  } else {
    assert.ok(r.firstContactMs>60 && r.firstContactMs<70);
    assert.ok(r.maxWetDiameterMm>3);
  }
  assert.ok(r.converged,'Inspect residuals.csv and history.csv');
});
