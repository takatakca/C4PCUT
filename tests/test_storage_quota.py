import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from collections import namedtuple
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine
import server
import storage_quota
from usage import Ledger

MIB=storage_quota.MIB
FFMPEG=shutil.which("ffmpeg") and shutil.which("ffprobe")
Disk=namedtuple("Disk","total used free")

def sparse(path,size):
    with open(path,"wb") as handle:handle.truncate(size)

class QuotaUnitTests(unittest.TestCase):
    def test_usage_counts_regular_files_and_never_follows_links(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as outside:
            root=Path(d);(root/"a").mkdir();sparse(root/"a"/"one.bin",3*MIB);sparse(root/"two.bin",MIB)
            sparse(Path(outside)/"big.bin",50*MIB)
            os.symlink(Path(outside)/"big.bin",root/"link.bin");os.symlink(outside,root/"linkdir")
            self.assertEqual(storage_quota.used(root),4*MIB)

    def test_remaining_is_the_tighter_of_quota_and_free_space(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);sparse(root/"x.bin",10*MIB)
            with patch.dict(os.environ,{"C4PCUT_STORAGE_QUOTA_MB":"64","C4PCUT_STORAGE_MIN_FREE_MB":"100"}):
                with patch.object(shutil,"disk_usage",return_value=Disk(0,0,1000*MIB)):
                    self.assertEqual(storage_quota.remaining(root),54*MIB)
                    storage_quota.require(root,54*MIB)
                    with self.assertRaises(storage_quota.StorageFull):storage_quota.require(root,54*MIB+1)
                    self.assertEqual(storage_quota.output_cap(root),54*MIB)
                with patch.object(shutil,"disk_usage",return_value=Disk(0,0,120*MIB)):
                    self.assertEqual(storage_quota.remaining(root),20*MIB)
                with patch.object(shutil,"disk_usage",return_value=Disk(0,0,90*MIB)):
                    self.assertEqual(storage_quota.remaining(root),0)
                    with self.assertRaises(storage_quota.StorageFull):storage_quota.output_cap(root)
                    with self.assertRaises(storage_quota.StorageFull):storage_quota.require(root,1)
            with self.assertRaises(storage_quota.StorageFull):storage_quota.require(root,-1)

    def test_configuration_and_request_classification(self):
        with patch.dict(os.environ,{},clear=False):
            os.environ.pop("C4PCUT_STORAGE_QUOTA_MB",None);os.environ.pop("C4PCUT_STORAGE_MIN_FREE_MB",None)
            self.assertEqual(storage_quota.config(),(8192*MIB,512*MIB))
        for name,value in (("C4PCUT_STORAGE_QUOTA_MB","1"),("C4PCUT_STORAGE_QUOTA_MB","lots"),("C4PCUT_STORAGE_MIN_FREE_MB","-1"),("C4PCUT_STORAGE_QUOTA_MB","99999999")):
            with patch.dict(os.environ,{name:value}):
                with self.assertRaises(ValueError):storage_quota.config()
        self.assertEqual(storage_quota.needed("/api/import",5),5)
        self.assertEqual(storage_quota.needed("/api/pip/import/"+"a"*32,5),5+24*MIB)
        self.assertEqual(storage_quota.needed("/api/render",200),200+storage_quota.RENDER_FLOOR)
        # Reads, edits and every delete stay possible when storage is full.
        for path in ("/api/projects/delete","/api/library/audio/delete","/api/media/remove","/api/projects/list","/api/render/status","/api/render/cancel","/api/projects/save","/api/importer"):
            self.assertIsNone(storage_quota.needed(path,10),path)

@unittest.skipUnless(FFMPEG,"FFmpeg required")
class QuotaEndpointTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory();self.root=Path(self.dir.name)
        self.clip=self.root.parent/(self.root.name+"-clip.mp4")
        engine.run(["ffmpeg","-nostdin","-v","error","-y","-f","lavfi","-i","testsrc2=s=160x120:r=30:d=2","-f","lavfi","-i","sine=frequency=440:duration=2","-c:v","libx264","-c:a","aac","-pix_fmt","yuv420p",str(self.clip)])
        self.httpd=ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
        self.httpd.storage=self.dir.name;self.httpd.persistent=False;self.httpd.ledger=Ledger(self.root,None)
        self.thread=threading.Thread(target=self.httpd.serve_forever,daemon=True);self.thread.start()
        self.env=patch.dict(os.environ,{"C4PCUT_STORAGE_QUOTA_MB":"64","C4PCUT_STORAGE_MIN_FREE_MB":"0"});self.env.start()

    def tearDown(self):
        self.env.stop();self.httpd.shutdown();self.httpd.server_close();self.thread.join(timeout=5)
        server.JOBS.clear();self.clip.unlink(missing_ok=True);self.dir.cleanup()

    def post(self,path,body,kind="application/json"):
        data=body if isinstance(body,bytes) else json.dumps(body).encode()
        conn=http.client.HTTPConnection("127.0.0.1",self.httpd.server_port,timeout=60)
        try:
            conn.request("POST",path,data,{"Host":server.HOST,"X-C4PCUT-Token":server.TOKEN,"Content-Type":kind})
            response=conn.getresponse();return response.status,json.loads(response.read() or b"{}")
        finally:conn.close()

    def projects(self):
        return [p for p in self.root.iterdir() if p.is_dir()]

    def test_import_and_render_are_refused_when_full_and_work_again_after_freeing_space(self):
        media=self.clip.read_bytes()
        filler=self.root/"filler.bin";sparse(filler,64*MIB-len(media)+1)
        status,data=self.post("/api/import",media,"application/octet-stream")
        self.assertEqual(status,507,data);self.assertIn("Storage quota",data["error"]);self.assertEqual(self.projects(),[])
        filler.unlink()
        status,data=self.post("/api/import",media,"application/octet-stream")
        self.assertEqual(status,200,data);ident=data["id"]
        self.assertEqual(self.post("/api/analyze",{"id":ident})[0],200)
        sparse(filler,64*MIB-storage_quota.used(self.root)-MIB)   # 1 MiB left: below the render floor
        status,data=self.post("/api/render",{"id":ident,"clips":[0],"quality":"compact"})
        self.assertEqual(status,507,data)
        self.assertFalse((self.root/ident/"export.mp4").exists())
        # Reads and deletes still work when full.
        self.assertEqual(self.post("/api/projects/list",{})[0],200)
        filler.unlink()
        status,data=self.post("/api/render",{"id":ident,"clips":[0],"quality":"compact"})
        self.assertEqual(status,202,data)
        for _ in range(400):
            state=self.post("/api/render/status",{"render_id":data["render_id"]})[1]
            if state["status"] in ("completed","failed","cancelled"):break
            threading.Event().wait(.05)
        self.assertEqual(state["status"],"completed",state)
        self.assertTrue((self.root/ident/"export.mp4").is_file())

    def test_render_output_is_capped_by_the_room_left_when_the_job_starts(self):
        out=self.root/"out.mp4"
        with self.assertRaises(subprocess.CalledProcessError):
            engine.render(self.clip,out,engine.segments(2,[]),True,quality="high",max_output_bytes=4096,cancel=threading.Event(),progress=lambda value:None)
        self.assertLessEqual(out.stat().st_size if out.exists() else 0,4096)
        engine.render(self.clip,out,engine.segments(2,[]),True,max_output_bytes=8*MIB,cancel=threading.Event(),progress=lambda value:None)
        self.assertGreater(out.stat().st_size,4096)

if __name__=="__main__":unittest.main()
