/* Source-time playback plan; does not render or change exported media. */
"use strict";
const SequencePreview=(()=>{
  function ordered(clips,selected,prior=[]){
    const valid=new Set(clips.filter(c=>selected.has(c.id)).map(c=>c.id));
    const order=[];
    for(const id of [...prior,...[...valid].sort((a,b)=>a-b)])if(valid.delete(id))order.push(id);
    return order;
  }
  function build(clips,edits,selected,order=[]){
    let total=0;
    const ranges=[];
    const byId=new Map(clips.map(c=>[c.id,c]));
    for(const id of ordered(clips,selected,order)){
      const base=byId.get(id);
      const edit=edits[base.id]||base;
      if(!Number.isFinite(edit.start)||!Number.isFinite(edit.end)||edit.start<base.start||edit.end>base.end||edit.end<=edit.start)continue;
      const duration=edit.end-edit.start;
      ranges.push({id:base.id,start:edit.start,end:edit.end,offset:total,duration});
      total+=duration;
    }
    return {ranges,total};
  }
  function position(range,time){
    return range.offset+Math.max(0,Math.min(range.duration,time-range.start));
  }
  function locate(plan,time){
    if(!plan.ranges.length||!Number.isFinite(time))return null;
    const output=Math.max(0,Math.min(plan.total,time));
    const index=plan.ranges.findIndex(r=>output<r.offset+r.duration);
    const i=index<0?plan.ranges.length-1:index;
    const range=plan.ranges[i];
    return {index:i,source:Math.min(range.end,range.start+Math.max(0,output-range.offset)),output};
  }
  /* The cut after a scene uses that scene's override when one exists. */
  function cutSetting(settings,id){
    const custom=settings&&settings.cuts&&settings.cuts[id];
    return custom||settings;
  }
  function transitionState(plan,time,settings){
    if(!settings)return {opacity:0,mode:"cut"};
    for(let i=1;i<plan.ranges.length;i++){
      const a=plan.ranges[i-1],b=plan.ranges[i],cut=cutSetting(settings,a.id);
      if(cut.mode==="cut"||cut.mode==="dissolve")continue;
      const half=Math.min(cut.seconds/2,a.duration/3,b.duration/3);
      if(half>0&&Math.abs(time-b.offset)<half)return {opacity:Math.max(0,1-Math.abs(time-b.offset)/half),mode:cut.mode};
    }
    return {opacity:0,mode:"cut"};
  }
  function transitionAt(plan,time,settings){return transitionState(plan,time,settings).opacity;}
  /* Same handle rule as the renderer: footage after the outgoing cut and before the incoming cut. */
  function dissolveHalf(a,b,cut,sourceDuration){
    if(!cut||cut.mode!=="dissolve"||!Number.isFinite(sourceDuration)||sourceDuration<=0)return 0;
    let half=Math.min(cut.seconds/2,a.duration/3,b.duration/3,Math.max(0,sourceDuration-a.end),Math.max(0,b.start));
    half=Math.floor(half*30+1e-9)/30;
    return half>=1/30?half:0;
  }
  /* Second layer to draw over the playing scene during a cross-dissolve.
     Before the cut the incoming scene's pre-roll fades in to 50%; after it
     the outgoing scene's handle fades out from 50%. "arm" asks the caller
     to pre-seek the layer shortly before the blend starts. */
  function dissolveAt(plan,time,settings,sourceDuration,lead=1){
    if(!settings||!Number.isFinite(time))return null;
    for(let i=1;i<plan.ranges.length;i++){
      const a=plan.ranges[i-1],b=plan.ranges[i],half=dissolveHalf(a,b,cutSetting(settings,a.id),sourceDuration);
      if(!half)continue;
      const cut=b.offset,progress=(time-(cut-half))/(2*half);
      if(time>=cut-half-lead&&time<cut-half)return {phase:"arm",opacity:0,source:b.start-half,boundary:i};
      if(time>=cut-half&&time<cut)return {phase:"in",opacity:progress,source:b.start-(cut-time),boundary:i};
      if(time>=cut&&time<cut+half)return {phase:"out",opacity:1-progress,source:a.end+(time-cut),boundary:i};
    }
    return null;
  }
  return Object.freeze({build,position,locate,ordered,transitionAt,transitionState,cutSetting,dissolveHalf,dissolveAt});
})();
