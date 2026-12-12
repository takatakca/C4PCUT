"""Duration-preserving transitions at selected output scene boundaries.

Dips fade each side through a solid color. The cross-dissolve blends the
outgoing and incoming scenes using source handles: footage just past the
outgoing cut and just before the incoming cut. Output duration and audio
timing never change; a boundary without usable handles stays a hard cut.
"""
import math

MODES={"cut","dip_black","dip_white","dissolve"}
FRAME=1/30
def validate(value):
    if value is None:return {"mode":"cut","seconds":.5}
    if not isinstance(value,dict) or set(value)!={"mode","seconds"} or not isinstance(value["mode"],str) or value["mode"] not in MODES:
        raise ValueError("Invalid transition")
    seconds=value["seconds"]
    if type(seconds) not in (int,float) or not math.isfinite(seconds) or not .2<=seconds<=2:
        raise ValueError("Transition duration must be 0.2–2 seconds")
    return dict(value)

def halves(clips,settings,source_duration=None):
    if settings["mode"]=="cut":return [0]*max(0,len(clips)-1)
    durations=[c["end"]-c["start"] for c in clips]
    result=[min(settings["seconds"]/2,a/3,b/3) for a,b in zip(durations,durations[1:])]
    if settings["mode"]!="dissolve":return result
    if type(source_duration) not in (int,float) or not math.isfinite(source_duration) or source_duration<=0:
        raise ValueError("Cross-dissolve requires the source duration")
    limited=[]
    for half,a,b in zip(result,clips,clips[1:]):
        # Handles: footage after the outgoing cut and before the incoming cut.
        half=min(half,max(0,source_duration-a["end"]),max(0,b["start"]))
        half=math.floor(half/FRAME+1e-9)*FRAME
        limited.append(half if half>=FRAME else 0)
    return limited

def filter_for(index,clip,boundaries,settings):
    if settings["mode"] in ("cut","dissolve"):return ""
    color="white" if settings["mode"]=="dip_white" else "black"
    duration=clip["end"]-clip["start"]
    before=boundaries[index-1] if index>0 else 0
    after=boundaries[index] if index<len(boundaries) else 0
    filters=""
    if before:filters+=f",fade=t=in:st=0:d={before:.6f}:color={color}"
    if after:filters+=f",fade=t=out:st={duration-after:.6f}:d={after:.6f}:color={color}"
    return filters
