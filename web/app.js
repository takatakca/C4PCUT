"use strict";
const $ = id => document.getElementById(id);
const commands = ["project = import_media()", "metadata = probe_media(project)", "scenes = detect_scenes(project)", "timeline = build_timeline(scenes)", "render(selected_clips)"];
let token, job, clips = [], selected = new Set(), current = -1, busy = false, objectURL, sourceMime="", activeRender=null, studioBrief=null;
let visuals = new Map(), history = [], future = [], edits = {}, cues = [], activeCue = -1;
let musicData=null, sourceBeats=null, musicName="", directorPlan=null;
let audioTracks=[],audioTrackPlayers=new Map();
let videoTracks=[],videoTrackPlayers=new Map();
let account=null, accountRefreshing=false, accountInvalid=false, projectCount=null, usageState=null;
const canFeature=name=>!!account&&!accountInvalid&&PlanUI.feature(account.capabilities,name);
let clipBatch=null, clipCandidates=[], clipDownloads=new Map();
let sequence=null, sequenceFrame=0, sequenceSeek=null, monitorURL=null, monitorPending=false, monitorGeneration=0;
function clearMonitorMusic(){
  monitorGeneration++;
  const audio=$("monitor-audio");audio.pause();audio.removeAttribute("src");audio.load();
  if(monitorURL)URL.revokeObjectURL(monitorURL);monitorURL=null;monitorPending=false;
  $("monitor-mix").textContent="No soundtrack loaded";
}
async function loadMonitorMusic(){
  clearMonitorMusic();
  if(!job||!musicData||!canFeature("music"))return;
  const id=job.id,generation=monitorGeneration;
  $("monitor-mix").textContent="Loading normalized soundtrack…";
  try{
    const response=await fetch("/api/soundtrack/"+id,{cache:"no-store"});
    if(!response.ok)throw new Error("Soundtrack unavailable");
    const blob=await response.blob();
    if(job?.id!==id||generation!==monitorGeneration||!canFeature("music"))return;
    // Normalized stereo 48kHz PCM, at most 600 seconds plus WAV header.
    if(!blob.size||blob.size>116000000)throw new Error("Soundtrack too large");
    monitorURL=URL.createObjectURL(blob);$("monitor-audio").src=monitorURL;
    $("monitor-mix").textContent="Soundtrack ready · source-time alignment";
  }catch(e){if(generation===monitorGeneration)$("monitor-mix").textContent="Soundtrack preview unavailable; export unchanged";}
}
function pauseMonitor(){ $("monitor-audio").pause(); }
function syncMonitor(force=false){
  const video=$("video"), audio=$("monitor-audio"), state=sequence;
  if(!state)return;
  const gain=Number($("source-gain").value);
  if(video.volume!==gain)video.volume=gain;
  if(!state.mix||!canFeature("music")||!monitorURL||video.paused||video.seeking||sequenceSeek!==null||video.readyState<3){pauseMonitor();return;}
  audio.volume=Number($("music-gain").value);audio.muted=video.muted;audio.playbackRate=video.playbackRate;
  if(audio.readyState<1||!Number.isFinite(audio.duration)||video.currentTime>=audio.duration){pauseMonitor();return;}
  if(force||Math.abs(audio.currentTime-video.currentTime)>.15)audio.currentTime=video.currentTime;
  if(audio.paused&&!monitorPending){
    const generation=monitorGeneration;
    monitorPending=true;audio.play().then(()=>{if(generation===monitorGeneration&&(sequence!==state||video.paused||video.seeking||sequenceSeek!==null))audio.pause();}).catch(error=>{if(generation===monitorGeneration&&sequence===state&&error.name!=="AbortError"){state.mix=false;$("monitor-mix").textContent="Music playback unavailable; source audio continues";}}).finally(()=>{if(generation===monitorGeneration)monitorPending=false;});
  }
}
$("monitor-audio").addEventListener("loadedmetadata",()=>{if(sequence)syncMonitor(true);});
$("video").addEventListener("waiting",()=>{pauseMonitor();pauseAudioTrackPlayers();pauseVideoTrackPlayers();});
$("video").addEventListener("ratechange",()=>{syncMonitor(true);if(sequence){syncAudioTrackPlayers(currentSequenceOutput(),true);syncVideoTrackPlayers(currentSequenceOutput(),true);}});
$("video").addEventListener("volumechange",()=>{if(sequence){$("monitor-audio").muted=$("video").muted;syncAudioTrackPlayers(currentSequenceOutput(),true);}});
let sceneOrder=[],titleItems=[],logoURL=null,transitionSettings={mode:"cut",seconds:.5};
function describeTransition(t){return t.mode==="cut"?"hard cut":t.mode==="dissolve"?"cross-dissolve · "+t.seconds+"s":t.mode.replace("_"," ")+" · "+t.seconds+"s";}
function customCuts(){return Object.keys(transitionSettings.cuts||{}).length;}
function hasDissolve(){return transitionSettings.mode==="dissolve"||Object.values(transitionSettings.cuts||{}).some(c=>c.mode==="dissolve");}
/* Fills the cut picker from the current output order; a cut is named by the scene it follows. */
function refreshTransitionCuts(){
  const picker=$("transition-cut"),keep=picker.value,order=typeof selectedOrder==="function"&&clips?selectedOrder():[];
  const all=document.createElement("option");all.value="";all.textContent="All cuts (default)";picker.replaceChildren(all);
  order.slice(0,-1).forEach((id,i)=>{const o=document.createElement("option");o.value=String(id);o.textContent="After scene "+(id+1)+" → scene "+(order[i+1]+1)+((transitionSettings.cuts||{})[id]?" · custom":"");picker.append(o);});
  picker.value=[...picker.options].some(o=>o.value===keep)?keep:"";
  const shown=picker.value===""?transitionSettings:SequencePreview.cutSetting(transitionSettings,picker.value);
  $("transition-mode").value=shown.mode;$("transition-seconds").value=shown.seconds;
  const n=customCuts();
  $("transition-label").textContent=(transitionSettings.mode==="cut"&&!n?"Hard cuts":"Default: "+describeTransition(transitionSettings)+(n?" · "+n+" custom cut"+(n>1?"s":""):""))+" · timing unchanged"+(hasDissolve()?" · dissolve preview is approximate"+(transitionSettings.audio_crossfade?" · audio crossfade on export only":""):"");
  $("transition-audio").checked=!!transitionSettings.audio_crossfade;
}
/* Approximate monitor cross-dissolve: a second, muted copy of the source drawn over the playing scene. */
function updateDissolve(time){
  const el=$("dissolve-overlay"),video=$("video"),state=sequence&&job?SequencePreview.dissolveAt(sequence.plan,time,transitionSettings,job.duration):null;
  if(!state||!video.currentSrc){if(!el.paused)el.pause();el.hidden=true;el.style.opacity="0";return;}
  if(el.dataset.source!==video.currentSrc){el.dataset.source=video.currentSrc;el.src=video.currentSrc;}
  el.style.left=video.offsetLeft+"px";el.style.top=video.offsetTop+"px";el.style.width=video.offsetWidth+"px";el.style.height=video.offsetHeight+"px";
  const drift=Math.abs(el.currentTime-state.source),ready=el.readyState>=2&&!el.seeking;
  if(state.phase==="arm"){if(!el.paused)el.pause();if(drift>.04&&!el.seeking&&el.readyState>=1)el.currentTime=state.source;el.hidden=true;el.style.opacity="0";return;}
  if(drift>.2&&!el.seeking&&el.readyState>=1)el.currentTime=state.source;
  if(el.paused&&ready&&!video.paused)el.play().catch(()=>{});
  const shown=ready&&drift<=.2;
  el.hidden=!shown;el.style.opacity=shown?String(Math.max(0,Math.min(1,state.opacity))):"0";
}
function setTransition(value){transitionSettings=value?JSON.parse(JSON.stringify(value)):{mode:"cut",seconds:.5};refreshTransitionCuts();}
function updateTransition(time){const el=$("transition-overlay"),state=sequence?SequencePreview.transitionState(sequence.plan,time,transitionSettings):{opacity:0,mode:"cut"};el.hidden=state.opacity<=0;el.style.opacity=String(state.opacity);el.style.background=state.mode==="dip_white"?"#fff":"#000";updateDissolve(time);}
$("transition-cut").addEventListener("change",refreshTransitionCuts);
$("apply-transition").addEventListener("click",()=>{if(busy||selected.size<2)return;const mode=$("transition-mode").value,seconds=$("transition-seconds").valueAsNumber,cut=$("transition-cut").value;if(!["cut","dip_black","dip_white","dissolve"].includes(mode)||!Number.isFinite(seconds)||seconds<.2||seconds>2){log("Transition duration must be 0.2–2 seconds",true);return;}remember();const cuts={...(transitionSettings.cuts||{})};let next;if(cut===""){next={mode,seconds};}else{cuts[cut]={mode,seconds};next={mode:transitionSettings.mode,seconds:transitionSettings.seconds};}if(Object.keys(cuts).length)next.cuts=cuts;if(transitionSettings.audio_crossfade)next.audio_crossfade=true;setTransition(next);hideExports();drawTimeline();log(cut===""?"Applied default transition to all cuts without a custom setting":"Applied transition to the cut after scene "+(Number(cut)+1));});
$("clear-cut-transition").addEventListener("click",()=>{if(busy||!customCuts())return;const cut=$("transition-cut").value,cuts={...transitionSettings.cuts};if(cut!==""&&!cuts[cut]){log("This cut already uses the default transition");return;}remember();if(cut==="")for(const k of Object.keys(cuts))delete cuts[k];else delete cuts[cut];const next={mode:transitionSettings.mode,seconds:transitionSettings.seconds};if(Object.keys(cuts).length)next.cuts=cuts;if(transitionSettings.audio_crossfade)next.audio_crossfade=true;setTransition(next);hideExports();drawTimeline();log(cut===""?"All custom cuts reset to the default transition":"Cut after scene "+(Number(cut)+1)+" reset to the default transition");});
$("transition-audio").addEventListener("change",()=>{if(busy){$("transition-audio").checked=!!transitionSettings.audio_crossfade;return;}remember();const next=JSON.parse(JSON.stringify(transitionSettings));if($("transition-audio").checked)next.audio_crossfade=true;else delete next.audio_crossfade;setTransition(next);hideExports();log(next.audio_crossfade?"Audio will crossfade on cross-dissolved cuts in the export":"Audio keeps hard cuts");});
function dropCustomCuts(){if(customCuts()){const next={mode:transitionSettings.mode,seconds:transitionSettings.seconds};if(transitionSettings.audio_crossfade)next.audio_crossfade=true;setTransition(next);}}
function logoSettings(){
  const num=id=>$(id).valueAsNumber;
  return {enabled:!!logoURL&&$("use-logo").checked,position:$("logo-position").value,size:num("logo-size"),opacity:num("logo-opacity")/100,start:num("logo-in"),end:$("logo-out").value===""?null:num("logo-out")};
}
function updateLogo(time=Number($("sequence-position").value)||0){
  const img=$("logo-overlay"),s=logoSettings();
  img.hidden=!s.enabled||time<s.start||(s.end!==null&&time>=s.end);
  img.className=s.position;img.style.maxWidth=s.size+"%";img.style.maxHeight=s.size+"%";img.style.opacity=String(s.opacity);
  if(logoURL){if(img.getAttribute("src")!==logoURL)img.src=logoURL;}else img.removeAttribute("src");
}
async function resetLogo(url=null,settings=null){
  if(logoURL)URL.revokeObjectURL(logoURL);logoURL=null;
  $("use-logo").checked=!!url&&!!settings?.enabled;
  $("logo-position").value=settings?.position||"top_right";$("logo-size").value=settings?.size??20;$("logo-opacity").value=(settings?.opacity??1)*100;
  $("logo-in").value=settings?.start??0;$("logo-out").value=settings?.end??"";
  updateLogo();
  if(url){
    const response=await fetch(url,{cache:"no-store"});
    if(!response.ok)throw new Error("Logo preview unavailable");
    const blob=await response.blob();
    if(blob.size>5*1024*1024||blob.type!=="image/png")throw new Error("Invalid normalized logo");
    logoURL=URL.createObjectURL(blob);updateLogo();
  }
}
$("logo-file").addEventListener("change",()=>{const file=$("logo-file").files[0];if(!file)return;action(async()=>{if(file.size>2*1024*1024)throw new Error("Maximum logo size is 2 MiB");const result=await request("/api/logo/import/"+job.id,file,true);await resetLogo(result.logo_url,{enabled:true,position:$("logo-position").value});hideExports();updateButtons();log("PNG logo imported");});$("logo-file").value="";});
for(const id of ["use-logo","logo-position","logo-size","logo-opacity","logo-in","logo-out"])$(id).addEventListener("change",()=>{updateLogo();hideExports();updateButtons();});
let pipURL=null,pipMeta=null;
function pipSettings(){
  return {enabled:!!pipMeta&&$("use-pip").checked,position:$("pip-position").value,size:$("pip-size").valueAsNumber,start:$("pip-start").valueAsNumber,source_in:$("pip-in").valueAsNumber,length:$("pip-length").valueAsNumber};
}
function updatePip(time=Number($("sequence-position").value)||0){
  const v=$("pip-overlay"),s=pipSettings(),t=time-s.start+s.source_in;
  const visible=!!pipURL&&s.enabled&&Number.isFinite(t)&&time>=s.start&&time<s.start+s.length&&t<pipMeta.duration;
  v.hidden=!visible;v.className=s.position;v.style.maxWidth=s.size+"%";v.style.maxHeight=s.size+"%";
  if(!visible){v.pause();return;}
  if(v.readyState>=1&&Math.abs(v.currentTime-t)>.18)v.currentTime=Math.max(0,t);
  if(sequence&&!$("video").paused&&!$("video").seeking&&sequenceSeek===null){if(v.paused)v.play().catch(()=>{});}else v.pause();
}
async function resetPip(url=null,meta=null,settings=null){
  const v=$("pip-overlay");v.pause();v.removeAttribute("src");v.load();
  if(pipURL)URL.revokeObjectURL(pipURL);pipURL=null;pipMeta=null;
  $("use-pip").checked=!!settings?.enabled&&!!meta;
  $("pip-position").value=settings?.position||"bottom_right";$("pip-size").value=settings?.size??30;
  $("pip-start").value=settings?.start??0;$("pip-in").value=settings?.source_in??0;$("pip-length").value=settings?.length??1;
  $("pip-info").textContent="Silent MP4 · 24 MiB · max 30s · main export only";updatePip();
  if(url&&meta){
    const response=await fetch(url,{cache:"no-store"});if(!response.ok)throw new Error("Secondary video preview unavailable");
    const blob=await response.blob();if(blob.size>24*1024*1024||blob.type!=="video/mp4")throw new Error("Invalid secondary video");
    pipMeta=meta;pipURL=URL.createObjectURL(blob);v.src=pipURL;
    $("pip-info").textContent="Silent secondary video · "+meta.duration.toFixed(2)+"s";updatePip();
  }
}
$("pip-file").addEventListener("change",()=>{const file=$("pip-file").files[0];if(!file)return;action(async()=>{
  if(file.size>24*1024*1024)throw new Error("Maximum secondary video size is 24 MiB");
  const result=await request("/api/pip/import/"+job.id,file,true);
  await resetPip(result.pip_url,result.pip_meta,{enabled:true,length:Math.min(result.pip_meta.duration,job.duration,30)});
  hideExports();updateButtons();log("Secondary video imported");
});$("pip-file").value="";});
for(const id of ["use-pip","pip-position","pip-size","pip-start","pip-in","pip-length"])$(id).addEventListener("change",()=>{hideExports();updatePip();updateButtons();});
$("pip-overlay").addEventListener("loadedmetadata",()=>updatePip());
function updateTitleOverlay(t){const overlay=$("title-overlay");const item=sequence?titleItems.find(x=>x.start<=t&&t<x.end):null;overlay.hidden=!item;overlay.replaceChildren();overlay.className=item?item.position+" "+(item.style||"classic"):"";if(item){const span=document.createElement("span");span.textContent=item.text;overlay.append(span);}}
function drawTitleTrack(){
  const list=$("title-track");list.replaceChildren();
  for(const [index,item] of titleItems.entries()){
    const row=document.createElement("div");row.className="title-item";const label=document.createElement("span");label.textContent=format(item.start)+" – "+format(item.end)+" · "+item.position+" · "+(item.style||"classic")+" · "+item.text;row.append(label);
    const b=document.createElement("button");b.textContent="Remove";b.disabled=busy;b.onclick=()=>{if(busy)return;remember();titleItems.splice(index,1);hideExports();drawTimeline();};row.append(b);list.append(row);
  }
  $("add-title").disabled=busy||!job||!selected.size||titleItems.length>=12;
}
$("add-title").addEventListener("click",()=>{
  if(busy||!job||titleItems.length>=12)return;
  const start=$("title-in").valueAsNumber,end=$("title-out").valueAsNumber,position=$("title-position").value,style=$("title-style").value,text=$("title-text").value.trim().replaceAll("{","｛").replaceAll("}","｝").replaceAll("\\","＼").replaceAll("<","‹").replaceAll(">","›");
  if(!text||text.length>120||!Number.isFinite(start)||!Number.isFinite(end)||start<0||end-start<.1-1e-9||end>sequencePlan().total+1e-9||titleItems.some(t=>start<t.end&&end>t.start)){log("Use non-overlapping title times inside the edited sequence",true);return;}
  remember();titleItems.push({start,end,text,position,style});titleItems.sort((a,b)=>a.start-b.start);$("title-text").value="";hideExports();drawTimeline();
});
function selectedOrder(){return SequencePreview.ordered(clips,selected,sceneOrder);}
function moveScene(from,to){
  const order=selectedOrder(),i=order.indexOf(from),j=order.indexOf(to);
  if(busy||i<0||j<0||i===j)return;
  remember();order.splice(i,1);order.splice(j,0,from);sceneOrder=order;hideExports();showSequencePosition(0,sequencePlan().total);drawTimeline();
  log("Scene "+(from+1)+" moved to position "+(j+1));
}
function drawSceneOrder(){
  const list=$("scene-order"),order=selectedOrder();list.replaceChildren();refreshTransitionCuts();
  if(!order.length){list.textContent="Select scenes to arrange the edited sequence.";return;}
  order.forEach((id,i)=>{
    const card=document.createElement("div");card.className="order-card";card.draggable=!busy;card.dataset.scene=String(id);
    const label=document.createElement("span");label.textContent=(i+1)+". Scene "+(id+1);card.append(label);
    for(const [direction,target] of [["Earlier",order[i-1]],["Later",order[i+1]]]){
      const b=document.createElement("button");b.textContent=direction==="Earlier"?"←":"→";b.setAttribute("aria-label",direction+" scene "+(id+1));b.disabled=busy||target===undefined;b.onclick=()=>moveScene(id,target);card.append(b);
    }
    card.addEventListener("dragstart",e=>{if(busy){e.preventDefault();return;}e.dataTransfer.setData("application/x-c4pcut-scene",String(id));e.dataTransfer.effectAllowed="move";});
    card.addEventListener("dragover",e=>{if(!busy&&e.dataTransfer.types.includes("application/x-c4pcut-scene")){e.preventDefault();e.dataTransfer.dropEffect="move";}});
    card.addEventListener("drop",e=>{e.preventDefault();const raw=e.dataTransfer.getData("application/x-c4pcut-scene");if(/^\d{1,2}$/.test(raw))moveScene(Number(raw),id);});
    list.append(card);
  });
}
$("reset-order").addEventListener("click",()=>{if(busy)return;const order=selectedOrder();if(order.every((id,i)=>i===0||id>order[i-1]))return;remember();sceneOrder=[];hideExports();showSequencePosition(0,sequencePlan().total);drawTimeline();});
function sequencePlan(){return SequencePreview.build(clips,edits,selected,selectedOrder());}
function showSequencePosition(value,total){
  const bar=$("sequence-position");bar.max=String(total);bar.value=String(Math.max(0,Math.min(total,value)));
  $("sequence-clock").textContent=format(value)+" / "+format(total);updateTitleOverlay(value);updateLogo(value);updatePip(value);updateTransition(value);
}
function stopSequence(completed=false){
  pauseAudioTrackPlayers();pauseVideoTrackPlayers();
  const prior=sequence;sequence=null;sequenceSeek=null;
  if(sequenceFrame)cancelAnimationFrame(sequenceFrame);sequenceFrame=0;
  pauseMonitor();$("pip-overlay").pause();
  if(prior){$("video").pause();$("video").volume=prior.previousVolume;if(completed)showSequencePosition(prior.plan.total,prior.plan.total);}
  $("stop-sequence").disabled=true;updateTitleOverlay(0);updateTransition(0);
  $("sequence-note").textContent=completed?"Sequence complete · approximate preview":"Approximate cuts and audio preview";
}
function queueSequenceFrame(){if(sequence&&!sequenceFrame)sequenceFrame=requestAnimationFrame(sequenceTick);}
function seekSequence(time){
  const video=$("video");
  if(Math.abs(video.currentTime-time)<.001&&!video.seeking){sequenceSeek=null;return;}
  pauseMonitor();pauseAudioTrackPlayers();pauseVideoTrackPlayers();$("pip-overlay").pause();sequenceSeek=time;video.currentTime=time;
}
async function playSequenceFrom(time){
  const video=$("video"),plan=sequencePlan();
  if(busy||!job||!plan.total||video.readyState<1)return;
  stopSequence();
  const target=SequencePreview.locate(plan,time>=plan.total?0:time);
  if(!target)return;
  const state={plan,index:target.index,mix:!!(monitorURL&&$("use-music").checked&&canFeature("music")),previousVolume:video.volume};sequence=state;
  $("stop-sequence").disabled=false;
  $("sequence-note").textContent=state.mix?"Playing selected trims · approximate audio mix":"Playing selected trims · source audio";
  video.volume=Number($("source-gain").value);
  showSequencePosition(target.output,plan.total);
  syncAudioTrackPlayers(target.output,true);syncVideoTrackPlayers(target.output,true);
  seekSequence(target.source);
  try{await video.play();if(sequence===state){syncMonitor(true);queueSequenceFrame();}}
  catch(e){if(sequence===state){stopSequence();log("Sequence playback unavailable",true);}}
}
function sequenceTick(){
  sequenceFrame=0;
  const state=sequence,video=$("video");if(!state)return;
  if(video.seeking||sequenceSeek!==null){pauseMonitor();$("pip-overlay").pause();queueSequenceFrame();return;}
  const range=state.plan.ranges[state.index],time=video.currentTime;
  if(time>=range.end||video.ended){
    if(state.index+1>=state.plan.ranges.length){stopSequence(true);return;}
    const next=state.plan.ranges[++state.index];showSequencePosition(next.offset,state.plan.total);
    seekSequence(next.start);
    if(video.paused)video.play().catch(()=>{if(sequence===state)stopSequence();});
  }else if(time<range.start-.05){stopSequence();return;}
  else {const outputTime=SequencePreview.position(range,time);showSequencePosition(outputTime,state.plan.total);syncMonitor();syncAudioTrackPlayers(outputTime);syncVideoTrackPlayers(outputTime);}
  queueSequenceFrame();
}
$("play-sequence").addEventListener("click",()=>playSequenceFrom(Number($("sequence-position").value)));
$("stop-sequence").addEventListener("click",()=>stopSequence());
$("sequence-position").addEventListener("input",()=>{
  const time=Number($("sequence-position").value),plan=sequencePlan(),target=SequencePreview.locate(plan,time);
  if(!target)return;stopSequence();$("video").currentTime=target.source;showSequencePosition(target.output,plan.total);
});
$("video").addEventListener("seeking",()=>{
  if(sequence&&sequenceSeek===null)stopSequence();
});
$("video").addEventListener("seeked",()=>{
  if(sequence&&sequenceSeek!==null){if(Math.abs($("video").currentTime-sequenceSeek)>.15){stopSequence();return;}sequenceSeek=null;syncMonitor(true);const range=sequence.plan.ranges[sequence.index];syncAudioTrackPlayers(SequencePreview.position(range,$("video").currentTime),true);syncVideoTrackPlayers(SequencePreview.position(range,$("video").currentTime),true);queueSequenceFrame();}
});
$("video").addEventListener("pause",()=>{if(sequence&&!$("video").ended&&sequenceSeek===null)stopSequence();});
$("video").addEventListener("ended",()=>{if(sequence)queueSequenceFrame();});
$("video").addEventListener("error",()=>stopSequence());
$("video").addEventListener("emptied",()=>stopSequence());
document.addEventListener("visibilitychange",()=>{if(document.hidden)stopSequence();});
function clearClipper(){clipBatch=null;clipCandidates=[];clipDownloads.clear();$("clipper-results").replaceChildren();$("clipper-status").textContent="No current suggestions";}
function clipperButtons(){
  $("clipper-suggest").disabled=busy||!clips.length||!canFeature("clipper");
  $("clipper-render-all").disabled=busy||!clipBatch||!clipCandidates.length||!canFeature("clipper");
  for(const id of ["clipper-target","clipper-count","clipper-style"])$(id).disabled=busy||!canFeature("clipper");
  $("clipper-results").querySelectorAll("button").forEach(b=>b.disabled=busy||!canFeature("clipper"));
}
function clipperSettings(){return {cues,caption_mode:$("caption-mode").value,preset:$("export-preset").value,framing:$("export-framing").value,quality:$("export-quality").value,use_music:$("use-music").checked,music_gain:Number($("music-gain").value),source_gain:Number($("source-gain").value)};}
function drawClipper(){
  const parent=$("clipper-results");parent.replaceChildren();
  for(const c of clipCandidates){
    const card=document.createElement("div");card.className="clipper-card";
    const title=document.createElement("strong");title.textContent="Clip "+(c.id+1)+" · "+c.duration.toFixed(1)+"s";card.append(title);
    const detail=document.createElement("small");detail.textContent=format(c.start)+" – "+format(c.end)+" · "+c.onsets+" onsets";card.append(detail);
    const row=document.createElement("div");row.className="clipper-actions";
    const preview=document.createElement("button");preview.textContent="Preview source";preview.onclick=()=>{stopSequence();$("video").currentTime=c.start;};row.append(preview);
    const render=document.createElement("button");render.textContent="Render";render.onclick=()=>action(async()=>{await renderClip(c);});row.append(render);
    if(clipDownloads.has(c.id)){const a=document.createElement("a");a.href=clipDownloads.get(c.id);a.textContent="Download MP4";a.download="c4pcut-clip-"+(c.id+1)+".mp4";row.append(a);}
    card.append(row);parent.append(card);
  }
  clipperButtons();
}
async function renderClip(c){
  log("Rendering promotional clip "+(c.id+1)+"…");
  const result=await request("/api/clipper/render",{id:job.id,batch:clipBatch,index:c.id,...clipperSettings()});
  clipDownloads.set(c.id,result.url);drawClipper();log("Promotional clip "+(c.id+1)+" ready");
}
function clearDirector(){directorPlan=null;$("director-result").textContent="No pending plan";}
function beatData(){return $("use-music").checked?musicData:sourceBeats;}
let libraryJob=null,libraryImages=[];
function installLibrary(items){
  libraryImages=items;const list=$("library-images"),prior=list.value;list.replaceChildren(new Option(items.length?"Choose archived image":"No archived images",""));
  for(const item of items)list.add(new Option(item.width+" × "+item.height+" · "+(item.bytes/1048576).toFixed(2)+" MiB · "+item.id.slice(0,8),item.id));
  if(items.some(x=>x.id===prior))list.value=prior;else if(items.length)list.value=items[0].id;
}
$("library-images").addEventListener("change",updateMediaControls);
$("library-refresh").addEventListener("click",()=>action(async()=>{const r=await request("/api/library/images/list",{id:job.id});installLibrary(r.images);log("Loaded "+r.images.length+" archived images");}));
$("library-archive").addEventListener("click",()=>action(async()=>{const r=await request("/api/library/images/archive",{id:job.id});installLibrary(r.images);log("Current logo archived");}));
$("library-activate").addEventListener("click",()=>{
  const image_id=$("library-images").value;if(!image_id||!job||!window.confirm("Use this image as the working logo? The saved logo revision is unchanged until save."))return;
  action(async()=>{const r=await request("/api/library/images/activate",{id:job.id,image_id});await resetLogo(r.logo_url,{enabled:true,position:$("logo-position").value});hideExports();log("Archived image activated");});
});
$("library-delete").addEventListener("click",()=>{
  const image_id=$("library-images").value;if(!image_id||!job||!window.confirm("Permanently delete this archived image? Working and saved logos remain unchanged."))return;
  action(async()=>{const r=await request("/api/library/images/delete",{id:job.id,image_id});installLibrary(r.images);log("Archived image deleted");});
});
let libraryVideos=[];
function installVideos(items){
  libraryVideos=items;const list=$("videos-list"),prior=list.value;list.replaceChildren(new Option(items.length?"Choose archived video":"No archived videos",""));
  for(const item of items)list.add(new Option(item.duration.toFixed(1)+" s · "+(item.bytes/1048576).toFixed(2)+" MiB · "+item.id.slice(0,8),item.id));
  if(items.some(x=>x.id===prior))list.value=prior;else if(items.length)list.value=items[0].id;
}
$("videos-list").addEventListener("change",updateMediaControls);
$("videos-refresh").addEventListener("click",()=>action(async()=>{const r=await request("/api/library/videos/list",{id:job.id});installVideos(r.videos);log("Loaded "+r.videos.length+" archived videos");}));
$("videos-archive").addEventListener("click",()=>action(async()=>{const r=await request("/api/library/videos/archive",{id:job.id});installVideos(r.videos);log("Secondary video archived");}));
$("videos-activate").addEventListener("click",()=>{
  const video_id=$("videos-list").value;if(!video_id||!job||!window.confirm("Replace working secondary video with this archived clip? The last saved revision remains unchanged."))return;
  action(async()=>{const r=await request("/api/library/videos/activate",{id:job.id,video_id});await resetPip(r.pip_url,r.pip_meta,{enabled:true,position:$("pip-position").value,size:30,start:0,source_in:0,length:Math.min(1,r.pip_meta.duration)});hideExports();drawTimeline();log("Archived secondary video activated");});
});
$("videos-delete").addEventListener("click",()=>{
  const video_id=$("videos-list").value;if(!video_id||!job||!window.confirm("Permanently delete this archived video? Working and saved clips remain unchanged."))return;
  action(async()=>{const r=await request("/api/library/videos/delete",{id:job.id,video_id});installVideos(r.videos);log("Archived secondary video deleted");});
});
let libraryAudio=[];
function fillVideoTrackForm(){
  const item=videoTracks.find(x=>x.id===$("video-track-current").value);if(!item)return;
  $("video-track-start").value=item.start;$("video-track-in").value=item.source_in;$("video-track-length").value=item.duration;$("video-track-position").value=item.position;$("video-track-size").value=item.size;$("video-track-hidden").checked=item.hidden;
}
function installVideoTracks(items){
  videoTracks=items;const select=$("video-track-current"),prior=select.value;select.replaceChildren(new Option(items.length?"Choose timeline overlay":"No timeline overlays",""));
  for(const item of items)select.add(new Option(item.id.slice(0,8)+" · "+format(item.start)+" · "+item.duration.toFixed(1)+"s",item.id));
  if(items.some(x=>x.id===prior))select.value=prior;else if(items.length)select.value=items[0].id;
  fillVideoTrackForm();refreshVideoTrackPlayers();
}
async function saveVideoTracks(next){
  const result=await request("/api/video/tracks/update",{id:job.id,tracks:next,selected:[...selected],order:selectedOrder(),edits});
  installVideoTracks(result.tracks);hideExports();drawTimeline();
}
$("video-track-current").addEventListener("change",()=>{fillVideoTrackForm();updateButtons();});
$("video-track-add").addEventListener("click",()=>action(async()=>{
  const item=libraryVideos.find(x=>x.id===$("videos-list").value),total=sequencePlan().total;
  if(!item||videoTracks.length>=4||!total)throw new Error("Select an archived video and at least one output scene");
  await saveVideoTracks([...videoTracks,{id:item.id,start:0,source_in:0,duration:Math.min(item.duration,total),position:"bottom_right",size:30,hidden:false}]);log("Video overlay added to output timeline");
}));
$("video-track-apply").addEventListener("click",()=>action(async()=>{
  const id=$("video-track-current").value;
  const next=videoTracks.map(x=>x.id===id?{...x,start:$("video-track-start").valueAsNumber,source_in:$("video-track-in").valueAsNumber,duration:$("video-track-length").valueAsNumber,position:$("video-track-position").value,size:$("video-track-size").valueAsNumber,hidden:$("video-track-hidden").checked}:x);
  await saveVideoTracks(next);log("Video overlay settings updated");
}));
$("video-track-remove").addEventListener("click",()=>action(async()=>{
  const id=$("video-track-current").value;await saveVideoTracks(videoTracks.filter(x=>x.id!==id));log("Video overlay removed from timeline");
}));
function refreshVideoTrackPlayers(){
  const wanted=new Set(videoTracks.map(x=>job?.id+":"+x.id));
  for(const [key,player] of videoTrackPlayers){if(!wanted.has(key)){player.pause();player.removeAttribute("src");player.load();player.remove();videoTrackPlayers.delete(key);}}
  if(!job)return;
  for(const item of videoTracks){const key=job.id+":"+item.id;let player=videoTrackPlayers.get(key);
    if(!player){player=document.createElement("video");player.muted=true;player.playsInline=true;player.preload="auto";player.hidden=true;player.src="/api/video-track/"+job.id+"/"+item.id+".mp4";player.addEventListener("loadedmetadata",()=>{if(sequence)syncVideoTrackPlayers(currentSequenceOutput(),true);});$("video-track-overlays").append(player);videoTrackPlayers.set(key,player);}
    player.className="video-track-preview "+item.position;player.style.width=item.size+"%";
  }
}
function pauseVideoTrackPlayers(){for(const player of videoTrackPlayers.values()){player.pause();player.hidden=true;}}
function syncVideoTrackPlayers(outputTime,force=false){
  if(!sequence||$("video").paused||$("video").seeking||sequenceSeek!==null){pauseVideoTrackPlayers();return;}
  for(const item of videoTracks){const player=videoTrackPlayers.get(job.id+":"+item.id);if(!player)continue;
    const offset=outputTime-item.start;const visible=!item.hidden&&offset>=0&&offset<item.duration&&player.readyState>=1;
    player.hidden=!visible;if(!visible){player.pause();continue;}
    const target=item.source_in+offset;if(force||Math.abs(player.currentTime-target)>.18)player.currentTime=target;
    player.playbackRate=$("video").playbackRate;if(player.paused)player.play().catch(()=>{});
  }
}
function installAudio(items){
  libraryAudio=items;const list=$("audio-list"),prior=list.value;list.replaceChildren(new Option(items.length?"Choose archived soundtrack":"No archived soundtracks",""));
  for(const item of items)list.add(new Option(item.duration.toFixed(1)+" s · "+(item.bytes/1048576).toFixed(2)+" MiB · "+item.id.slice(0,8),item.id));
  if(items.some(x=>x.id===prior))list.value=prior;else if(items.length)list.value=items[0].id;
}
$("audio-list").addEventListener("change",updateMediaControls);
$("audio-refresh").addEventListener("click",()=>action(async()=>{const r=await request("/api/library/audio/list",{id:job.id});installAudio(r.tracks);log("Loaded "+r.tracks.length+" archived soundtracks");}));
$("audio-archive").addEventListener("click",()=>action(async()=>{const r=await request("/api/library/audio/archive",{id:job.id});installAudio(r.tracks);log("Current soundtrack archived");}));
$("audio-activate").addEventListener("click",()=>{
  const audio_id=$("audio-list").value;if(!audio_id||!job||!canFeature("music")||!window.confirm("Replace working music with this archived soundtrack? The saved revision remains unchanged."))return;
  action(async()=>{const r=await request("/api/library/audio/activate",{id:job.id,audio_id});musicData=r;musicName="Archived "+audio_id.slice(0,8);$("use-music").checked=true;clearDirector();clearClipper();await loadMonitorMusic();hideExports();drawTimeline();log("Archived soundtrack activated");});
});
$("audio-delete").addEventListener("click",()=>{
  const audio_id=$("audio-list").value;if(!audio_id||!job||!window.confirm("Permanently delete this archived soundtrack? Working and saved music remain unchanged."))return;
  action(async()=>{const r=await request("/api/library/audio/delete",{id:job.id,audio_id});installAudio(r.tracks);log("Archived soundtrack deleted");});
});
function fillAudioTrackForm(){
  const item=audioTracks.find(x=>x.id===$("audio-track-current").value);if(!item)return;
  $("audio-track-start").value=item.start;$("audio-track-in").value=item.source_in;$("audio-track-length").value=item.duration;$("audio-track-gain").value=item.gain;$("audio-track-muted").checked=item.muted;
}
function installAudioTracks(items){
  audioTracks=items;const select=$("audio-track-current"),prior=select.value;select.replaceChildren(new Option(items.length?"Choose timeline track":"No timeline tracks",""));
  for(const item of items)select.add(new Option(item.id.slice(0,8)+" · "+format(item.start)+" · "+item.duration.toFixed(1)+"s",item.id));
  if(items.some(x=>x.id===prior))select.value=prior;else if(items.length)select.value=items[0].id;
  fillAudioTrackForm();refreshAudioTrackPlayers();
}
async function saveAudioTracks(next){
  const result=await request("/api/audio/tracks/update",{id:job.id,tracks:next,selected:[...selected],order:selectedOrder(),edits});
  installAudioTracks(result.tracks);hideExports();drawTimeline();
}
$("audio-track-current").addEventListener("change",()=>{fillAudioTrackForm();updateButtons();});
$("audio-track-add").addEventListener("click",()=>action(async()=>{
  const item=libraryAudio.find(x=>x.id===$("audio-list").value),total=sequencePlan().total;
  if(!item||audioTracks.length>=4||!total)throw new Error("Select an archived soundtrack and at least one output scene");
  await saveAudioTracks([...audioTracks,{id:item.id,start:0,source_in:0,duration:Math.min(item.duration,total),gain:.7,muted:false}]);log("Audio track added to output timeline");
}));
$("audio-track-apply").addEventListener("click",()=>action(async()=>{
  const id=$("audio-track-current").value;
  const next=audioTracks.map(x=>x.id===id?{...x,start:$("audio-track-start").valueAsNumber,source_in:$("audio-track-in").valueAsNumber,duration:$("audio-track-length").valueAsNumber,gain:$("audio-track-gain").valueAsNumber,muted:$("audio-track-muted").checked}:x);
  await saveAudioTracks(next);log("Audio track settings updated");
}));
$("audio-track-remove").addEventListener("click",()=>action(async()=>{
  const id=$("audio-track-current").value;await saveAudioTracks(audioTracks.filter(x=>x.id!==id));log("Audio track removed from timeline");
}));
function refreshAudioTrackPlayers(){
  const wanted=new Set(audioTracks.map(x=>job?.id+":"+x.id));
  for(const [key,player] of audioTrackPlayers){if(!wanted.has(key)){player.pause();player.removeAttribute("src");player.load();audioTrackPlayers.delete(key);}}
  if(!job)return;
  for(const item of audioTracks){const key=job.id+":"+item.id;if(!audioTrackPlayers.has(key)){
    const player=new Audio("/api/audio-track/"+job.id+"/"+item.id+".wav");player.preload="auto";player.addEventListener("loadedmetadata",()=>{if(sequence)syncAudioTrackPlayers(currentSequenceOutput(),true);});audioTrackPlayers.set(key,player);
  }}
}
function currentSequenceOutput(){if(!sequence)return 0;const range=sequence.plan.ranges[sequence.index];return SequencePreview.position(range,$("video").currentTime);}
function pauseAudioTrackPlayers(){for(const player of audioTrackPlayers.values())player.pause();}
function syncAudioTrackPlayers(outputTime,force=false){
  if(!sequence||!canFeature("music")||$("video").paused||$("video").seeking||sequenceSeek!==null){pauseAudioTrackPlayers();return;}
  for(const item of audioTracks){const player=audioTrackPlayers.get(job.id+":"+item.id);if(!player)continue;const offset=outputTime-item.start;
    if(item.muted||offset<0||offset>=item.duration||player.readyState<1){player.pause();continue;}
    const target=item.source_in+offset;player.volume=item.gain;player.muted=$("video").muted;player.playbackRate=$("video").playbackRate;
    if(force||Math.abs(player.currentTime-target)>.18)player.currentTime=target;
    if(player.paused)player.play().catch(()=>{if(sequence)log("An additional audio track could not be previewed",true);});
  }
}
function updateMediaControls(){
  if(libraryJob!==(job?.id||null)){libraryJob=job?.id||null;installLibrary([]);installVideos([]);installAudio([]);}
  const allowed=!!job&&!busy&&!accountRefreshing&&!accountInvalid&&!!token;
  $("audio-refresh").disabled=!allowed;
  $("audio-archive").disabled=!allowed||!musicData||!canFeature("music");
  $("audio-list").disabled=!allowed||!libraryAudio.length;
  $("audio-activate").disabled=!allowed||!$("audio-list").value||!canFeature("music");
  $("audio-delete").disabled=!allowed||!$("audio-list").value||audioTracks.some(x=>x.id===$("audio-list").value);
  $("audio-track-current").disabled=!allowed||!audioTracks.length;
  const hasCurrent=audioTracks.some(x=>x.id===$("audio-track-current").value);
  for(const id of ["audio-track-start","audio-track-in","audio-track-length","audio-track-gain","audio-track-muted"])$(id).disabled=!allowed||!hasCurrent||!canFeature("music");
  $("audio-track-add").disabled=!allowed||!$("audio-list").value||audioTracks.length>=4||audioTracks.some(x=>x.id===$("audio-list").value)||!canFeature("music");
  $("audio-track-apply").disabled=!allowed||!hasCurrent||!canFeature("music");
  $("audio-track-remove").disabled=!allowed||!hasCurrent;
  $("videos-refresh").disabled=!allowed;
  $("videos-archive").disabled=!allowed||!pipMeta;
  $("videos-list").disabled=!allowed||!libraryVideos.length;
  for(const id of ["videos-activate","videos-delete"])$(id).disabled=!allowed||!$("videos-list").value||(id==="videos-delete"&&videoTracks.some(x=>x.id===$("videos-list").value));
  $("video-track-current").disabled=!allowed||!videoTracks.length;
  const hasVideoTrack=videoTracks.some(x=>x.id===$("video-track-current").value);
  for(const id of ["video-track-start","video-track-in","video-track-length","video-track-position","video-track-size","video-track-hidden"])$(id).disabled=!allowed||!hasVideoTrack;
  $("video-track-add").disabled=!allowed||!$("videos-list").value||videoTracks.length>=4||videoTracks.some(x=>x.id===$("videos-list").value);
  $("video-track-apply").disabled=!allowed||!hasVideoTrack;
  $("video-track-remove").disabled=!allowed||!hasVideoTrack;
  $("library-refresh").disabled=!allowed;
  $("library-archive").disabled=!allowed||!logoURL;
  $("library-images").disabled=!allowed||!libraryImages.length;
  for(const id of ["library-activate","library-delete"])$(id).disabled=!allowed||!$("library-images").value;
  $("media-refresh").disabled=!allowed;
  $("remove-music").disabled=!allowed||!musicData;
  $("remove-logo").disabled=!allowed||!logoURL;
  $("remove-pip").disabled=!allowed||!pipMeta;
  $("media-inventory").textContent=job?["Primary video",musicData?"music":null,logoURL?"logo":null,pipMeta?"secondary video":null].filter(Boolean).join(" · "):"No project loaded";
}
$("media-refresh").addEventListener("click",()=>action(async()=>{const result=await request("/api/media/list",{id:job.id});log("Project media: "+result.media.map(x=>x.kind+" "+x.bytes+" bytes").join(", "));}));
for(const kind of ["music","logo","pip"]){$("remove-"+kind).addEventListener("click",()=>{
  if(!job||busy||!window.confirm("Remove this working media? The last saved project retains its copy until you save again."))return;
  action(async()=>{
    const result=await request("/api/media/remove",{id:job.id,kind});
    if(kind==="music"){clearMonitorMusic();musicData=null;musicName="";$("use-music").checked=false;musicStatus();clearDirector();clearClipper();}
    if(kind==="logo")await resetLogo();
    if(kind==="pip")await resetPip();
    hideExports();drawTimeline();log("Removed working "+kind+"; save to persist removal · "+result.media.length+" optional media remaining");
  });
});}
function resetMusic(){clearMonitorMusic();musicData=null;sourceBeats=null;musicName="";$("use-music").checked=false;$("music-gain").value=.35;$("source-gain").value=1;}
function musicStatus(){const data=beatData();$("beat-info").textContent=data?data.beats.length+" detected onsets"+(data.estimated_bpm?" · ~"+data.estimated_bpm+" BPM estimate":""):"No beat analysis";}
function snapshot(){return {clips:clips.map(c=>({...c})),current,selected:[...selected],order:selectedOrder(),edits:JSON.parse(JSON.stringify(edits)),cues:JSON.parse(JSON.stringify(cues)),titles:JSON.parse(JSON.stringify(titleItems)),transition:JSON.parse(JSON.stringify(transitionSettings))};}
function clearExportLinks() {
  $("download").hidden = true;
  $("download-srt").hidden = true;
  $("preview-export").hidden = true;
  if ($("export-dialog").open) $("export-dialog").close();
}
function hideExports(){stopSequence();clearExportLinks();}

