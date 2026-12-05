"""Bounded archive of already normalized, silent project-local secondary clips."""
import hashlib
import json
from pathlib import Path
import engine
import pip_video
from image_library import copy_atomic, ID

MAX_VIDEOS=4
MAX_TOTAL_BYTES=48*1024*1024

def root(job,create=False):
    folder=Path(job["folder"])/"video-library"
    if folder.is_symlink():raise ValueError("Invalid video library")
    if create:folder.mkdir(exist_ok=True)
    if folder.exists() and not folder.is_dir():raise ValueError("Invalid video library")
    return folder

def checked_size(path):
    if path.is_symlink() or not path.is_file():raise ValueError("Video not found")
    size=path.stat().st_size
    if not 0<size<=pip_video.MAX_BYTES:raise ValueError("Invalid archived video size")
    return size

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

def metadata(path):
    checked_size(path)
    meta=engine.probe(path)
    if meta["audio"] or max(meta["width"],meta["height"])>720 or not .1<=meta["duration"]<=30.04:
        raise ValueError("Invalid normalized secondary video")
    return meta

def inventory(job):
    folder=root(job)
    result=[]
    if not folder.exists():return result
    for path in sorted(folder.iterdir()):
        if path.suffix!=".mp4" or not ID.fullmatch(path.stem):continue
        meta=metadata(path)
        result.append({"id":path.stem,"bytes":checked_size(path),"duration":meta["duration"],"width":meta["width"],"height":meta["height"]})
        if len(result)>MAX_VIDEOS or sum(x["bytes"] for x in result)>MAX_TOTAL_BYTES:
            raise ValueError("Video library exceeds storage limits")
    return result

def archive(job):
    source=Path(job["folder"])/"pip.mp4"
    size=checked_size(source)
    metadata(source)
    ident=digest(source)
    items=inventory(job)
    if any(x["id"]==ident for x in items):return items
    if len(items)>=MAX_VIDEOS or sum(x["bytes"] for x in items)+size>MAX_TOTAL_BYTES:
        raise ValueError("Video library limit: 4 MP4s and 48 MiB total")
    copy_atomic(source,root(job,True)/(ident+".mp4"))
    return inventory(job)

def asset(job,ident):
    if not isinstance(ident,str) or not ID.fullmatch(ident):raise ValueError("Invalid video ID")
    path=root(job)/(ident+".mp4")
    checked_size(path)
    if digest(path)!=ident:raise ValueError("Invalid video content")
    return path

def activate(job,ident):
    path=asset(job,ident)
    meta=metadata(path)
    copy_atomic(path,Path(job["folder"])/"pip.mp4")
    job["pip_meta"]=meta
    return meta

def delete(job,ident):
    asset(job,ident)
    if any(item.get("id")==ident for item in job.get("video_tracks",[]) if isinstance(item,dict)):
        raise ValueError("Remove this video from the current timeline and save before deleting it")
    manifest=Path(job["folder"])/"project.json"
    if manifest.is_file() and manifest.stat().st_size<=262144:
        try:
            state=json.loads(manifest.read_text(encoding="utf-8")).get("state",{})
            if any(item.get("id")==ident for item in state.get("video_tracks",[]) if isinstance(item,dict)):
                raise ValueError("This video is used by the saved project; save without it before deleting")
        except (json.JSONDecodeError,AttributeError,TypeError):
            raise ValueError("Cannot safely verify saved video references")
    (root(job)/(ident+".mp4")).unlink()
    return inventory(job)
