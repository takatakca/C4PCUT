"""Confinement for FFmpeg/ffprobe child processes that read untrusted media.

Always applied: a minimal environment, no stdin, hard resource limits, and
on every input a file/pipe-only protocol whitelist plus a demuxer whitelist.
The demuxer whitelist is what stops manifest formats (DASH, HLS, concat
scripts, SDP...) disguised as uploads: FFmpeg's DASH reader fetches remote
URLs even under a file/pipe protocol whitelist. When the kernel allows
unprivileged user namespaces, the child also runs in an empty network
namespace.

This is process-level hardening. It does not replace running production
render workers in a separate, network-isolated container.
"""
import functools
import os
import resource
import shutil
import subprocess

TOOLS={"ffmpeg","ffprobe"}
# Self-contained containers and elementary formats only; no playlists or manifests.
FORMATS="mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,mpeg,mpegvideo,flv,asf,ogg,wav,mp3,aac,flac,aiff,lavfi,image2,png_pipe,jpeg_pipe,srt,ass,nut"
OPTIONS=(("-protocol_whitelist","file,pipe"),("-format_whitelist",FORMATS))
NETNS=["unshare","--user","--map-root-user","--net","--"]
KEEP=("PATH","LANG","LC_ALL","TMPDIR","FONTCONFIG_FILE","FONTCONFIG_PATH")

def _megabytes(name,default,low,high):
    raw=os.environ.get(name)
    if raw is None or raw=="":return default
    if not raw.isdigit() or not low<=int(raw)<=high:raise ValueError(f"Invalid {name}")
    return int(raw)

def applies(args):
    return bool(args) and os.path.basename(str(args[0])) in TOOLS

def environment():
    env={k:os.environ[k] for k in KEEP if k in os.environ}
    env.setdefault("PATH","/usr/local/bin:/usr/bin:/bin")
    env["HOME"]="/nonexistent"
    return env

def whitelist(args):
    """Add the protocol and demuxer whitelists to every input lacking them."""
    args=[str(a) for a in args]
    if os.path.basename(args[0])=="ffprobe":
        extra=[x for name,value in OPTIONS if name not in args for x in (name,value)]
        return args[:1]+extra+args[1:]
    result=[];seen=set()
    for item in args:
        if item.startswith("-") and item in dict(OPTIONS):seen.add(item)
        if item=="-i":
            for name,value in OPTIONS:
                if name not in seen:result+=[name,value]
            seen=set()
        result.append(item)
    return result

def limits(timeout,max_file_bytes=None):
    """Limits installed in the child between fork and exec."""
    file_bytes=_megabytes("C4PCUT_RENDER_MAX_FILE_MB",4096,1,65536)*1024*1024
    if max_file_bytes is not None:file_bytes=max(0,min(file_bytes,int(max_file_bytes)))
    memory=_megabytes("C4PCUT_RENDER_MEMORY_MB",0,256,262144)*1024*1024
    cpu=int(max(1,timeout)*(os.cpu_count() or 2))+30
    def install():
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        resource.setrlimit(resource.RLIMIT_NOFILE,(256,256))
        resource.setrlimit(resource.RLIMIT_FSIZE,(file_bytes,file_bytes))
        resource.setrlimit(resource.RLIMIT_CPU,(cpu,cpu))
        if memory:resource.setrlimit(resource.RLIMIT_AS,(memory,memory))
    return install

@functools.lru_cache(maxsize=1)
def _netns_available():
    if not shutil.which("unshare"):return False
    try:
        return subprocess.run(NETNS+["true"],stdin=subprocess.DEVNULL,capture_output=True,timeout=5).returncode==0
    except (OSError,subprocess.SubprocessError):
        return False

def network_mode():
    mode=os.environ.get("C4PCUT_RENDER_NETNS","auto")
    if mode not in ("auto","required","off"):raise ValueError("Invalid C4PCUT_RENDER_NETNS")
    return mode

def network_isolated():
    mode=network_mode()
    if mode=="off":return False
    available=_netns_available()
    if mode=="required" and not available:
        raise RuntimeError("Render network isolation is required but unprivileged network namespaces are unavailable")
    return available

def status():
    """Non-secret summary for operators and tests."""
    try:isolated=network_isolated()
    except RuntimeError:isolated=False
    return {"protocols":"file,pipe","formats":FORMATS,"limits":True,"network_namespace":isolated,"network_mode":network_mode()}

def wrap(args,timeout,max_file_bytes=None):
    """Return (argv, Popen keyword arguments) for a confined media tool."""
    if not applies(args):return list(args),{}
    argv=whitelist(args)
    if network_isolated():argv=NETNS+argv
    return argv,{"env":environment(),"stdin":subprocess.DEVNULL,"preexec_fn":limits(timeout,max_file_bytes)}

def run(args,timeout,cwd=None,text=True,max_file_bytes=None):
    argv,options=wrap(args,timeout,max_file_bytes)
    return subprocess.run(argv,check=True,capture_output=True,text=text,timeout=timeout,cwd=cwd,**options)