$("preview-export").addEventListener("click", () => {
  if ($("download").hidden) return;
  stopSequence();
  $("video").pause();
  $("export-video").src = $("download").href;
  $("export-dialog").showModal();
});
$("export-dialog").addEventListener("close", () => {
  const player = $("export-video");
  player.pause();
  player.removeAttribute("src");
  player.load();
});
function edited(c){return edits[c.id]||c;}
function remember(){history.push(snapshot());if(history.length>100)history.shift();future=[];}
function installHistoryState(state,stack,other,previous){
  stack.pop();other.push(previous);if(other.length>100)other.shift();
  clips=state.clips;selected=new Set(state.selected);sceneOrder=state.order||[];titleItems=state.titles||[];setTransition(state.transition);
  edits=state.edits;cues=state.cues;current=clips.some(c=>c.id===state.current)?state.current:-1;activeCue=-1;
  refreshCaption();refreshInspector();hideExports();drawTimeline();log("Selection history restored");
}
function restore(stack,other){
  if(busy||accountRefreshing||accountInvalid||!stack.length)return;
  const state=stack[stack.length-1],previous=snapshot();
  const changed=JSON.stringify(state.clips)!==JSON.stringify(previous.clips);
  if(!changed){installHistoryState(state,stack,other,previous);return;}
  if(!job)return;
  action(async()=>{
    const result=await request("/api/scenes/restore",{id:job.id,expected:previous.clips,clips:state.clips});
    state.clips=result.clips;
    visuals.clear();clearDirector();clearClipper();installHistoryState(state,stack,other,previous);
    try{const v=await request("/api/visuals",{id:job.id});visuals=new Map(v.visuals.map(x=>[x.id,x]));}
    catch(e){log("History restored; visual extraction failed: "+e.message,true);}
    drawTimeline();
  });
}
function updateEffectPreview(){
  const video=$("video"), enabled=!!job&&$("preview-effects").checked;
  const state=EffectPreview.at(clips,edits,selected,video.currentTime,enabled);
  video.style.filter=state.filter;
  video.style.transform=state.scale===1?"none":"scale("+state.scale.toFixed(4)+")";
  video.dataset.previewEffect=state.effect;
  $("preview-effect-label").textContent=!enabled?"Source footage · no export preview":state.effect==="none"?"Approximate effects · source time":"Approximate "+state.effect+" preview · source time";
}
function updatePlayhead(){
  const lane=$("tracks").querySelector(".lane");
  if(!lane||!job){$("playhead").hidden=true;return;}
  const parent=$("tracks").getBoundingClientRect(), bounds=lane.getBoundingClientRect();
  $("playhead").hidden=false;
  $("playhead").style.left=(bounds.left-parent.left+$("tracks").scrollLeft+Math.min(1,$("video").currentTime/job.duration)*bounds.width)+"px";
}
function waveform(peaks){
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("viewBox","0 0 "+Math.max(1,peaks.length*3)+" 40");
  svg.setAttribute("preserveAspectRatio","none");svg.classList.add("waveform");svg.setAttribute("aria-hidden","true");
  peaks.forEach((peak,i)=>{const bar=document.createElementNS(svg.namespaceURI,"line");const h=Math.max(.4,peak*18);bar.setAttribute("x1",i*3+1);bar.setAttribute("x2",i*3+1);bar.setAttribute("y1",20-h);bar.setAttribute("y2",20+h);svg.append(bar);});
  return svg;
}
const code = $("code");
commands.forEach(cmd => { const li = document.createElement("li"); li.textContent = cmd; code.append(li); });
const tracks = [["V3  EFFECTS","effect"],["V2  CAPTIONS","caption"],["V1  VIDEO","video"],["A1  SOURCE AUDIO","audio"],["A2  MUSIC","music"]];
function log(message, error=false) {
  const div = document.createElement("div");
  div.textContent = "[" + new Date().toLocaleTimeString() + "] " + message;
  if(error) div.className = "error";
  $("log").append(div); $("log").scrollTop = $("log").scrollHeight;
}
function step(index, done=false) {
  [...code.children].forEach((li,i) => li.className = i < index || (i===index && done) ? "done" : i===index ? "active" : "");
  $("progress").value = index + Number(done);
}
function updateButtons() {
  updateMediaControls();
  $("file").disabled = busy;
  $("preview-effects").disabled=!job||!clips.length;
  const plan=sequencePlan();
  $("play-sequence").disabled=busy||!job||!plan.total||$("video").readyState<1;
  $("sequence-position").disabled=busy||!job||!plan.total||$("video").readyState<1;
  if(!sequence)showSequencePosition(Math.min(Number($("sequence-position").value)||0,plan.total),plan.total);
  $("analyze").disabled = busy || !job;
  $("split-scene").disabled=busy||!job||!selected.has(current)||clips.length>=60;
  $("join-scenes").disabled=busy||!job||!canJoinScenes();
  $("render").disabled = busy || !selected.size;
  for(const id of ["transition-cut","transition-mode","transition-seconds","apply-transition"])$(id).disabled=busy||selected.size<2;$("clear-cut-transition").disabled=busy||!customCuts();$("transition-audio").disabled=busy||selected.size<2||!hasDissolve();
  $("add-title").disabled=busy||!job||!selected.size||titleItems.length>=12;
  $("pip-file").disabled=busy||!job;for(const id of ["use-pip","pip-position","pip-size","pip-start","pip-in","pip-length"])$(id).disabled=busy||!pipMeta;
  $("logo-file").disabled=busy||!job;$("use-logo").disabled=busy||!logoURL;$("logo-position").disabled=busy||!logoURL;for(const id of ["logo-size","logo-opacity","logo-in","logo-out"])$(id).disabled=busy||!logoURL;
  for(const id of ["title-text","title-in","title-out","title-position","title-style"])$(id).disabled=busy||!job||!selected.size;
  $("studio-pack").disabled=busy||!job;
  $("clear-studio-brief").disabled=busy||!studioBrief;
  const projectOption = $("saved-projects").selectedOptions[0];
  const lastExport = $("last-export");
  lastExport.hidden = accountInvalid || projectOption?.dataset.export !== "true";
  if (lastExport.hidden) lastExport.removeAttribute("href");
  else lastExport.href = "/api/export/" + projectOption.value;
  $("export-quality").disabled=busy;$("cancel-render").disabled=!activeRender;
  $("save-project").disabled=busy||!job;
  $("open-project").disabled=busy||!$("saved-projects").value||$("saved-projects").selectedOptions[0]?.dataset.saved!=="true";
  $("delete-project").disabled=busy||(!job&&!$("saved-projects").value);
  $("project-name").disabled=busy;$("saved-projects").disabled=busy;
  $("export-preset").disabled=busy;$("export-framing").disabled=busy||$("export-preset").value==="original";
  clipperButtons();
  $("director-plan").disabled=busy||!clips.length;
  $("director-apply").disabled=busy||!directorPlan;
  $("cinematic").disabled=busy||!selected.size;
  $("undo").disabled=busy||!history.length;$("redo").disabled=busy||!future.length;
  for(const id of ["trim-in","trim-out","effect","apply-edit","reset-edit"])$(id).disabled=busy||current<0;
  $("srt-file").disabled=busy||!job;$("transcribe").disabled=busy||!job?.audio;$("clear-captions").disabled=busy||!cues.length;$("caption-mode").disabled=busy||!cues.length;$("caption-text").disabled=busy||activeCue<0;$("apply-caption").disabled=busy||activeCue<0;
  $("music-file").disabled=busy||!job;$("use-music").disabled=busy||!musicData;$("music-gain").disabled=busy||!$("use-music").checked;$("source-gain").disabled=busy||!job?.audio;
  $("detect-beats").disabled=busy||!job||(!job.audio&&!$("use-music").checked);$("beat-interval").disabled=busy||!beatData()?.beats.length;$("beat-cut").disabled=busy||!beatData()?.beats.length;musicStatus();
  applyAccountControls();
  $("status").textContent = accountInvalid?"● RECONNECT":busy ? "● PROCESSING" : "● READY";
}
async function request(path, body, raw=false) {
  if(!token||accountInvalid)throw new Error("Reconnect before editing");
  const response = await fetch(path,{method:"POST",headers:{"X-C4PCUT-Token":token,"Content-Type":raw?"application/octet-stream":"application/json"},body:raw?body:JSON.stringify(body)});
  const result = await response.json(); if(!response.ok) throw new Error(result.error); return result;
}
function format(t) { const m = Math.floor(t/60); return String(m).padStart(2,"0")+":"+String((t%60).toFixed(3)).padStart(6,"0"); }
function summary() {
  const seconds = clips.filter(c=>selected.has(c.id)).reduce((a,c)=>a+edited(c).end-edited(c).start,0);
  $("summary").textContent = selected.size+" / "+clips.length+" scenes selected · "+seconds.toFixed(2)+" s";
  updateButtons();
}
function drawTimeline() {
  const parent = $("tracks"); parent.querySelectorAll(".track").forEach(x=>x.remove());
  $("ticks").replaceChildren();
  for(let i=0;i<=5;i++){const s=document.createElement("span");s.textContent=format((job?.duration||0)*i/5);$("ticks").append(s);}
  const rows=[...tracks,...videoTracks.map((item,i)=>["V"+(i+2)+"  OVERLAY "+item.id.slice(0,6),"video-multitrack",item]),...audioTracks.map((item,i)=>["A"+(i+3)+"  MIX "+item.id.slice(0,6),"audio-multitrack",item])];
  for(const [label,kind,trackItem] of rows){
    const row=document.createElement("div");row.className="track";
    const title=document.createElement("span");title.textContent=label;row.append(title);
    const lane=document.createElement("div");lane.className="lane";row.append(lane);
    if(kind==="music"){
      lane.classList.add("music-lane");
      const data=beatData();
      if(data){
        if($("use-music").checked&&data.peaks.length)lane.append(waveform(data.peaks));
        data.beats.forEach(t=>{const marker=document.createElement("span");marker.className="beat-marker";marker.style.left=(t/job.duration*100)+"%";marker.title=format(t);lane.append(marker);});
      }
      const label=document.createElement("span");label.className="music-label";label.textContent=$("use-music").checked?musicName:data?"Source audio onset guide":"Import music or analyze source audio";lane.append(label);
    }else if(kind==="video-multitrack"){
      lane.classList.add("video-track-lane");const total=sequencePlan().total||job.duration||1;
      const block=document.createElement("button");block.type="button";block.className="video-track-block"+(trackItem.hidden?" hidden-track":"");
      block.style.left=(trackItem.start/total*100)+"%";block.style.width=(trackItem.duration/total*100)+"%";
      block.textContent=trackItem.size+"% · "+format(trackItem.start)+"–"+format(trackItem.start+trackItem.duration);
      block.title=trackItem.position+" · source "+format(trackItem.source_in)+(trackItem.hidden?" · Hidden":"");
      block.addEventListener("click",()=>{$("video-track-current").value=trackItem.id;fillVideoTrackForm();updateButtons();});lane.append(block);
    }else if(kind==="audio-multitrack"){
      lane.classList.add("audio-multitrack-lane");
      const total=sequencePlan().total||job.duration||1;
      const block=document.createElement("button");block.type="button";block.className="audio-track-block"+(trackItem.muted?" muted":"");
      block.style.left=(trackItem.start/total*100)+"%";block.style.width=(trackItem.duration/total*100)+"%";
      block.textContent=(trackItem.gain*100).toFixed(0)+"% · "+format(trackItem.start)+"–"+format(trackItem.start+trackItem.duration);
      block.title="Source "+format(trackItem.source_in)+" · "+(trackItem.muted?"Muted":"Active");
      block.addEventListener("click",()=>{$("audio-track-current").value=trackItem.id;fillAudioTrackForm();updateButtons();});lane.append(block);
    }else if(kind==="caption"){
      lane.classList.add("caption-lane");
      if(!cues.length){const msg=document.createElement("span");msg.className="empty";msg.textContent="Import SRT or generate local AI captions";lane.append(msg);}
      cues.forEach((cue,i)=>{const item=document.createElement("button");item.className="caption-block"+(i===activeCue?" selected":"");item.style.left=(cue.start/job.duration*100)+"%";item.style.width=((cue.end-cue.start)/job.duration*100)+"%";item.textContent=cue.text;item.title=cue.text;item.disabled=busy;item.addEventListener("click",()=>{activeCue=i;stopSequence();$("video").currentTime=cue.start;refreshCaption();drawTimeline();connect(3,item);});lane.append(item);});
    }else if(kind==="reserved" || !clips.length || (kind==="audio"&&!job.audio)){
      const empty=document.createElement("span");empty.className="empty";empty.textContent=kind==="reserved"?"Reserved for next milestone":kind==="audio"?"No source audio":"Analyze footage to populate";lane.append(empty);
    }else for(const clip of clips){
      const cell=document.createElement("div");cell.className="clip "+kind+(selected.has(clip.id)?"":" excluded")+(current===clip.id?" selected":"");
      cell.style.flex=(clip.end-clip.start)+" 1 0";const edit=edited(clip);cell.title=format(edit.start)+" – "+format(edit.end);
      if(kind==="effect"){cell.classList.add(edit.effect&&edit.effect!=="none"?"effect-on":"effect-off");}
      if(kind==="video"&&(edit.start!==clip.start||edit.end!==clip.end)){
        const shade=document.createElement("div");shade.className="trim-overlay";shade.style.setProperty("--in",((edit.start-clip.start)/(clip.end-clip.start)*100)+"%");shade.style.setProperty("--out",((clip.end-edit.end)/(clip.end-clip.start)*100)+"%");cell.append(shade);
      }
      if(kind==="video"){
        cell.id="clip-"+clip.id;const check=document.createElement("input");check.type="checkbox";check.checked=selected.has(clip.id);check.setAttribute("aria-label","Keep scene "+(clip.id+1));check.disabled=busy;
        check.addEventListener("click",e=>e.stopPropagation());check.addEventListener("change",()=>{remember();check.checked?selected.add(clip.id):selected.delete(clip.id);hideExports();drawTimeline();});cell.append(check);
      }
      const visual=visuals.get(clip.id);
      if(kind==="video"&&visual?.thumbnail){const img=document.createElement("img");img.src=visual.thumbnail;img.alt="";img.className="thumbnail";cell.prepend(img);}
      if(kind==="audio"&&visual?.peaks?.length)cell.prepend(waveform(visual.peaks));
      const name=document.createElement("span");name.textContent=kind==="effect"?(edit.effect&&edit.effect!=="none"?edit.effect:"—"):kind==="audio"?"Audio "+(clip.id+1):"Scene "+(clip.id+1);cell.append(name);
      cell.tabIndex=0;cell.addEventListener("click",()=>preview(clip));cell.addEventListener("keydown",e=>{if(e.target===cell&&(e.key==="Enter"||e.key===" ")){e.preventDefault();preview(clip);}});lane.append(cell);
    }
    parent.append(row);
  }
  drawSceneOrder();drawTitleTrack();$("reset-order").disabled=busy||selected.size<2;
  summary();updatePlayhead();updateCaptionOverlay();updateEffectPreview();
}
function refreshInspector(){
  const base=clips.find(c=>c.id===current);if(!base)return;
  const c=edited(base);$("trim-in").min=base.start;$("trim-in").max=base.end;$("trim-out").min=base.start;$("trim-out").max=base.end;
  $("trim-in").value=c.start;$("trim-out").value=c.end;$("effect").value=c.effect||"none";
  $("selection").textContent="Scene "+(base.id+1)+" · source preview";
}
function preview(clip){if(busy||accountRefreshing||accountInvalid)return;stopSequence();current=clip.id;$("video").currentTime=edited(clip).start;refreshInspector();drawTimeline();connect(3,$("clip-"+clip.id));}
$("apply-edit").addEventListener("click",()=>{
  const base=clips.find(c=>c.id===current);if(!base||busy)return;
  const start=$("trim-in").valueAsNumber,end=$("trim-out").valueAsNumber,effect=$("effect").value;
  if(!Number.isFinite(start)||!Number.isFinite(end)||start<base.start||end>base.end||end<=start||end-start<Math.min(.1,base.end-base.start)-1e-9){log("Trim must stay within scene boundaries",true);return;}
  remember();edits[base.id]={start,end,effect};hideExports();drawTimeline();log("Applied scene "+(base.id+1)+" trim / "+effect);connect(3,$("clip-"+base.id));
});
function canJoinScenes(){
  const order=selectedOrder(),i=order.indexOf(current),a=clips.find(c=>c.id===current),b=clips.find(c=>c.id===current+1);
  return !!(a&&b&&i>=0&&order[i+1]===b.id&&edited(a).end===edited(b).start&&(edited(a).effect||"none")===(edited(b).effect||"none"));
}
$("join-scenes").addEventListener("click",()=>{
  if(busy||!job||!canJoinScenes())return;
  if(!window.confirm("Join these adjacent scenes? Their retained duration is unchanged, but the internal transition is removed and scene effects may restart. Undo is available."))return;
  action(async()=>{
    const previous=snapshot();
    const result=await request("/api/scenes/join",{id:job.id,selected:[...selected],order:selectedOrder(),edits,scene:current});
    history.push(previous);if(history.length>100)history.shift();future=[];
    clips=result.clips;selected=new Set(result.selected);sceneOrder=result.order;edits=result.edits;current=result.current;dropCustomCuts();
    visuals.clear();clearDirector();clearClipper();hideExports();refreshInspector();drawTimeline();
    try{const v=await request("/api/visuals",{id:job.id});visuals=new Map(v.visuals.map(x=>[x.id,x]));}catch(e){log("Join succeeded; visual extraction failed: "+e.message,true);}
    drawTimeline();log("Scenes joined · "+clips.length+" source scenes · save project to retain changes");
  });
});
$("split-scene").addEventListener("click",()=>{
  if(busy||!job||!selected.has(current))return;
  const scene=current,base=clips.find(c=>c.id===scene),video=$("video"),at=video.currentTime;
  if(!base||!Number.isFinite(at)||at-edited(base).start<.1-1e-9||edited(base).end-at<.1-1e-9){log("Move the source playhead inside the selected trim, leaving at least 0.1s on each side",true);return;}
  if(!window.confirm("Split this scene at the source playhead? Both parts retain their trim and effect. Undo is available."))return;
  video.pause();
  action(async()=>{
    const previous=snapshot();
    const result=await request("/api/scenes/split",{id:job.id,selected:[...selected],order:selectedOrder(),edits,scene,at});
    history.push(previous);if(history.length>100)history.shift();future=[];
    clips=result.clips;selected=new Set(result.selected);sceneOrder=result.order;edits=result.edits;current=result.current;dropCustomCuts();
    visuals.clear();clearDirector();clearClipper();hideExports();refreshInspector();drawTimeline();
    try{const v=await request("/api/visuals",{id:job.id});visuals=new Map(v.visuals.map(x=>[x.id,x]));}
    catch(e){log("Split saved in editor; visual extraction failed: "+e.message,true);}
    drawTimeline();log("Scene split · "+clips.length+" source scenes · save project to retain changes");
  });
});
$("reset-edit").addEventListener("click",()=>{if(busy||current<0||!edits[current])return;remember();delete edits[current];hideExports();refreshInspector();drawTimeline();log("Scene edit reset");});
let connectionTimer;
function connect(line,target){
  if(!target)return; const svg=$("connections"), base=$("studio").getBoundingClientRect(), a=code.children[line].getBoundingClientRect(), b=target.getBoundingClientRect();
  const x=a.right-base.left-15,y=a.top-base.top+a.height/2,tx=b.left-base.left+b.width/2,ty=b.top-base.top+3;
  const p=document.createElementNS("http://www.w3.org/2000/svg","path");p.setAttribute("d","M"+x+" "+y+" C"+x+" "+(ty-35)+" "+tx+" "+(y+30)+" "+tx+" "+ty);p.setAttribute("stroke","#b48aff");svg.replaceChildren(p);clearTimeout(connectionTimer);connectionTimer=setTimeout(()=>svg.replaceChildren(),2000);
}
async function action(fn){
  if(busy||accountRefreshing||!token||accountInvalid)return;stopSequence();busy=true;updateButtons();drawTimeline();try{await fn();}catch(e){log(e.message,true);}finally{busy=false;drawTimeline();refreshUsage();}
}
$("file").addEventListener("change",()=>{const file=$("file").files[0];if(!file)return;action(async()=>{
  if(file.size>250*1024*1024)throw new Error("Maximum input size is 250 MB");
  step(0);log("Importing "+file.name);const result=await request("/api/import",file,true);
  showSequencePosition(0,0);job=result;installVideoTracks([]);installAudioTracks([]);if(projectCount!==null)projectCount++;setStudioBrief(null);sourceMime=["video/mp4","video/quicktime","video/webm"].includes(file.type)?file.type:"";$("saved-projects").value="";clearDirector();clearClipper();resetMusic();clips=[];cues=[];$("caption-mode").value="soft";activeCue=-1;refreshCaption();selected.clear();sceneOrder=[];titleItems=[];setTransition();resetLogo();resetPip();visuals.clear();history=[];future=[];edits={};current=-1;hideExports();
  if(objectURL)URL.revokeObjectURL(objectURL);objectURL=URL.createObjectURL(file);$("video").src=objectURL;$("placeholder").hidden=true;$("project").textContent=file.name;$("project-name").value=file.name.slice(0,160);
  $("format").textContent=job.width+" × "+job.height;step(1,true);log("Media verified · "+format(job.duration));
});$("file").value="";});
$("analyze").addEventListener("click",()=>action(async()=>{
  step(2);log("Running FFmpeg scene detection…");hideExports();
  const result=await request("/api/analyze",{id:job.id});clearDirector();clearClipper();clips=result.clips;selected=new Set(clips.map(c=>c.id));sceneOrder=[];visuals.clear();history=[];future=[];edits={};current=-1;
  step(3);log(clips.length+" scene segment(s) detected; extracting actual thumbnails and waveform");drawTimeline();
  try{const result=await request("/api/visuals",{id:job.id});visuals=new Map(result.visuals.map(v=>[v.id,v]));log("Scene thumbnails and source audio peaks ready");}
  catch(e){log("Visual extraction failed; cuts remain usable: "+e.message,true);}
  step(3,true);drawTimeline();connect(3,$("clip-0"));
}));
$("render").addEventListener("click",()=>action(async()=>{
  step(4);hideExports();log("Rendering "+selected.size+" selected scenes…");
  $("render-progress").value=0;$("render-status").textContent="Submitting";
  try{
    const submitted=await request("/api/render",{id:job.id,clips:[...selected],order:selectedOrder(),titles:titleItems,logo:logoSettings(),pip:pipSettings(),transition:transitionSettings,edits,audio_tracks:audioTracks,video_tracks:videoTracks,...clipperSettings()});
    activeRender=submitted.render_id;updateButtons();
    while(true){
      const state=await request("/api/render/status",{render_id:activeRender});
      $("render-progress").value=state.progress;$("render-status").textContent=state.status+" · "+state.progress+"%";
      if(state.status==="completed"){
        const result=state.result;step(4,true);log("MP4 export complete");$("download").href=result.url;$("download").hidden=false;
        $("preview-export").hidden=false;
        if(result.captions_url){$("download-srt").href=result.captions_url;$("download-srt").hidden=false;}
        connect(4,$("download"));
        await refreshProjects();
        break;
      }
      if(state.status==="failed"||state.status==="cancelled"){log("Render "+state.status,state.status==="failed");break;}
      await new Promise(resolve=>setTimeout(resolve,600));
    }
  }finally{activeRender=null;updateButtons();}

}));
$("video").addEventListener("timeupdate",()=>{$("time").textContent=format($("video").currentTime);updatePlayhead();updateCaptionOverlay();updateEffectPreview();});
$("video").addEventListener("seeked",updateEffectPreview);
$("video").addEventListener("loadedmetadata",()=>{updateEffectPreview();updateButtons();});
$("preview-effects").addEventListener("change",updateEffectPreview);
$("undo").addEventListener("click",()=>restore(history,future));
$("redo").addEventListener("click",()=>restore(future,history));
document.addEventListener("keydown",event=>{
  if($("export-dialog").open||event.defaultPrevented||event.repeat||event.isComposing||busy||accountRefreshing||accountInvalid||!job)return;
  const target=event.target;
  if(target instanceof Element&&(target.closest("input,textarea,select,button,[contenteditable]:not([contenteditable='false']),[role='textbox']")||target.isContentEditable))return;
  const key=event.key.toLowerCase();
  let id=null;
  if((event.ctrlKey||event.metaKey)&&!event.altKey){
    if(key==="z")id=event.shiftKey?"redo":"undo";
    else if(key==="y"&&!event.shiftKey)id="redo";
  }else if(!event.ctrlKey&&!event.metaKey&&!event.altKey&&!event.shiftKey){
    if(key==="s")id="split-scene";
    else if(key==="j")id="join-scenes";
  }
  if(id&&!$(id).disabled){event.preventDefault();$(id).click();}
});
$("ticks").addEventListener("click",e=>{if(!job)return;stopSequence();const b=$("ticks").getBoundingClientRect();$("video").currentTime=Math.max(0,Math.min(job.duration,(e.clientX-b.left)/b.width*job.duration));updatePlayhead();});
window.addEventListener("resize",updatePlayhead);
$("tracks").addEventListener("scroll",updatePlayhead);
$("file").disabled=true;drawTimeline();
refreshAccount(true);

