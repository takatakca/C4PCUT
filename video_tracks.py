"""Validated output-timeline video overlays backed by the project video library."""
import math
import video_library

MAX_TRACKS=4
FIELDS={"id","start","source_in","duration","position","size","hidden"}
POSITIONS={"top_left","top_right","bottom_left","bottom_right"}

def validate(job,items,output_duration):
    if not isinstance(items,list) or len(items)>MAX_TRACKS:
        raise ValueError("Maximum four video overlay tracks")
    if type(output_duration) not in (int,float) or not math.isfinite(output_duration) or output_duration<0:
        raise ValueError("Invalid output timeline duration")
    result=[];seen=set()
    for item in items:
        if not isinstance(item,dict) or set(item)!=FIELDS:
            raise ValueError("Invalid video overlay track")
        ident=item["id"]
        if not isinstance(ident,str) or ident in seen:
            raise ValueError("Each archived video can be used once per timeline")
        seen.add(ident)
        path=video_library.asset(job,ident)
        meta=video_library.metadata(path)
        start,source_in,duration=(item[k] for k in ("start","source_in","duration"))
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in (start,source_in,duration)):
            raise ValueError("Invalid video track timing")
        if start<0 or source_in<0 or duration<.1 or start+duration>output_duration+.001 or source_in+duration>meta["duration"]+.001:
            raise ValueError("Video overlay exceeds its source or output timeline")
        if item["position"] not in POSITIONS or type(item["size"]) is not int or not 15<=item["size"]<=50 or type(item["hidden"]) is not bool:
            raise ValueError("Invalid video overlay appearance")
        result.append({"id":ident,"start":round(float(start),6),"source_in":round(float(source_in),6),
                       "duration":round(float(duration),6),"position":item["position"],"size":item["size"],"hidden":item["hidden"]})
    return result

def resolve(job,items):
    return [{"path":video_library.asset(job,item["id"]),**{k:item[k] for k in ("start","source_in","duration","position","size","hidden")}} for item in items]
