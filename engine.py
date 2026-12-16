"""Trusted, bounded FFmpeg operations for local development."""
import json
import math
import re
import subprocess
import tempfile
import time
import sandbox
from render_queue import Cancelled
from pathlib import Path

MAX_DURATION = 600
MAX_CLIPS = 60
MAX_BYTES = 250 * 1024 * 1024

def run(args, timeout=180, cwd=None, max_file_bytes=None):
    return sandbox.run(args, timeout, cwd=cwd, max_file_bytes=max_file_bytes)

def run_render(args, duration, cancel, progress, cwd=None, timeout=300, max_file_bytes=None):
    """Poll FFmpeg machine-readable timestamps, with cancellation and a hard deadline."""
    if cancel is None:
        return run(args, timeout, cwd=cwd, max_file_bytes=max_file_bytes)
    if cancel.is_set():
        raise Cancelled()
    args=args[:1]+["-progress","pipe:1","-nostats"]+args[1:]
    command,confined=sandbox.wrap(args,timeout,max_file_bytes)
    with tempfile.TemporaryDirectory(prefix="c4pcut-progress-") as folder, tempfile.TemporaryFile() as errors:
        path=Path(folder)/"progress.log"
        with path.open("wb") as events, path.open("rb") as reader, subprocess.Popen(command,stdout=events,stderr=errors,cwd=cwd,**confined) as process:
            started=time.monotonic()
            fragment=b""
            try:
                while process.poll() is None:
                    if cancel.wait(.2):
                        raise Cancelled()
                    if time.monotonic()-started>timeout:
                        raise subprocess.TimeoutExpired(args,timeout)
                    # Separate file handles preserve independent read/write offsets.
                    data=reader.read(65536)
                    lines=(fragment+data).split(b"\n")
                    fragment=lines.pop()
                    for line in lines:
                        if line.startswith(b"out_time_us="):
                            try:
                                progress(int(line.split(b"=",1)[1])/1e6/max(.001,duration)*100)
                            except ValueError:
                                pass
                if cancel.is_set():
                    raise Cancelled()
                if process.returncode:
                    errors.seek(0)
                    raise subprocess.CalledProcessError(process.returncode,args,stderr=errors.read(8192))
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()

def probe(path):
    info = json.loads(run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)], 30).stdout)
    duration = float(info["format"]["duration"])
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    if not video or not math.isfinite(duration) or not 0 < duration <= MAX_DURATION:
        raise ValueError("Requires a video of 10 minutes or less")
    if video["width"] > 4096 or video["height"] > 4096:
        raise ValueError("Maximum input dimension is 4096 pixels")
    return {"duration": duration, "width": video["width"], "height": video["height"],
            "audio": any(s["codec_type"] == "audio" for s in info["streams"])}

def segments(duration, cuts):
    points = [0.0]
    for t in sorted(set(cuts)):
        if math.isfinite(t) and t - points[-1] >= 0.35 and duration - t >= 0.35 and len(points) < MAX_CLIPS:
            points.append(t)
    points.append(duration)
    return [{"id": i, "start": a, "end": b} for i, (a, b) in enumerate(zip(points, points[1:]))]

def analyze(path, metadata):
    result = run(["ffmpeg", "-nostdin", "-hide_banner", "-threads", "2", "-filter_threads", "2",
                  "-i", str(path), "-an", "-vf", "scale=480:-2,select='gt(scene,0.32)',showinfo",
                  "-f", "null", "-"])
    cuts = [float(x) for x in re.findall(r"pts_time:([0-9.]+)", result.stderr)]
    return segments(metadata["duration"], cuts)

def validate_selection(ids, clips):
    if not isinstance(ids, list) or not ids or len(ids) > MAX_CLIPS or any(type(i) is not int for i in ids):
        raise ValueError("Select at least one valid clip")
    if len(set(ids)) != len(ids) or any(i < 0 or i >= len(clips) for i in ids):
        raise ValueError("Invalid clip selection")
    return [clips[i] for i in sorted(ids)]