function refreshCaption(){$("caption-text").value=cues[activeCue]?.text||"";}
function updateCaptionOverlay(){
  const now=$("video").currentTime;
  const active=cues.filter(c=>c.start<=now&&now<c.end), overlay=$("caption-overlay"), mode=$("caption-mode").value;
  overlay.className="caption-"+mode;overlay.replaceChildren();
  if(mode==="karaoke"){
    for(const cue of active){
      const row=document.createElement("div"),words=cue.text.trim().split(/\s+/);
      const progress=Math.min(words.length,Math.floor((now-cue.start)/(cue.end-cue.start)*words.length)+1);
      words.forEach((word,i)=>{const span=document.createElement("span");span.textContent=word+(i<words.length-1?" ":"");if(i<progress)span.className="spoken";row.append(span);});overlay.append(row);
    }
  }else{overlay.textContent=active.map(c=>c.text).join("\n");}
  overlay.hidden=!active.length;
}
function installCues(next){remember();cues=next;activeCue=-1;refreshCaption();hideExports();drawTimeline();log(cues.length+" source-time captions loaded");}
$("srt-file").addEventListener("change",()=>{const file=$("srt-file").files[0];$("srt-file").value="";if(!file)return;action(async()=>{if(file.size>200000)throw new Error("SRT too large");const result=await request("/api/captions/import",{id:job.id,srt:await file.text()});installCues(result.cues);});});
$("transcribe").addEventListener("click",()=>action(async()=>{log("Running local speech recognition…");const result=await request("/api/transcribe",{id:job.id});installCues(result.cues);}));
$("clear-captions").addEventListener("click",()=>{if(!busy)installCues([]);});
$("apply-caption").addEventListener("click",()=>{if(busy||activeCue<0)return;const text=$("caption-text").value.trim();if(!text){log("Caption text cannot be empty",true);return;}remember();cues[activeCue]={...cues[activeCue],text};hideExports();drawTimeline();log("Caption text updated");});

