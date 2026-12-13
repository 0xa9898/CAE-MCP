import assert from 'node:assert/strict';
import test from 'node:test';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {z} from 'zod';
import {mechanicalInput,validateStudy,assess} from './mechanical.js';
import {writeReport} from './report.js';

const parse=raw=>z.strictObject(mechanicalInput).parse(raw);
const plate=parse(JSON.parse(fs.readFileSync(new URL('./plate-study.json',import.meta.url))));
const pair={...plate,mesh:{sizesMm:[6,4],local:[],tolerancePercent:5}};
const coarse={sizeMm:6,nodes:9755,elements:1821,stressMPa:51.631,displacementMm:.15432,reactionN:[0,0,1000]};
const fine={sizeMm:4,nodes:24813,elements:4976,stressMPa:58.749,displacementMm:.15444,reactionN:[0,0,1000]};

test('study schema restricts selectors, dimensions, contact type and material',()=>{
  validateStudy(plate);
  for(const fixed of [{by:'side',side:'XMinimum'},{by:'faces',ids:[]},{by:'edges',ids:[-5]},{by:'center',centerMm:[0,2]}])
    assert.throws(()=>parse({...plate,setup:{...plate.setup,fixed}}));
  assert.throws(()=>parse({...plate,material:{youngMPa:-1,poisson:.5,densityKgM3:0}}));
  assert.throws(()=>parse({...plate,setup:{...plate.setup,script:'exec()'}}));
  assert.throws(()=>parse({...plate,contacts:[{type:'frictionless',source:plate.setup.fixed,target:plate.setup.fixed}]}));
});

test('reject duplicate meshes, null load, and missing conductivity',()=>{
  assert.throws(()=>validateStudy({...plate,mesh:{sizesMm:[4,4]}}),/decreasing/);
  const load={...plate.setup.loads[0],forceN:[0,0,0]};
  assert.throws(()=>validateStudy({...plate,setup:{...plate.setup,loads:[load]}}),/zero/);
  assert.throws(()=>validateStudy({...plate,material:{youngMPa:1},setup:{type:'thermal'}}),/conductivity/);
});

test('report displacement and peak stress sensitivity separately',()=>{
  const c=assess(pair,[{...coarse},{...fine}]);
  assert.ok(c.changes[0].percent.displacementMm<.1);
  assert.ok(c.changes[0].percent.stressMPa>12);
  assert.equal(c.lastPairWithinTolerance,false);
  assert.equal(assess({...plate,mesh:{sizesMm:[4]}},[{...fine}]).lastPairWithinTolerance,null);
  assert.throws(()=>assess(pair,[{...coarse},{...fine,reactionN:[0,0,950]}]),/imbalance/);
  assert.throws(()=>assess(pair,[{...coarse}]),/Incomplete/);
});

test('invalid modal spectra and thermal boundary results fail',()=>{
  const modal={setup:{type:'modal',modes:2},mesh:{sizesMm:[4]}};
  for(const frequenciesHz of [[100],[100,-1],[200,100],[100,NaN]])
    assert.throws(()=>assess(modal,[{...fine,frequenciesHz}]),/frequencies/);
  const heat={setup:{type:'thermal',temperatures:[{celsius:20},{celsius:100}]},mesh:modal.mesh};
  assert.throws(()=>assess(heat,[{...fine,minC:20,maxC:50,heatFluxWmm2:.01}]),/thermal/);
});

test('HTML report escapes model text and uses local plot links',t=>{
  const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'cae-report-'));
  const rows=[{...coarse},{...fine}];
  const result={analysis:'static',rows,convergence:assess(pair,rows),
    bodies:[{body:1,material:'<steel>',volumeMm3:50,faces:6,edges:12}],
    messages:[{severity:'Warning',message:'<script>text</script>'}],images:['stress.png']};
  const file=writeReport(tmp,pair,result);
  t.after(()=>{fs.unlinkSync(file);fs.rmdirSync(tmp);});
  const html=fs.readFileSync(file,'utf8');
  assert.ok(html.includes('&lt;steel&gt;') && !html.includes('<script>'));
  assert.match(html,/未通过/);
  assert.match(html,/src="stress.png"/);
});
