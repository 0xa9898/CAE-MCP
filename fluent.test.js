import test from 'node:test';
import assert from 'node:assert/strict';
import {flowSchema} from './fluent.js';

test('Fluent sample and repeatable boundaries',()=>{
  const input=flowSchema.parse({});
  assert.equal(input.fluid,'water-liquid');
  assert.equal(input.viscous,'sst');
  assert.equal(input.mesh.quarterCells,8);
  assert.deepEqual(input.inletCenterMm,[0,0,0]);
  assert.equal(flowSchema.parse({pressurePa:-10,fluid:'air'}).pressurePa,-10);
});

test('reject journal fragments, unknown options and degenerate mesh requests',()=>{
  const {mesh}=flowSchema.parse({});
  for(const item of [
    {inletCenterMm:[0,0]}, {velocityMS:'1\n/exit'}, {velocityMS:0}, {residual:1},
    {viscous:'custom'}, {script:'flow.jou'}, {maxIterations:0}, {temperatureK:NaN},
    {mesh:{...mesh,quarterCells:7}}, {mesh:{...mesh,firstLayerMm:0}}, {mesh:{...mesh,axialMm:0}}
  ]) assert.equal(flowSchema.safeParse(item).success,false);
});