$("music-file").addEventListener("change",()=>{const file=$("music-file").files[0];$("music-file").value="";if(!file)return;action(async()=>{
  if(file.size>64*1024*1024)throw new Error("Maximum music upload is 64 MB");
  log("Decoding music and detecting audio onsets…");
  const result=await request("/api/music/import/"+job.id,file,true);musicData=result;musicName=file.name;$("use-music").checked=true;await loadMonitorMusic();hideExports();drawTimeline();log(result.beats.length+" music onsets detected");
});});
$("use-music").addEventListener("change",()=>{hideExports();drawTimeline();});
for(const id of ["music-gain","source-gain"])$(id).addEventListener("input",()=>{if(sequence){clearExportLinks();syncMonitor();}else hideExports();});
$("detect-beats").addEventListener("click",()=>action(async()=>{
  log("Analyzing audio transients…");const use_music=$("use-music").checked;
  const result=await request("/api/music/analyze",{id:job.id,use_music});if(use_music)musicData=result;else sourceBeats=result;
  drawTimeline();log(result.beats.length+" onset markers available");
}));
$("beat-cut").addEventListener("click",()=>{
  if(busy||!beatData()?.beats.length)return;
  if(clips.length&&!window.confirm("Replace existing scene cuts, trims, and effects? Captions and music stay."))return;
  action(async()=>{
    log("Building a new cut sequence from detected onsets…");hideExports();
    const result=await request("/api/music/cuts",{id:job.id,use_music:$("use-music").checked,interval:Number($("beat-interval").value)});
    clearDirector();clearClipper();clips=result.clips;selected=new Set(clips.map(c=>c.id));sceneOrder=[];visuals.clear();history=[];future=[];edits={};current=-1;drawTimeline();
    try{const result=await request("/api/visuals",{id:job.id});visuals=new Map(result.visuals.map(v=>[v.id,v]));}catch(e){log("Visual extraction failed: "+e.message,true);}
    drawTimeline();log(clips.length+" beat-based segments created");connect(3,$("clip-0"));
  });
});

