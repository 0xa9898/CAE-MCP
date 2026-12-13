import test from 'node:test';
import assert from 'node:assert/strict';
import {session} from './client.js';

test('ANSYS MCP handshake, schema and validation without a license',async ()=>{
  delete process.env.ANSYS_TRUSTED_SCRIPTS;
  await session('ansys231',async ({call,client})=>{
    const names = (await client.listTools()).tools.map(t=>t.name);
    assert.deepEqual(names.sort(), ['ansys231_bar','ansys231_fluent','ansys231_geometry','ansys231_info','ansys231_job','ansys231_mechanical','ansys231_project','ansys231_repeat','ansys231_vof','ansys231_vof_tank']);
    await assert.rejects(call('vof_tank',{geometry:'relative.prt'}));
    await assert.rejects(call('vof_tank',{geometry:'relative.prt',frequencyHz:0}));
    await assert.rejects(call('vof_tank',{geometry:'relative.prt',initialDepthMm:-1}));
    await assert.rejects(call('vof',{contactAngleDeg:180}));
    await assert.rejects(call('vof',{diameterMm:'3\n/exit'}));
    await assert.rejects(call('vof',{durationMs:1,timeStepUs:75}),/whole time steps/);
    await assert.rejects(call('vof',{cellMm:.5}),/12 cells/);
    await assert.rejects(call('vof',{frameEvery:1}),/601 frames/);
    await assert.rejects(call('fluent',{velocityMS:0}));
    await assert.rejects(call('fluent',{geometry:'relative.stp'}));
    await assert.rejects(call('fluent',{fluid:'water-liquid\n/exit'}));
    await assert.rejects(call('repeat',{id:'../'}));
    await assert.rejects(call('geometry',{geometry:'relative.step'}));
    await assert.rejects(call('mechanical',{geometry:'relative.step',setup:{type:'static'},mesh:{sizesMm:[4]}}));
    assert.equal((await call('info')).customScripts,false);
    await assert.rejects(call('job',{id:'../'}));
    await assert.rejects(call('project',{geometry:'relative.stp'}));
    const bar = {length:100,width:10,height:10,force:1000};
    await assert.rejects(call('bar',{...bar,mesh:0.01}),/mesh size/);
    await assert.rejects(call('bar',{...bar,force:0}));
    await assert.rejects(call('bar',{...bar,poisson:0.5}));
    await assert.rejects(call('bar',{...bar,direction:'X\n/EXIT'}));
    assert.deepEqual((await call('info')).active,[]);
  });
});