EFFECTS = {"none": "", "mono": ",hue=s=0", "warm": ",colorbalance=rs=.06:bs=-.05", "contrast": ",eq=contrast=1.15:saturation=1.10", "fade": "", "zoom": ""}

def effect_filter(effect, duration, dimensions=None):
    if effect not in EFFECTS:
        raise ValueError("Unknown effect")
    if effect == "fade":
        # Non-overlapping fade through black, preserving the edit duration.
        fade = min(.35, duration/3)
        return f",fade=t=in:st=0:d={fade:.6f},fade=t=out:st={duration-fade:.6f}:d={fade:.6f}"
    if effect == "zoom":
        if dimensions is None:
            raise ValueError("Zoom requires normalized dimensions")
        w,h=dimensions
        frames=max(1,round(duration*30)-1)
        return f",zoompan=z='1+0.12*min(1,on/{frames})':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={w}x{h}:fps=30,setsar=1"
    return EFFECTS[effect]

def validate_order(ids, order):
    """Explicit order must be a permutation of selected scene IDs."""
    if order is None:
        return sorted(ids)
    if not isinstance(order,list) or len(order)!=len(ids) or any(type(i) is not int for i in order) or len(set(order))!=len(order) or set(order)!=set(ids):
        raise ValueError("Scene order must contain each selected scene exactly once")
    return list(order)

def validate_edits(ids, clips, edits, order=None):
    validate_selection(ids, clips)
    selected = [clips[i] for i in validate_order(ids,order)]
    if not isinstance(edits, dict) or len(edits) > MAX_CLIPS:
        raise ValueError("Invalid edits")
    known = {str(c["id"]): c for c in clips}
    if any(k not in known for k in edits):
        raise ValueError("Unknown scene")
    validated = {}
    for key, item in edits.items():
        base = known[key]
        if not isinstance(item, dict) or set(item) - {"start", "end", "effect"}:
            raise ValueError("Invalid edit")
        a, b = item.get("start", base["start"]), item.get("end", base["end"])
        effect = item.get("effect", "none")
        if type(a) not in (int, float) or type(b) not in (int, float):
            raise ValueError("Invalid trim")
        if not (math.isfinite(a) and math.isfinite(b) and base["start"] <= a < b <= base["end"]):
            raise ValueError("Trim outside scene")
        if b-a < min(.1, base["end"]-base["start"]) - 1e-9:
            raise ValueError("Trim too short")
        if not isinstance(effect, str) or effect not in EFFECTS:
            raise ValueError("Unknown effect")
        validated[key] = {**base, "start": a, "end": b, "effect": effect}
    return [validated.get(str(c["id"]), c) for c in selected]

def split_scene(clips, ids, edits, order, scene, at):
    """Split a retained scene inside its current trim, remapping all scene IDs.
    Source coverage and the ordered retained duration are preserved.
    """
    if len(clips)>=MAX_CLIPS or type(scene) is not int or type(at) not in (int,float) or not math.isfinite(at):
        raise ValueError("Invalid split or scene limit reached")
    retained=validate_edits(ids,clips,edits,order)
    all_edits=validate_edits(list(range(len(clips))),clips,edits)
    chosen=next((c for c in retained if c["id"]==scene),None)
    if chosen is None or at-chosen["start"]<.1-1e-9 or chosen["end"]-at<.1-1e-9:
        raise ValueError("Split inside a selected trim, leaving at least 0.1 seconds on each side")
    mapping={}
    result=[]
    next_edits={}
    for base,edit in zip(clips,all_edits):
        old=base["id"]
        ranges=[(base["start"],at),(at,base["end"])] if old==scene else [(base["start"],base["end"])]
        mapping[old]=[]
        for a,b in ranges:
            ident=len(result)
            mapping[old].append(ident)
            result.append({"id":ident,"start":a,"end":b})
            if str(old) in edits or old==scene:
                next_edits[str(ident)]={"start":max(a,edit["start"]),"end":min(b,edit["end"]),"effect":edit.get("effect","none")}
    next_order=[new_id for c in retained for new_id in mapping[c["id"]]]
    validate_edits(next_order,result,next_edits,next_order)
    return {"clips":result,"selected":sorted(next_order),"order":next_order,"edits":next_edits,"current":mapping[scene][1]}