$("cinematic").addEventListener("click",()=>{
  if(busy||!selected.size)return;
  remember();
  const palette=["zoom","warm","fade","contrast"];
  let index=0;
  for(const c of clips){
    if(!selected.has(c.id))continue;
    const existing=edited(c);
    const effect=c.end-c.start<.5?"contrast":palette[index%palette.length];
    edits[c.id]={start:existing.start,end:existing.end,effect};index++;
  }
  hideExports();refreshInspector();drawTimeline();log("Cinematic preset applied to "+index+" selected scenes (approximate monitor preview available)");connect(3,$("clip-"+[...selected][0]));
});

$("caption-mode").addEventListener("change",()=>{hideExports();updateCaptionOverlay();log("Caption export style: "+$("caption-mode").value);});

for(const id of ["director-prompt","director-target","director-style","director-provider"])$(id).addEventListener("input",()=>{clearDirector();updateButtons();});
$("director-plan").addEventListener("click",()=>action(async()=>{
  clearDirector();
  const provider=$("director-provider").value, style=$("director-style").value;
  const prompt=$("director-prompt").value.trim()||(provider==="preset"?"Apply "+style+" preset":"");
  if(!prompt)throw new Error("Describe the requested edit");
  log("Generating "+provider+" edit plan…");
  const result=await request("/api/director",{id:job.id,provider,style,prompt,target:$("director-target").valueAsNumber,cues,use_music:$("use-music").checked});
  directorPlan=result;$("director-result").textContent=result.clips.length+" scenes · "+result.duration+"s · "+result.reason;
  log("Validated plan ready for review");updateButtons();
}));
$("director-apply").addEventListener("click",()=>{
  if(busy||!directorPlan)return;
  if(!window.confirm("Apply director selection, trims and effects? Undo is available."))return;
  remember();selected=new Set(directorPlan.clips);sceneOrder=[];edits=directorPlan.edits;current=-1;hideExports();
  const first=directorPlan.clips[0];clearDirector();drawTimeline();log("Director plan applied to timeline");connect(3,$("clip-"+first));
});

