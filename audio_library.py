"""Project-local archive of bounded normalized stereo PCM soundtracks."""
import wave
import json
from pathlib import Path
from image_library import copy_atomic, ID
from video_library import digest
import music

MAX_TRACKS=4
MAX_TRACK_BYTES=116000000
MAX_TOTAL_BYTES=160*1024*1024

def root(job,create=False):
    folder=Path(job["folder"])/"audio-library"
    if folder.is_symlink():raise ValueError("Invalid audio library")
    if create:folder.mkdir(exist_ok=True)
    if folder.exists() and not folder.is_dir():raise ValueError("Invalid audio library")
    return folder

def checked_size(path):
    if path.is_symlink() or not path.is_file():raise ValueError("Soundtrack not found")
    size=path.stat().st_size
    if not 44<size<=MAX_TRACK_BYTES:raise ValueError("Invalid soundtrack size")
    return size

def duration(path,job):
    size=checked_size(path)
    try:
        with wave.open(str(path),"rb") as stream:
            frames=stream.getnframes()
            if (stream.getnchannels(),stream.getsampwidth(),stream.getframerate(),stream.getcomptype())!=(2,2,48000,"NONE"):
                raise ValueError("Expected normalized stereo PCM WAV")
            seconds=frames/48000
            if not 0<seconds<=min(600,job["metadata"]["duration"])+.001 or frames*4+44>size:
                raise ValueError("Invalid soundtrack duration")
            # Verify the data chunk really contains all declared frames.
            stream.setpos(frames-1)
            if len(stream.readframes(1))!=4:raise ValueError("Truncated soundtrack")
            return seconds
    except (wave.Error,EOFError) as exc:
        raise ValueError("Invalid normalized soundtrack") from exc

def inventory(job):
    folder=root(job);result=[]
    if not folder.exists():return result
    for path in sorted(folder.iterdir()):
        if path.suffix!=".wav" or not ID.fullmatch(path.stem):continue
        result.append({"id":path.stem,"bytes":checked_size(path),"duration":duration(path,job)})
        if len(result)>MAX_TRACKS or sum(x["bytes"] for x in result)>MAX_TOTAL_BYTES:
            raise ValueError("Audio library exceeds storage limits")
    return result

def archive(job):
    source=Path(job["folder"])/"music.wav"
    size=checked_size(source);duration(source,job);ident=digest(source)
    items=inventory(job)
    if any(x["id"]==ident for x in items):return items
    if len(items)>=MAX_TRACKS or sum(x["bytes"] for x in items)+size>MAX_TOTAL_BYTES:
        raise ValueError("Audio library limit: 4 WAVs and 160 MiB total")
    copy_atomic(source,root(job,True)/(ident+".wav"))
    return inventory(job)

def asset(job,ident):
    if not isinstance(ident,str) or not ID.fullmatch(ident):raise ValueError("Invalid audio ID")
    path=root(job)/(ident+".wav")
    checked_size(path)
    if digest(path)!=ident:raise ValueError("Invalid audio content")
    return path

def activate(job,ident):
    path=asset(job,ident);duration(path,job)
    analysis=music.analyze(path,job["metadata"]["duration"])
    copy_atomic(path,Path(job["folder"])/"music.wav")
    job["music_analysis"]=analysis
    return analysis

def delete(job,ident):
    asset(job,ident)
    if any(item.get("id")==ident for item in job.get("audio_tracks",[]) if isinstance(item,dict)):
        raise ValueError("Remove this soundtrack from the current timeline and save before deleting it")
    manifest=Path(job["folder"])/"project.json"
    if manifest.is_file() and manifest.stat().st_size<=262144:
        try:
            state=json.loads(manifest.read_text(encoding="utf-8")).get("state",{})
            if any(item.get("id")==ident for item in state.get("audio_tracks",[]) if isinstance(item,dict)):
                raise ValueError("This soundtrack is used by the saved project; save without it before deleting")
        except (json.JSONDecodeError,AttributeError,TypeError):
            raise ValueError("Cannot safely verify saved soundtrack references")
    (root(job)/(ident+".wav")).unlink()
    return inventory(job)
