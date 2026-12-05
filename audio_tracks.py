"""Validated output-timeline audio tracks backed by the project audio library."""
import math
import audio_library

MAX_TRACKS=4
FIELDS={"id","start","source_in","duration","gain","muted"}

def validate(job,items,output_duration):
    if not isinstance(items,list) or len(items)>MAX_TRACKS:
        raise ValueError("Maximum four audio tracks")
    if type(output_duration) not in (int,float) or not math.isfinite(output_duration) or output_duration<0:
        raise ValueError("Invalid output timeline duration")
    result=[];seen=set()
    for item in items:
        if not isinstance(item,dict) or set(item)!=FIELDS:
            raise ValueError("Invalid audio track")
        ident=item["id"]
        if not isinstance(ident,str) or ident in seen:
            raise ValueError("Each archived soundtrack can be used once per timeline")
        seen.add(ident)
        path=audio_library.asset(job,ident)
        source_duration=audio_library.duration(path,job)
        start,source_in,duration,gain=(item[k] for k in ("start","source_in","duration","gain"))
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in (start,source_in,duration,gain)):
            raise ValueError("Invalid audio track timing or gain")
        if start<0 or source_in<0 or duration<.1 or gain<0 or gain>1 or start+duration>output_duration+.001 or source_in+duration>source_duration+.001:
            raise ValueError("Audio track exceeds its source or output timeline")
        if type(item["muted"]) is not bool:
            raise ValueError("Invalid audio track mute state")
        result.append({"id":ident,"start":round(float(start),6),"source_in":round(float(source_in),6),"duration":round(float(duration),6),"gain":round(float(gain),4),"muted":item["muted"]})
    return result

def resolve(job,items):
    return [{"path":audio_library.asset(job,item["id"]),**{k:item[k] for k in ("start","source_in","duration","gain","muted")}} for item in items]