$("clipper-suggest").addEventListener("click",()=>action(async()=>{
  log("Ranking candidate source windows…");
  const result=await request("/api/clipper/suggest",{id:job.id,target:Number($("clipper-target").value),count:$("clipper-count").valueAsNumber,style:$("clipper-style").value,cues,use_music:$("use-music").checked});
  clipBatch=result.batch;clipCandidates=result.candidates;clipDownloads.clear();drawClipper();
  $("clipper-status").textContent=clipCandidates.length+" distinct suggestions (heuristic ranking).";
  log(clipCandidates.length+" promotional clip suggestions ready");
}));
$("clipper-render-all").addEventListener("click",()=>action(async()=>{
  if(!clipBatch)return;
  let failures=0;
  for(const c of clipCandidates){
    try{await renderClip(c);}catch(e){failures++;log("Clip "+(c.id+1)+" failed: "+e.message,true);}
  }
  $("clipper-status").textContent=(clipCandidates.length-failures)+" / "+clipCandidates.length+" clips rendered in this batch";
}));

for(const id of ["export-preset","export-framing","export-quality"])$(id).addEventListener("change",()=>{hideExports();updateButtons();log("Export format updated; monitor does not preview output framing");});

async function refreshProjects(){
  const data=await request("/api/projects/list",{});
  projectCount=data.projects.length;
  const select=$("saved-projects"), prior=select.value;
  select.replaceChildren(new Option("Saved projects",""));
  for (const project of data.projects) {
    const detail = project.saved ? format(project.duration) : "unsaved";
    const status = project.render_status === "accepted" ? "pending" : project.render_status;
    const label = [project.name, detail, status].filter(Boolean).join(" · ");
    const option = new Option(label, project.id);
    option.dataset.saved = String(project.saved);
    option.dataset.export = String(project.has_export);
    select.add(option);
  }
  if([...select.options].some(o=>o.value===prior))select.value=prior;
  $("storage-mode").textContent=data.persistent?"Persistent storage":"Session only — restart clears files";
  updateButtons();
}
$("saved-projects").addEventListener("change",updateButtons);
$("save-project").addEventListener("click",()=>action(async()=>{
  const result=await request("/api/projects/save",{id:job.id,name:$("project-name").value,source_mime:sourceMime,studio_brief:studioBrief,selected:[...selected],order:selectedOrder(),titles:titleItems,logo:logoSettings(),pip:pipSettings(),transition:transitionSettings,edits,audio_tracks:audioTracks,video_tracks:videoTracks,...clipperSettings()});
  $("project").textContent=result.name;await refreshProjects();$("saved-projects").value=job.id;log("Saved project: "+result.name);
}));
$("open-project").addEventListener("click",()=>{
  if(busy||!$("saved-projects").value||$("saved-projects").selectedOptions[0]?.dataset.saved!=="true")return;
  if(job&&!window.confirm("Open saved project? Unsaved changes in the current editor will be discarded."))return;
  action(async()=>{
    const result=await request("/api/projects/open",{id:$("saved-projects").value});
    const response=await fetch(result.source_url);if(!response.ok)throw new Error("Saved source unavailable");
    const raw=await response.blob();
    sourceMime=result.state.source_mime;
    if(objectURL)URL.revokeObjectURL(objectURL);
    objectURL=URL.createObjectURL(new Blob([raw],{type:sourceMime}));
    showSequencePosition(0,0);job=result;clearDirector();clearClipper();resetMusic();clips=result.clips;visuals.clear();history=[];future=[];current=-1;activeCue=-1;
    const s=result.state;installVideoTracks(s.video_tracks||[]);installAudioTracks(s.audio_tracks||[]);setStudioBrief(s.studio_brief||null);$("director-prompt").value=(result.director_prompt||"").slice(0,1500);selected=new Set(s.selected);sceneOrder=s.order||[];titleItems=s.titles||[];setTransition(s.transition);await resetLogo(result.logo_url||null,s.logo);await resetPip(result.pip_url||null,result.pip_meta||null,s.pip);edits=s.edits;cues=s.cues;musicData=result.music;musicName="Saved soundtrack";await loadMonitorMusic();
    $("use-music").checked=s.use_music;$("music-gain").value=s.music_gain;$("source-gain").value=s.source_gain;$("caption-mode").value=s.caption_mode;$("export-preset").value=s.preset;$("export-framing").value=s.framing;$("export-quality").value=s.quality||"standard";
    $("project-name").value=s.name;$("project").textContent=s.name;$("video").src=objectURL;$("placeholder").hidden=true;$("format").textContent=job.width+" × "+job.height;
    refreshCaption();hideExports();drawTimeline();
    if(clips.length){try{const v=await request("/api/visuals",{id:job.id});visuals=new Map(v.visuals.map(x=>[x.id,x]));}catch(e){log("Visual extraction failed: "+e.message,true);}}
    drawTimeline();log("Opened saved project: "+s.name);
  });
});
$("delete-project").addEventListener("click",()=>{
  const id=$("saved-projects").value||job?.id;if(busy||!id)return;
  const name=$("saved-projects").value?$("saved-projects").selectedOptions[0].textContent:$("project-name").value||"Current import";
  if(!window.confirm("Permanently delete "+name+" and all its media and exports?"))return;
  action(async()=>{
    await request("/api/projects/delete",{id});
    if(job?.id===id){
      if(objectURL)URL.revokeObjectURL(objectURL);objectURL=null;$("video").removeAttribute("src");$("video").load();
      installVideoTracks([]);installAudioTracks([]);job=null;sceneOrder=[];titleItems=[];setTransition();resetLogo();resetPip();setStudioBrief(null);clearDirector();clearClipper();resetMusic();clips=[];selected.clear();sceneOrder=[];edits={};cues=[];visuals.clear();history=[];future=[];current=-1;activeCue=-1;refreshCaption();hideExports();
      $("placeholder").hidden=false;$("project").textContent="Untitled sequence";$("project-name").value="";$("format").textContent="NO MEDIA";
    }
    await refreshProjects();log("Project deleted");
  });
});

