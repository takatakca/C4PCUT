"""Private single-user saved projects, using bounded manifests and fixed paths."""
import json
import logging
import math
import os
import re
import shutil
import secrets
import tempfile
from pathlib import Path
import engine
import captions
import titles
import logos
import pip_video
import transitions
import music
import audio_tracks as audio_track_engine
import video_tracks as video_track_engine
import studio_pack

ID = re.compile(r"[a-f0-9]{32}")
MAX_PROJECTS = 8
MAX_MANIFEST = 262144
MIMES = {"mp4":"video/mp4","mov":"video/quicktime","webm":"video/webm","m4v":"video/mp4"}

def clean_name(name):
    if not isinstance(name,str) or not name.strip() or len(name)>160 or any(ord(c)<32 for c in name):
        raise ValueError("Invalid project name")
    return name.strip()

def validate_segments(clips, duration):
    if not isinstance(clips,list) or len(clips)>engine.MAX_CLIPS:
        raise ValueError("Invalid scenes")
    last=0
    for i,c in enumerate(clips):
        if not isinstance(c,dict) or set(c)!={"id","start","end"} or type(c["id"]) is not int or c["id"]!=i:
            raise ValueError("Invalid scene")
        a,b=c["start"],c["end"]
        if any(type(x) not in (float,int) or not math.isfinite(x) for x in (a,b)) or abs(a-last)>1e-6 or not a<b<=duration+1e-6:
            raise ValueError("Invalid scene boundaries")
        last=b
    if clips and abs(last-duration)>1e-6:
        raise ValueError("Incomplete scene coverage")
    return clips

def restore_scene_layout(job, expected, replacement):
    """Compare-and-swap a bounded full source partition within the current job."""
    duration=job["metadata"]["duration"]
    for layout in (expected,replacement):
        if not layout:
            raise ValueError("Cannot restore an empty scene layout")
        validate_segments(layout,duration)
        # Restored layouts must cover the exact original source without gaps.
        if layout[0]["start"]!=0 or layout[-1]["end"]!=duration or any(a["end"]!=b["start"] for a,b in zip(layout,layout[1:])):
            raise ValueError("Invalid scene coverage")
    if job.get("clips")!=expected:
        raise ValueError("Scene layout changed; reopen the saved project or analyze again")
    job["clips"]=[dict(c) for c in replacement]
    return job["clips"]

def validate_state(payload, clips, metadata, has_music, has_logo=False, pip_meta=None, job=None):
    name=clean_name(payload.get("name"))
    selected=payload.get("selected",[])
    edits=payload.get("edits",{})
    if not isinstance(selected,list) or not isinstance(edits,dict):
        raise ValueError("Invalid saved selection")
    # Validate every edit even when its scene is not selected.
    if clips:
        engine.validate_edits(list(range(len(clips))),clips,edits)
        if selected:
            engine.validate_selection(selected,clips)
    elif selected or edits:
        raise ValueError("No scenes available")
    order=engine.validate_order(selected,payload.get("order"))
    ordered_clips=engine.validate_edits(selected,clips,edits,order) if selected else []
    output_duration=sum(c["end"]-c["start"] for c in ordered_clips)
    raw_audio_tracks=payload.get("audio_tracks",[])
    raw_video_tracks=payload.get("video_tracks",[])
    if job is None and (raw_audio_tracks or raw_video_tracks):raise ValueError("Media tracks require a project library")
    audio_track_state=audio_track_engine.validate(job,raw_audio_tracks,output_duration) if job is not None else []
    video_track_state=video_track_engine.validate(job,raw_video_tracks,output_duration) if job is not None else []
    use_music=payload.get("use_music",False)
    if type(use_music) is not bool or (use_music and not has_music):
        raise ValueError("Invalid music state")
    preset,framing=payload.get("preset","original"),payload.get("framing","fit")
    engine.validate_format(preset,framing)
    quality=payload.get("quality","standard")
    engine.validate_quality(quality)
    mime=payload.get("source_mime","video/mp4")
    if not isinstance(mime,str) or mime not in set(MIMES.values()) | {""}:
        raise ValueError("Invalid source MIME")
    brief=payload.get("studio_brief")
    if brief is not None:
        brief=studio_pack.parse_brief(brief)
    return {"name":name,"selected":selected,"order":order,"edits":edits,"source_mime":mime,"studio_brief":brief,
            "cues":captions.validate(payload.get("cues",[]),metadata["duration"]),
            "titles":titles.validate(payload.get("titles",[]),metadata["duration"]),
            "logo":logos.validate(payload.get("logo"),has_logo,metadata["duration"]),
            "pip":pip_video.validate(payload.get("pip"),pip_meta,metadata["duration"]),
            "transition":transitions.validate(payload.get("transition")),
            "caption_mode":captions.validate_mode(payload.get("caption_mode","soft")),
            "use_music":use_music,"music_gain":music.validate_gain(payload.get("music_gain",.35)),
            "source_gain":music.validate_gain(payload.get("source_gain",1)),
            "preset":preset,"framing":framing,"quality":quality,"audio_tracks":audio_track_state,"video_tracks":video_track_state}

