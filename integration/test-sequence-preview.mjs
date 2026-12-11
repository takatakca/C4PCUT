import {test} from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import {readFileSync} from "node:fs";
const ui=vm.runInNewContext(readFileSync(new URL("../web/sequence-preview.js",import.meta.url),"utf8")+"\nSequencePreview;");
const clips=[{id:0,start:0,end:2},{id:1,start:2,end:4},{id:2,start:4,end:6}];
test("edited output clock excludes trims and unselected source gaps",()=>{
  const p=ui.build(clips,{0:{start:.5,end:1.5},2:{start:4.5,end:6}},new Set([2,0]));
  assert.equal(p.total,2.5);assert.equal(p.ranges.length,2);
  assert.equal(p.ranges[1].offset,1);
  assert.equal(ui.locate(p,0).source,.5);
  assert.equal(ui.locate(p,1).source,4.5);
  assert.equal(ui.locate(p,1.5).source,5);
  assert.equal(ui.locate(p,2.5).source,6);
  assert.equal(ui.position(p.ranges[1],5),1.5);
  assert.equal(ui.position(p.ranges[0],8),1);
});
test("empty and invalid ranges are safe",()=>{
  assert.equal(ui.locate(ui.build(clips,{},new Set()),0),null);
  assert.equal(ui.build(clips,{0:{start:-1,end:2}},new Set([0])).total,0);
  assert.equal(ui.locate(ui.build(clips,{},new Set([0])),NaN),null);
});

test("explicit output order drives edited positions; stale and duplicate IDs are discarded",()=>{
  const p=ui.build(clips,{},new Set([0,2]),[2,2,99,0]);
  assert.equal(p.ranges[0].id,2);assert.equal(p.ranges[1].id,0);
  assert.equal(ui.locate(p,0).source,4);assert.equal(ui.locate(p,2).source,0);
  assert.equal(JSON.stringify(ui.ordered(clips,new Set([0,1,2]),[2,0])),"[2,0,1]");
});

test("duration preserving transition peaks at edited boundary and clamps short scenes",()=>{const p=ui.build(clips,{},new Set([0,2]),[2,0]);const s={mode:"dip_white",seconds:1};assert.equal(ui.transitionAt(p,2,s),1);assert.equal(ui.transitionAt(p,1,s),0);assert.equal(ui.transitionAt(p,2,{mode:"cut",seconds:1}),0);assert.equal(ui.transitionAt(p,2,{mode:"dissolve",seconds:1}),0);assert.ok(Math.abs(ui.transitionAt(p,2.25,s)-.5)<1e-9);});
test("monitor dissolve layer mirrors the renderer's handles",()=>{
  const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-9,x+" vs "+y);
  const p=ui.build(clips,{0:{start:.5,end:1.5},2:{start:4.5,end:5.5}},new Set([0,2]));const s={mode:"dissolve",seconds:.6};
  assert.equal(ui.dissolveAt(p,.1,s,6,.3),null);assert.equal(ui.dissolveAt(p,.1,s,6).phase,"arm");
  let d=ui.dissolveAt(p,.5,s,6);assert.equal(d.phase,"arm");near(d.source,4.2);assert.equal(d.opacity,0);
  d=ui.dissolveAt(p,.85,s,6);assert.equal(d.phase,"in");near(d.opacity,.25);near(d.source,4.35);
  d=ui.dissolveAt(p,1,s,6);assert.equal(d.phase,"out");near(d.opacity,.5);near(d.source,1.5);
  d=ui.dissolveAt(p,1.15,s,6);near(d.opacity,.25);near(d.source,1.65);
  assert.equal(ui.dissolveAt(p,1.3,s,6),null);
  assert.equal(ui.dissolveAt(p,1,{mode:"dip_black",seconds:.6},6),null);
  assert.equal(ui.dissolveAt(p,1,{mode:"cut",seconds:.5,cuts:{0:s}},6).phase,"out");
  assert.equal(ui.dissolveAt(p,1,s,NaN),null);
  const q=ui.build(clips,{},new Set([0,2]),[2,0]);assert.equal(ui.dissolveAt(q,2,s,6),null);
  near(ui.dissolveHalf({duration:1,end:5.9},{duration:1,start:2},s,6),3/30);
  assert.equal(ui.dissolveHalf({duration:1,end:1},{duration:1,start:.02},s,6),0);
});
test("per-cut transition follows the outgoing scene",()=>{const p=ui.build(clips,{},new Set([0,2]),[2,0]);const s={mode:"cut",seconds:1,cuts:{2:{mode:"dip_black",seconds:1},0:{mode:"dip_white",seconds:1}}};const st=ui.transitionState(p,2,s);assert.equal(st.opacity,1);assert.equal(st.mode,"dip_black");assert.equal(ui.transitionAt(p,1,s),0);const q=ui.build(clips,{},new Set([0,2]),[0,2]);assert.equal(ui.transitionState(q,q.ranges[1].offset,s).mode,"dip_white");assert.equal(ui.transitionAt(p,2,{mode:"dip_white",seconds:1,cuts:{2:{mode:"dissolve",seconds:1}}}),0);assert.equal(ui.cutSetting(s,5),s);});