$("cancel-render").addEventListener("click",async()=>{if(!activeRender)return;try{const state=await request("/api/render/cancel",{render_id:activeRender});$("render-status").textContent=state.status;log("Render cancellation requested");}catch(e){log(e.message,true);}});

async function refreshUsage(){
  if(accountInvalid||!account)return;
  try{
    const response=await fetch("/api/usage",{cache:"no-store"});if(!response.ok)throw new Error("Usage unavailable");
    const data=await response.json();if(accountInvalid)return;
    usageState=PlanUI.usage(data);
    $("usage-summary").textContent=usageState?data.month+" · "+usageState.label:"Usage unavailable";
    $("usage-meter").hidden=!usageState||usageState.ratio===null;
    if(!$("usage-meter").hidden)$("usage-meter").value=100*usageState.ratio;
  }catch(e){usageState=null;$("usage-summary").textContent="Usage unavailable";$("usage-meter").hidden=true;}
  updateButtons();
}

function applyAccountControls(){
  const p=account?.capabilities;
  $("refresh-account").disabled=busy||accountRefreshing;
  if(!account||accountInvalid||accountRefreshing){
    for(const id of ["file","analyze","split-scene","join-scenes","undo","redo","render","studio-pack","save-project","open-project","delete-project","transcribe","music-file","use-music","detect-beats","beat-cut","director-plan","director-apply"])$(id).disabled=true;
    return;
  }
  for(const option of $("export-preset").options)option.disabled=!PlanUI.preset(p,option.value,job);
  for(const option of $("export-quality").options)option.disabled=!PlanUI.quality(p,option.value);
  for(const option of $("caption-mode").options)option.disabled=option.value!=="soft"&&!canFeature("animated_captions");
  $("director-provider").querySelector('option[value="ollama"]').disabled=!canFeature("ollama");
  $("director-plan").disabled ||= $("director-provider").value==="ollama"&&!canFeature("ollama");
  $("director-apply").disabled ||= $("director-provider").value==="ollama"&&!canFeature("ollama");
  $("studio-pack").disabled ||= !canFeature("studio_pack");
  $("transcribe").disabled ||= !canFeature("transcribe");
  for(const id of ["music-file","detect-beats","beat-cut","beat-interval","music-gain"])$(id).disabled ||= !canFeature("music");
  // A downgraded user can still uncheck a saved soundtrack to make a permitted export.
  $("use-music").disabled=busy||(!musicData&&!$("use-music").checked)||(!canFeature("music")&&!$("use-music").checked);
  if(p&&projectCount!==null&&projectCount>=p.max_projects)$("file").disabled=true;
  const seconds=clips.filter(c=>selected.has(c.id)).reduce((a,c)=>a+edited(c).end-edited(c).start,0);
  const allowed=PlanUI.render(p,clipperSettings(),job,seconds);
  const quotaExceeded=usageState?.remaining!=null&&Math.ceil(seconds)>usageState.remaining;
  $("render").disabled ||= !allowed||quotaExceeded;
  $("account-message").textContent=quotaExceeded&&selected.size?"Selected export exceeds the remaining monthly render quota.":!allowed&&selected.size?"Selected export settings exceed this workspace’s capabilities. Choose permitted settings.":p&&projectCount!==null&&projectCount>=p.max_projects?"Project limit reached. Delete an unused project before importing.":"";
}
async function refreshAccount(initial=false){
  if(accountRefreshing||busy)return;
  if(accountInvalid){window.location.reload();return;}
  accountRefreshing=true;updateButtons();
  try{
    const response=await fetch("/api/session",{cache:"no-store"});if(!response.ok)throw new Error("Session unavailable");
    const data=await response.json();if(typeof data.token!=="string"||!data.token)throw new Error("Session unavailable");
    if(account&&(account.workspace!==data.workspace||token!==data.token)){
      // Never retain another workspace's media in a newly authenticated editor.
      accountInvalid=true;token=null;window.location.reload();return;
    }
    account=data;token=data.token;
    if(!canFeature("music"))clearMonitorMusic();
    $("account-plan").textContent=data.plan?"C4PCUT "+data.plan.toUpperCase():data.workspace?"Private workspace":"Local editor";
    const p=data.capabilities;
    $("account-policy").textContent=p?"Max edge "+p.max_output_edge+" px · "+p.max_render_seconds+" s/export · "+p.max_projects+" projects · "+(p.qualities.join(", ")||"no export quality"):"No additional workspace capability restrictions";
    if(initial)log(data.workspace?"Private workspace: "+data.workspace:"Local processing engine ready");
    await refreshProjects();
    await refreshUsage();
  }catch(e){
    $("account-plan").textContent="Connection unavailable";$("account-policy").textContent="Refresh account to reconnect";
    $("usage-summary").textContent="Usage unavailable";$("usage-meter").hidden=true;
    accountInvalid=true;token=null;log("Account authorization unavailable",true);
  }finally{accountRefreshing=false;updateButtons();}
}
$("refresh-account").addEventListener("click",()=>refreshAccount());
document.addEventListener("visibilitychange",()=>{if(!document.hidden&&!busy&&account)refreshAccount();});
setInterval(()=>{if(!document.hidden&&!busy&&account&&!accountInvalid)refreshAccount();},30000);

function setStudioBrief(brief){
  studioBrief=brief;
  $("studio-brief-label").textContent=brief?"Attached: "+brief.title+" · "+brief.language.toUpperCase():"No Studio brief attached";
  if(!brief)$("director-prompt").value="";
}
$("studio-pack").addEventListener("change",()=>{
  const file=$("studio-pack").files[0];$("studio-pack").value="";
  if(!file||!job||busy)return;
  if(!window.confirm("Attach creative brief to current project? This replaces the project name and Director prompt, without starting generation."))return;
  action(async()=>{
    if(file.size>16384)throw new Error("Studio pack too large");
    const result=await request("/api/studio/import-pack",JSON.parse(await file.text()));
    setStudioBrief(result.brief);clearDirector();$("project-name").value=result.brief.title;$("project").textContent=result.brief.title;
    $("director-prompt").value=result.director_prompt.slice(0,1500);
    log("Studio creative brief imported; no generation or billing triggered");
  });
});
$("clear-studio-brief").addEventListener("click",()=>{if(busy||!studioBrief)return;if(!window.confirm("Detach brief and clear Director prompt?"))return;setStudioBrief(null);clearDirector();updateButtons();});