MEDIA_FILES={"music":("music.wav","music_analysis"),"logo":("logo.png",None),"pip":("pip.mp4","pip_meta")}

def media_inventory(job):
    folder=job["folder"]
    result=[]
    for kind,(name,_) in MEDIA_FILES.items():
        path=folder/name
        if path.is_file() and not path.is_symlink():
            result.append({"kind":kind,"bytes":path.stat().st_size})
    return result

def remove_media(job,kind):
    if not isinstance(kind,str) or kind not in MEDIA_FILES:
        raise ValueError("Unknown removable media")
    name,metadata=MEDIA_FILES[kind]
    path=job["folder"]/name
    if path.is_symlink():raise ValueError("Invalid media path")
    path.unlink(missing_ok=True)
    if metadata:job.pop(metadata,None)
    # Only the working copy is removed; saved revision remains intact until save.
    return media_inventory(job)

def save(job, payload):
    folder=job["folder"]
    clips=validate_segments(job.get("clips",[]),job["metadata"]["duration"])
    pip_meta=job.get("pip_meta") if (folder/"pip.mp4").is_file() else None
    state=validate_state(payload,clips,job["metadata"],(folder/"music.wav").is_file(),(folder/"logo.png").is_file(),pip_meta,job)
    # Immutable soundtrack copy per saved revision. The current working
    # soundtrack can be replaced without changing the prior saved revision.
    revision=secrets.token_hex(16) if (folder/"music.wav").is_file() else None
    logo_revision=secrets.token_hex(16) if (folder/"logo.png").is_file() else None
    pip_revision=secrets.token_hex(16) if pip_meta else None
    manifest={"pip_revision":pip_revision,"pip_meta":pip_meta,"logo_revision":logo_revision,"version":1,"metadata":job["metadata"],"clips":clips,"state":state,"music_revision":revision}
    raw=json.dumps(manifest,ensure_ascii=False,allow_nan=False).encode("utf-8")
    if len(raw)>MAX_MANIFEST:
        raise ValueError("Project manifest too large")
    tmp=folder/"project.pending"
    try:
        if revision:
            shutil.copyfile(folder/"music.wav",folder/f"saved-{revision}.wav")
        if logo_revision:
            shutil.copyfile(folder/"logo.png",folder/f"saved-logo-{logo_revision}.png")
        if pip_revision:shutil.copyfile(folder/"pip.mp4",folder/f"saved-pip-{pip_revision}.mp4")
        with tmp.open("wb") as out:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        tmp.replace(folder/"project.json")
    except Exception:
        tmp.unlink(missing_ok=True)
        if revision:
            (folder/f"saved-{revision}.wav").unlink(missing_ok=True)
        if logo_revision:
            (folder/f"saved-logo-{logo_revision}.png").unlink(missing_ok=True)
        if pip_revision:(folder/f"saved-pip-{pip_revision}.mp4").unlink(missing_ok=True)
        raise
    # The manifest is the commit point. Cleanup can be retried on the next save.
    job["audio_tracks"] = state["audio_tracks"]
    job["video_tracks"] = state["video_tracks"]
    revisions = (
        ("saved-pip-*.mp4", f"saved-pip-{pip_revision}.mp4"),
        ("saved-logo-*.png", f"saved-logo-{logo_revision}.png"),
        ("saved-*.wav", f"saved-{revision}.wav"),
    )
    for pattern, current in revisions:
        for old in folder.glob(pattern):
            if old.name != current:
                try:
                    old.unlink(missing_ok=True)
                except OSError:
                    logging.warning("Could not remove obsolete project media", exc_info=True)
    return state