def join_scenes(clips, ids, edits, order, scene):
    """Join consecutive source and output scenes only if their retained trims touch."""
    if type(scene) is not int or not 0<=scene<len(clips)-1:
        raise ValueError("Invalid adjacent scene")
    retained=validate_edits(ids,clips,edits,order)
    all_edits=validate_edits(list(range(len(clips))),clips,edits)
    ordered=[c["id"] for c in retained]
    if scene not in ordered or ordered.index(scene)+1>=len(ordered) or ordered[ordered.index(scene)+1]!=scene+1:
        raise ValueError("Scenes must be adjacent in source and output order")
    left,right=all_edits[scene],all_edits[scene+1]
    if left["end"]!=right["start"] or left.get("effect","none")!=right.get("effect","none"):
        raise ValueError("Retained trims must touch and effects must match")
    result=[];next_edits={};mapping={}
    for old,base in enumerate(clips):
        if old==scene+1:
            mapping[old]=mapping[scene]
            continue
        ident=len(result);mapping[old]=ident
        if old==scene:
            result.append({"id":ident,"start":base["start"],"end":clips[old+1]["end"]})
            next_edits[str(ident)]={"start":left["start"],"end":right["end"],"effect":left.get("effect","none")}
        else:
            result.append({**base,"id":ident})
            if str(old) in edits:
                edit=all_edits[old]
                next_edits[str(ident)]={"start":edit["start"],"end":edit["end"],"effect":edit.get("effect","none")}
    next_order=[mapping[old] for old in ordered if old!=scene+1]
    validate_edits(next_order,result,next_edits,next_order)
    return {"clips":result,"selected":sorted(next_order),"order":next_order,"edits":next_edits,"current":mapping[scene]}

EXPORT_FORMATS = {"original": None, "vertical": (720,1280), "square": (720,720), "landscape": (1280,720),
                  "vertical_hd": (1080,1920), "square_hd": (1080,1080), "landscape_hd": (1920,1080),
                  "landscape_qhd": (2560,1440), "vertical_qhd": (1440,2560),
                  "landscape_4k": (3840,2160), "vertical_4k": (2160,3840)}

def validate_format(preset, framing):
    if not isinstance(preset,str) or preset not in EXPORT_FORMATS:
        raise ValueError("Unknown export format")
    if not isinstance(framing,str) or framing not in {"fit","crop"}:
        raise ValueError("Unknown framing")
    return EXPORT_FORMATS[preset]

QUALITIES = {"compact": 28, "standard": 22, "high": 18}

def validate_quality(quality):
    if not isinstance(quality,str) or quality not in QUALITIES:
        raise ValueError("Unknown render quality")
    return QUALITIES[quality]

def validate_render_budget(preset, framing, duration, quality):
    dims=validate_format(preset,framing)
    validate_quality(quality)
    if dims and max(dims)>=3840 and duration>60:
        raise ValueError("4K export limited to 60 seconds")
    if dims and max(dims)>=2560 and duration>120:
        raise ValueError("QHD export limited to 120 seconds")

