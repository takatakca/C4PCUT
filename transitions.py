"""Duration-preserving transitions at selected output scene boundaries.

Dips fade each side through a solid color. The cross-dissolve blends the
outgoing and incoming scenes using source handles: footage just past the
outgoing cut and just before the incoming cut. Output duration and audio
timing never change; a boundary without usable handles stays a hard cut.

The top-level mode and duration are the default for every cut. Optional
"cuts" entries override the boundary that follows a given scene id.
"""
import math
import re

MODES={"cut","dip_black","dip_white","dissolve"}
DIPS={"dip_black":"black","dip_white":"white"}
FRAME=1/30
MAX_CUTS=500
CUT_ID=re.compile(r"(0|[1-9][0-9]{0,5})\Z")

def _one(value,keys):
    if not isinstance(value,dict) or not {"mode","seconds"}<=set(value)<=keys or not isinstance(value["mode"],str) or value["mode"] not in MODES:
        raise ValueError("Invalid transition")
    seconds=value["seconds"]
    if type(seconds) not in (int,float) or not math.isfinite(seconds) or not .2<=seconds<=2:
        raise ValueError("Transition duration must be 0.2–2 seconds")
    return {"mode":value["mode"],"seconds":seconds}

def validate(value):
    if value is None:return {"mode":"cut","seconds":.5}
    result=_one(value,{"mode","seconds","cuts","audio_crossfade"})
    crossfade=value.get("audio_crossfade",False)
    if type(crossfade) is not bool:raise ValueError("Invalid transition")
    cuts=value.get("cuts")
    if cuts is not None:
        if not isinstance(cuts,dict) or len(cuts)>MAX_CUTS or not all(isinstance(k,str) and CUT_ID.match(k) for k in cuts):
            raise ValueError("Invalid transition")
        if cuts:result["cuts"]={k:_one(cuts[k],{"mode","seconds"}) for k in sorted(cuts,key=int)}
    # Optional: cross-dissolved cuts also crossfade the sound over the same handles.
    if crossfade:result["audio_crossfade"]=True
    return result

def per_boundary(clips,settings):
    """Effective setting for the cut after each clip except the last."""
    cuts=settings.get("cuts",{});default={"mode":settings["mode"],"seconds":settings["seconds"]}
    return [cuts.get(str(c.get("id")),default) for c in clips[:-1]]

def needs_source(clips,settings):
    return any(s["mode"]=="dissolve" for s in per_boundary(clips,settings))

def halves(clips,settings,source_duration=None):
    result=[]
    for setting,a,b in zip(per_boundary(clips,settings),clips,clips[1:]):
        if setting["mode"]=="cut":result.append(0);continue
        half=min(setting["seconds"]/2,(a["end"]-a["start"])/3,(b["end"]-b["start"])/3)
        if setting["mode"]=="dissolve":
            if type(source_duration) not in (int,float) or not math.isfinite(source_duration) or source_duration<=0:
                raise ValueError("Cross-dissolve requires the source duration")
            # Handles: footage after the outgoing cut and before the incoming cut.
            half=min(half,max(0,source_duration-a["end"]),max(0,b["start"]))
            half=math.floor(half/FRAME+1e-9)*FRAME
            if half<FRAME:half=0
        result.append(half)
    return result

def dissolves(clips,boundaries,settings):
    return [s["mode"]=="dissolve" and h>0 for s,h in zip(per_boundary(clips,settings),boundaries)]

def filter_for(index,clip,boundaries,settings,clips=None,lead=0):
    """Dip fades for one clip. `lead` is picture added before the clip by a dissolve handle."""
    per=per_boundary(clips,settings) if clips is not None else [settings]*len(boundaries)
    duration=clip["end"]-clip["start"]
    filters=""
    if index>0 and boundaries[index-1] and per[index-1]["mode"] in DIPS:
        filters+=f",fade=t=in:st=0:d={boundaries[index-1]:.6f}:color={DIPS[per[index-1]['mode']]}"
    if index<len(boundaries) and boundaries[index] and per[index]["mode"] in DIPS:
        after=boundaries[index]
        filters+=f",fade=t=out:st={lead+duration-after:.6f}:d={after:.6f}:color={DIPS[per[index]['mode']]}"
    return filters
