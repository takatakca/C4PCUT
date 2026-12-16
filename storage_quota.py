"""Disk quota for one storage root (one owner or workspace).

Two limits apply to every operation that writes media: the bytes already
stored under the root may not exceed the quota, and the filesystem must
keep a minimum of free space. Renders also receive the remaining room as
a hard output-file limit.
"""
import os
import shutil
from pathlib import Path

MIB=1024*1024
RENDER_FLOOR=16*MIB

class StorageFull(Exception):
    pass

def _megabytes(name,default,low,high):
    raw=os.environ.get(name)
    if raw is None or raw=="":return default
    if not raw.isdigit() or not low<=int(raw)<=high:raise ValueError(f"Invalid {name}")
    return int(raw)

def config():
    """(quota bytes, minimum free bytes) from the environment."""
    return (_megabytes("C4PCUT_STORAGE_QUOTA_MB",8192,64,1048576)*MIB,
            _megabytes("C4PCUT_STORAGE_MIN_FREE_MB",512,0,1048576)*MIB)

def used(root):
    """Bytes of regular files under root; symlinks are never followed."""
    total=0
    for folder,names,files in os.walk(root,followlinks=False):
        for name in files:
            try:
                info=os.lstat(os.path.join(folder,name))
            except OSError:
                continue
            if os.path.isfile(os.path.join(folder,name)) and not os.path.islink(os.path.join(folder,name)):
                total+=info.st_size
    return total

def remaining(root):
    quota,floor=config()
    root=Path(root)
    return max(0,min(quota-used(root),shutil.disk_usage(root).free-floor))

def require(root,incoming):
    """Refuse an operation about to add `incoming` bytes."""
    if incoming<0 or incoming>remaining(root):raise StorageFull()

# Bytes an operation may add beyond its upload: normalized copies and archives.
EXTRA={"/api/import":0,"/api/pip/import/":24*MIB,"/api/logo/import/":2*MIB,"/api/music/import/":128*MIB,
       "/api/render":RENDER_FLOOR,"/api/clipper/render":RENDER_FLOOR,"/api/studio/import-pack":MIB,
       "/api/library/audio/archive":64*MIB,"/api/library/videos/archive":24*MIB,"/api/library/images/archive":2*MIB,
       "/api/library/audio/activate":64*MIB,"/api/library/videos/activate":24*MIB,"/api/library/images/activate":2*MIB}

def needed(path,size):
    """Room a writing request must find; None for requests that never add media (reads, deletes, edits)."""
    for prefix,extra in EXTRA.items():
        if path==prefix or (prefix.endswith("/") and path.startswith(prefix)):
            return max(0,size)+extra
    return None

def output_cap(root):
    """Largest file a render may write now; refuses when almost no room is left."""
    room=remaining(root)
    if room<RENDER_FLOOR:raise StorageFull()
    return room