def render(source, output, clips, audio, subtitle_path=None, music_path=None, music_gain=.35, source_gain=1, burn_ass=None, preset="original", framing="fit", quality="standard", cancel=None, progress=None, title_ass=None, logo_path=None, logo_position="top_right", logo_size=20, logo_opacity=1, logo_start=0, logo_end=None, pip_path=None, pip_settings=None, transition=None, audio_tracks=None, video_tracks=None, max_output_bytes=None):
    total=sum(c["end"]-c["start"] for c in clips)
    validate_render_budget(preset,framing,total,quality)
    progress=progress or (lambda value: None)
    import transitions
    transition=transitions.validate(transition)
    boundaries=transitions.halves(clips,transition,probe(source)["duration"] if transitions.needs_source(clips,transition) else None)
    blended=transitions.dissolves(clips,boundaries,transition)
    dissolve=any(blended)
    audio_crossfade=dissolve and transition.get("audio_crossfade",False) and (audio or music_path is not None)
    # Normalize timestamps and concatenate independently trimmed video/audio streams.
    filters, inputs = [], []
    if burn_ass is not None and subtitle_path is not None:
        raise ValueError("Choose either embedded or burned-in captions")
    music_index = 2 if subtitle_path is not None else 1
    segment_audio = audio or music_path is not None
    validated_tracks=[]
    for item in audio_tracks or []:
        if not isinstance(item,dict) or set(item)!={"path","start","source_in","duration","gain","muted"}:
            raise ValueError("Invalid output audio track")
        path=Path(item["path"])
        start,source_in,duration,gain=(item[k] for k in ("start","source_in","duration","gain"))
        if path.is_symlink() or not path.is_file() or any(type(v) not in (int,float) or not math.isfinite(v) for v in (start,source_in,duration,gain)) or start<0 or source_in<0 or duration<.1 or gain<0 or gain>1 or start+duration>total+.001 or type(item["muted"]) is not bool:
            raise ValueError("Invalid output audio track")
        if not item["muted"]:validated_tracks.append({**item,"path":path})
    if len(validated_tracks)>4:raise ValueError("Maximum four output audio tracks")
    video_positions={"top_left":("8","8"),"top_right":("W-w-8","8"),"bottom_left":("8","H-h-8"),"bottom_right":("W-w-8","H-h-8")}
    validated_video_tracks=[]
    for item in video_tracks or []:
        if not isinstance(item,dict) or set(item)!={"path","start","source_in","duration","position","size","hidden"}:
            raise ValueError("Invalid output video track")
        path=Path(item["path"]);start,source_in,duration=(item[k] for k in ("start","source_in","duration"))
        if path.is_symlink() or not path.is_file() or any(type(v) not in (int,float) or not math.isfinite(v) for v in (start,source_in,duration)) or start<0 or source_in<0 or duration<.1 or start+duration>total+.001 or item["position"] not in video_positions or type(item["size"]) is not int or not 15<=item["size"]<=50 or type(item["hidden"]) is not bool:
            raise ValueError("Invalid output video track")
        if not item["hidden"]:validated_video_tracks.append({**item,"path":path})
    if len(validated_video_tracks)>4:raise ValueError("Maximum four output video tracks")
    has_audio = segment_audio or bool(validated_tracks)
    # A zoom operation needs a fixed output geometry and frame rate. Normalize
    # every scene in that sequence to keep concat inputs compatible.
    dimensions = validate_format(preset,framing)
    if dimensions is None and (dissolve or any(c.get("effect") == "zoom" for c in clips)):
        info = probe(source)
        dimensions = (max(2,info["width"]//2*2),max(2,info["height"]//2*2))
    for i, c in enumerate(clips):
        a, b = c["start"], c["end"]
        if preset != "original":
            w,h = dimensions
            if framing == "fit":
                geometry = f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps=30"
            else:
                geometry = f"scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,crop={w}:{h},fps=30"
        else:
            geometry = f"scale={dimensions[0]}:{dimensions[1]},fps=30" if dimensions else "scale=trunc(iw/2)*2:trunc(ih/2)*2"
        # A cross-dissolve extends each scene's picture into its source
        # handles; audio keeps the exact edit points.
        va = a-(boundaries[i-1] if i>0 and blended[i-1] else 0)
        vb = b+(boundaries[i] if i<len(boundaries) and blended[i] else 0)
        effect = effect_filter(c.get("effect","none"), vb-va, dimensions)
        effect += transitions.filter_for(i,c,boundaries,transition,clips,a-va)
        if dissolve:effect += ",format=yuv420p,settb=AVTB"
        filters.append(f"[0:v:0]trim=start={va}:end={vb},setpts=PTS-STARTPTS,{geometry},setsar=1{effect}[v{i}]")
        inputs.append(f"[v{i}]")
        # With audio crossfade enabled, sound follows the picture handles.
        aa,ab = (va,vb) if audio_crossfade else (a,b)
        if music_path is not None:
            duration = b-a
            # Music is anchored to source time; excluded footage removes
            # the corresponding music interval. Pad short tracks with silence.
            filters.append(f"[{music_index}:a:0]apad=whole_dur={ab},atrim=start={aa}:end={ab},asetpts=PTS-STARTPTS,volume={music_gain}[m{i}]")
            if audio:
                filters.append(f"[0:a:0]apad=whole_dur={ab},atrim=start={aa}:end={ab},asetpts=PTS-STARTPTS,volume={source_gain}[s{i}]")
                filters.append(f"[s{i}][m{i}]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=.95:latency=1[a{i}]")
            else:
                filters.append(f"[m{i}]anull[a{i}]")
            inputs.append(f"[a{i}]")
        elif audio:
            pad=f"apad=whole_dur={ab}," if audio_crossfade else ""
            filters.append(f"[0:a:0]{pad}atrim=start={aa}:end={ab},asetpts=PTS-STARTPTS,volume={source_gain}[a{i}]")
            inputs.append(f"[a{i}]")
    has_layers=burn_ass is not None or title_ass is not None
    if pip_path is not None:
        import pip_video
        pip=pip_video.validate(pip_settings,probe(pip_path))
        if not pip["enabled"]:raise ValueError("Picture-in-picture must be enabled")
    video_label = "[joined]" if has_layers or logo_path is not None or pip_path is not None or validated_video_tracks else "[v]"
    concat_audio_label="[basea]" if validated_tracks and segment_audio else "[a]"
    if dissolve:
        joined="[v0]";elapsed=0
        for i in range(1,len(clips)):
            elapsed+=clips[i-1]["end"]-clips[i-1]["start"]
            half=boundaries[i-1]
            target=video_label if i==len(clips)-1 else f"[x{i}]"
            if blended[i-1]:filters.append(f"{joined}[v{i}]xfade=transition=fade:duration={2*half:.6f}:offset={elapsed-half:.6f}{target}")
            else:filters.append(f"{joined}[v{i}]concat=n=2:v=1:a=0,fps=30,settb=AVTB{target}")
            joined=target
        if segment_audio and audio_crossfade:
            joined="[a0]"
            for i in range(1,len(clips)):
                target=concat_audio_label if i==len(clips)-1 else f"[xa{i}]"
                if blended[i-1]:filters.append(f"{joined}[a{i}]acrossfade=d={2*boundaries[i-1]:.6f}:c1=tri:c2=tri{target}")
                else:filters.append(f"{joined}[a{i}]concat=n=2:v=0:a=1{target}")
                joined=target
        elif segment_audio:
            filters.append("".join(f"[a{i}]" for i in range(len(clips)))+f"concat=n={len(clips)}:v=0:a=1"+concat_audio_label)
    else:
        filters.append("".join(inputs) + f"concat=n={len(clips)}:v=1:a={int(segment_audio)}" + video_label + (concat_audio_label if segment_audio else ""))
    if validated_tracks:
        if not segment_audio:
            filters.append(f"anullsrc=channel_layout=stereo:sample_rate=48000,atrim=duration={total:.6f},asetpts=PTS-STARTPTS[basea]")
        base_input_index=1+int(subtitle_path is not None)+int(music_path is not None)+int(logo_path is not None)+int(pip_path is not None)
        track_labels=[]
        for i,item in enumerate(validated_tracks):
            index=base_input_index+i
            delay=round(item["start"]*1000)
            source_in=item["source_in"];track_duration=item["duration"];gain=item["gain"]
            filters.append(f"[{index}:a:0]atrim=start={source_in:.6f}:duration={track_duration:.6f},asetpts=PTS-STARTPTS,adelay={delay}|{delay},apad,atrim=duration={total:.6f},volume={gain:.6f}[mt{i}]")
            track_labels.append(f"[mt{i}]")
        filters.append("[basea]"+"".join(track_labels)+f"amix=inputs={1+len(track_labels)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=.95:latency=1[a]")
    layer_input=video_label
    if logo_path is not None:
        corners={"top_left":("8","8"),"top_right":("W-w-8","8"),"bottom_left":("8","H-h-8"),"bottom_right":("W-w-8","H-h-8")}
        if logo_position not in corners:raise ValueError("Invalid logo position")
        x,y=corners[logo_position]
        logo_index=1+int(subtitle_path is not None)+int(music_path is not None)
        if dimensions is None:
            info=probe(source);w,h=info["width"],info["height"]
        else:w,h=dimensions
        if type(logo_size) is not int or not 10<=logo_size<=40 or type(logo_opacity) not in (int,float) or not math.isfinite(logo_opacity) or not .1<=logo_opacity<=1:
            raise ValueError("Invalid logo appearance")
        if type(logo_start) not in (int,float) or not math.isfinite(logo_start) or not 0<=logo_start<=MAX_DURATION or (logo_end is not None and (type(logo_end) not in (int,float) or not math.isfinite(logo_end) or not logo_start<logo_end<=MAX_DURATION+.000001)):
            raise ValueError("Invalid logo timing")
        edge=max(2,int(min(w,h)*logo_size/100))
        filters.append(f"[{logo_index}:v:0]scale={edge}:{edge}:force_original_aspect_ratio=decrease,format=rgba,colorchannelmixer=aa={logo_opacity:.6f}[logo]")
        end=min(total,logo_end) if logo_end is not None else total
        enabled=f"gte(t,{logo_start:.6f})*lt(t,{end:.6f})"
        layer_input="[watermarked]" if has_layers or pip_path is not None or validated_video_tracks else "[v]"
        filters.append(f"[joined][logo]overlay=x={x}:y={y}:eof_action=repeat:repeatlast=1:enable='{enabled}'{layer_input}")
    if pip_path is not None:
        corners={"top_left":("8","8"),"top_right":("W-w-8","8"),"bottom_left":("8","H-h-8"),"bottom_right":("W-w-8","H-h-8")}
        x,y=corners[pip["position"]]
        pip_index=1+int(subtitle_path is not None)+int(music_path is not None)+int(logo_path is not None)
        if dimensions is None:
            info=probe(source);w,h=info["width"],info["height"]
        else:w,h=dimensions
        edge=max(2,int(min(w,h)*pip["size"]/100)//2*2)
        start,source_in,length=(pip[k] for k in ("start","source_in","length"))
        filters.append(f"[{pip_index}:v:0]trim=start={source_in:.6f}:duration={length:.6f},setpts=PTS-STARTPTS+{start:.6f}/TB,scale={edge}:{edge}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[pip]")
        destination="[composited]" if has_layers or validated_video_tracks else "[v]"
        enabled=f"gte(t,{start:.6f})*lt(t,{min(total,start+length):.6f})"
        filters.append(f"{layer_input}[pip]overlay=x={x}:y={y}:eof_action=pass:repeatlast=0:enable='{enabled}'{destination}")
        layer_input=destination
    if validated_video_tracks:
        if dimensions is None:
            info=probe(source);w,h=info["width"],info["height"]
        else:w,h=dimensions
        video_index_base=1+int(subtitle_path is not None)+int(music_path is not None)+int(logo_path is not None)+int(pip_path is not None)+len(validated_tracks)
        base=layer_input
        for i,item in enumerate(validated_video_tracks):
            index=video_index_base+i;x,y=video_positions[item["position"]]
            edge=max(2,int(min(w,h)*item["size"]/100)//2*2)
            start=item["start"];source_in=item["source_in"];duration=item["duration"]
            filters.append(f"[{index}:v:0]trim=start={source_in:.6f}:duration={duration:.6f},setpts=PTS-STARTPTS+{start:.6f}/TB,scale={edge}:{edge}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[vt{i}]")
            output_label=f"[vcomp{i}]" if i<len(validated_video_tracks)-1 or has_layers else "[v]"
            filters.append(f"{base}[vt{i}]overlay=x={x}:y={y}:eof_action=pass:repeatlast=0:enable='gte(t,{start:.6f})*lt(t,{start+duration:.6f})'{output_label}")
            base=output_label
        if has_layers:layer_input=base
    if has_layers:
        stages=[]
        if title_ass is not None:stages.append("ass=filename=titles.ass")
        if burn_ass is not None:stages.append("ass=filename=captions.ass")
        filters.append(layer_input+",".join(stages)+"[v]")
    args = ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-threads", "2", "-i", str(Path(source).resolve()),
            ]
    if subtitle_path is not None:
        args += ["-f", "srt", "-i", str(subtitle_path)]
    if music_path is not None:
        args += ["-i", str(Path(music_path).resolve())]
    if logo_path is not None:
        args += ["-f","image2","-pattern_type","none","-c:v","png","-i",str(Path(logo_path).resolve())]
    if pip_path is not None:
        args += ["-protocol_whitelist","file,pipe","-f","mov","-i",str(Path(pip_path).resolve())]
    for item in validated_tracks:
        args += ["-i",str(item["path"].resolve())]
    for item in validated_video_tracks:
        args += ["-protocol_whitelist","file,pipe","-f","mov","-i",str(item["path"].resolve())]
    args += ["-filter_complex_threads", "2", "-filter_complex", ";".join(filters), "-map", "[v]"]
    if has_audio:
        args += ["-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
    if subtitle_path is not None:
        args += ["-map", "1:0", "-c:s", "mov_text", "-disposition:s:0", "default"]
    args += ["-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", str(validate_quality(quality)), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(Path(output).resolve())]
    if burn_ass is not None or title_ass is not None:
        # Constant filter filenames, private working directory, no path interpolation.
        with tempfile.TemporaryDirectory(prefix="c4pcut-ass-") as working:
            if burn_ass is not None:(Path(working)/"captions.ass").write_text(burn_ass, encoding="utf-8")
            if title_ass is not None:(Path(working)/"titles.ass").write_text(title_ass, encoding="utf-8")
            run_render(args,total,cancel,progress,cwd=working,timeout=600 if preset.endswith(("4k","qhd")) else 300,max_file_bytes=max_output_bytes)
    else:
        run_render(args,total,cancel,progress,timeout=600 if preset.endswith(("4k","qhd")) else 300,max_file_bytes=max_output_bytes)
    return Path(output)

def build_visuals(source, folder, clips, metadata):
    """Extract genuine mid-scene stills and per-scene audio peak envelopes."""
    import array
    import sys
    folder = Path(folder)
    folder.mkdir(exist_ok=True)
    samples = array.array("h")
    rate = 8000
    if metadata["audio"]:
        pcm = sandbox.run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "2",
                           "-i", str(source), "-map", "0:a:0", "-vn", "-ac", "1",
                           "-ar", str(rate), "-t", str(MAX_DURATION), "-f", "s16le", "-"],
                          90, text=False).stdout
        samples.frombytes(pcm)
        if sys.byteorder != "little":
            samples.byteswap()
    output = []
    for c in clips:
        i = c["id"]
        thumb = folder / f"{i}.jpg"
        at = (c["start"] + c["end"]) / 2
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(at), "-threads", "2",
             "-i", str(source), "-map", "0:v:0", "-frames:v", "1", "-vf",
             "scale=160:-2", "-threads", "1", "-q:v", "4", str(thumb)], 12)
        if not thumb.is_file():
            raise ValueError("Cannot extract scene thumbnail")
        peaks = []
        if metadata["audio"]:
            start, end = round(c["start"] * rate), round(c["end"] * rate)
            bins = min(96, max(8, math.ceil((c["end"] - c["start"]) * 12)))
            for j in range(bins):
                a = start + (end - start) * j // bins
                b = start + (end - start) * (j + 1) // bins
                window = samples[a:min(b, len(samples))]
                peaks.append(round(max((abs(v) for v in window), default=0) / 32768, 3))
        output.append({"id": i, "peaks": peaks})
    return output