def read(folder):
    path=folder/"project.json"
    if not path.is_file() or path.stat().st_size>MAX_MANIFEST or not (folder/"source.media").is_file():
        raise ValueError("Missing or invalid saved project")
    data=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data,dict):
        raise ValueError("Invalid project manifest")
    if data.get("version")!=1:
        raise ValueError("Unsupported project version")
    meta=data.get("metadata")
    if not isinstance(meta,dict) or not isinstance(data.get("state"),dict):
        raise ValueError("Invalid project metadata or state")
    duration=meta.get("duration")
    if type(duration) not in (int,float) or not 0<duration<=engine.MAX_DURATION:
        raise ValueError("Invalid project duration")
    clips=validate_segments(data.get("clips"),duration)
    revision=data.get("music_revision")
    if revision is not None and (not isinstance(revision,str) or not ID.fullmatch(revision) or not (folder/f"saved-{revision}.wav").is_file()):
        raise ValueError("Missing saved soundtrack")
    logo_revision=data.get("logo_revision")
    if logo_revision is not None and (not isinstance(logo_revision,str) or not ID.fullmatch(logo_revision) or not (folder/f"saved-logo-{logo_revision}.png").is_file()):
        raise ValueError("Missing saved logo")
    pip_revision=data.get("pip_revision");pip_meta=data.get("pip_meta")
    if pip_revision is not None:
        if not isinstance(pip_revision,str) or not ID.fullmatch(pip_revision) or not (folder/f"saved-pip-{pip_revision}.mp4").is_file() or not isinstance(pip_meta,dict) or type(pip_meta.get("duration")) not in (int,float) or not .1<=pip_meta["duration"]<=30.04:
            raise ValueError("Invalid saved secondary video")
    elif pip_meta is not None:raise ValueError("Missing saved secondary revision")
    data["state"]=validate_state(data["state"],clips,meta,revision is not None,logo_revision is not None,pip_meta,{"folder":folder,"metadata":meta})
    return data

def _publish_media(folder, staging):
    """Replace validated media under the server's media lock, undoing partial writes."""
    changed = []
    try:
        for name, _ in MEDIA_FILES.values():
            target = folder / name
            replacement = staging / name
            backup = staging / ("old-" + name)
            if target.is_symlink():
                raise ValueError("Invalid working media path")
            if target.exists():
                # Keep the prior bytes available to readers until the atomic replacement.
                try:
                    backup.hardlink_to(target)
                except OSError:
                    shutil.copyfile(target, backup)
            if replacement.exists():
                replacement.replace(target)
            else:
                target.unlink(missing_ok=True)
            changed.append((target, backup))
    except Exception:
        for target, backup in reversed(changed):
            if backup.exists():
                backup.replace(target)
            else:
                target.unlink(missing_ok=True)
        raise

def restore(folder):
    data = read(folder)
    state = data["state"]
    duration = data["metadata"]["duration"]
    result = {"folder": folder, "metadata": data["metadata"], "clips": data["clips"],
              "audio_tracks": state["audio_tracks"], "video_tracks": state["video_tracks"]}
    # A missing revision means removal. Defer removals too until all probes succeed.
    with tempfile.TemporaryDirectory(dir=folder, prefix=".restore-", ignore_cleanup_errors=True) as directory:
        staging = Path(directory)
        if data.get("music_revision"):
            track = staging / "music.wav"
            shutil.copyfile(folder / f"saved-{data['music_revision']}.wav", track)
            result["music_analysis"] = music.analyze(track, duration)
        if data.get("logo_revision"):
            logo = staging / "logo.png"
            shutil.copyfile(folder / f"saved-logo-{data['logo_revision']}.png", logo)
            logos.dimensions(logo)
        if data.get("pip_revision"):
            asset = staging / "pip.mp4"
            shutil.copyfile(folder / f"saved-pip-{data['pip_revision']}.mp4", asset)
            meta = engine.probe(asset)
            if meta["audio"] or max(meta["width"], meta["height"]) > 720 or meta["duration"] > 30.04:
                raise ValueError("Invalid saved secondary video")
            pip_video.validate(state["pip"], meta, duration)
            result["pip_meta"] = meta
        _publish_media(folder, staging)
    return result, state

def list_saved(root):
    result=[]
    for folder in sorted(root.iterdir()):
        if not ID.fullmatch(folder.name) or not folder.is_dir() or folder.is_symlink():
            continue
        try:
            data=read(folder)
            result.append({"id":folder.name,"name":data["state"]["name"],"duration":data["metadata"]["duration"],"saved":True})
        except (OSError,ValueError,KeyError,TypeError):
            result.append({"id":folder.name,"name":"Unsaved or unreadable import "+folder.name[:8],"duration":None,"saved":False})
    return result
