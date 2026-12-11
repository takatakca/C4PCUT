import http.server
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine
import sandbox

FFMPEG=shutil.which("ffmpeg") and shutil.which("ffprobe")

class Hits(http.server.BaseHTTPRequestHandler):
    count=0
    def do_GET(self):
        type(self).count+=1
        self.send_response(404);self.end_headers()
    def log_message(self,*args):pass

class SandboxTests(unittest.TestCase):
    def test_whitelists_cover_every_input_once(self):
        args=sandbox.whitelist(["ffmpeg","-y","-i","a.mp4","-f","lavfi","-i","color=red","-protocol_whitelist","file,pipe","-f","mov","-i","b.mov","out.mp4"])
        self.assertEqual(args.count("-protocol_whitelist"),3);self.assertEqual(args.count("-format_whitelist"),3)
        self.assertEqual(args[2:7],["-protocol_whitelist","file,pipe","-format_whitelist",sandbox.FORMATS,"-i"])
        self.assertEqual(sandbox.whitelist(args),args)
        probe=sandbox.whitelist(["ffprobe","-v","error","x.mp4"])
        self.assertEqual(probe[:5],["ffprobe","-protocol_whitelist","file,pipe","-format_whitelist",sandbox.FORMATS])
        self.assertEqual(sandbox.whitelist(probe),probe)
        for manifest in ("dash","hls","concat","sdp","rtsp","applehttp"):self.assertNotIn(manifest,sandbox.FORMATS.split(","))

    def test_only_media_tools_are_wrapped_and_environment_is_minimal(self):
        self.assertEqual(sandbox.wrap([sys.executable,"x.py"],5),([sys.executable,"x.py"],{}))
        with patch.dict(os.environ,{"C4PCUT_OWNER_PASSWORD":"secret","C4PCUT_RENDER_NETNS":"off"}):
            argv,options=sandbox.wrap(["ffmpeg","-i","a"],5)
        self.assertEqual(argv[0],"ffmpeg")
        self.assertNotIn("C4PCUT_OWNER_PASSWORD",options["env"]);self.assertIn("PATH",options["env"])
        self.assertEqual(options["env"]["HOME"],"/nonexistent")
        self.assertIs(options["stdin"],subprocess.DEVNULL);self.assertTrue(callable(options["preexec_fn"]))

    def test_configuration_is_validated_and_required_mode_fails_closed(self):
        for name,value in (("C4PCUT_RENDER_MAX_FILE_MB","0"),("C4PCUT_RENDER_MAX_FILE_MB","abc"),("C4PCUT_RENDER_MEMORY_MB","1")):
            with patch.dict(os.environ,{name:value}):
                with self.assertRaises(ValueError):sandbox.limits(5)
        with patch.dict(os.environ,{"C4PCUT_RENDER_NETNS":"maybe"}):
            with self.assertRaises(ValueError):sandbox.network_isolated()
        with patch.object(sandbox,"_netns_available",return_value=False):
            with patch.dict(os.environ,{"C4PCUT_RENDER_NETNS":"required"}):
                with self.assertRaises(RuntimeError):sandbox.wrap(["ffmpeg","-i","a"],5)
                self.assertFalse(sandbox.status()["network_namespace"])
            with patch.dict(os.environ,{"C4PCUT_RENDER_NETNS":"auto"}):
                self.assertEqual(sandbox.wrap(["ffmpeg","-i","a"],5)[0][0],"ffmpeg")
        with patch.object(sandbox,"_netns_available",return_value=True):
            with patch.dict(os.environ,{"C4PCUT_RENDER_NETNS":"auto"}):
                self.assertEqual(sandbox.wrap(["ffmpeg","-i","a"],5)[0][:5],sandbox.NETNS)
            with patch.dict(os.environ,{"C4PCUT_RENDER_NETNS":"off"}):
                self.assertEqual(sandbox.wrap(["ffmpeg","-i","a"],5)[0][0],"ffmpeg")

    @unittest.skipUnless(FFMPEG,"FFmpeg required")
    def test_crafted_manifest_cannot_make_ffmpeg_open_a_network_url(self):
        Hits.count=0
        httpd=http.server.ThreadingHTTPServer(("127.0.0.1",0),Hits)
        thread=threading.Thread(target=httpd.serve_forever,daemon=True);thread.start()
        direct={k:v for k,v in os.environ.items() if k.lower() not in ("http_proxy","https_proxy","all_proxy")}
        try:
            with tempfile.TemporaryDirectory() as d:
                manifest=Path(d)/"source.media"
                manifest.write_text('<?xml version="1.0"?>\n<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="static" mediaPresentationDuration="PT2S" minBufferTime="PT1S" profiles="urn:mpeg:dash:profile:isoff-on-demand:2011">'
                    f'<Period><AdaptationSet mimeType="video/mp4"><Representation id="1" bandwidth="1000" codecs="avc1.64001f" width="16" height="16"><BaseURL>http://127.0.0.1:{httpd.server_port}/x.mp4</BaseURL><SegmentBase indexRange="0-1"/></Representation></AdaptationSet></Period></MPD>\n')
                # Control: an unconfined ffprobe fetches the URL, even with only the protocol whitelist.
                subprocess.run(["ffprobe","-v","error","-protocol_whitelist","file,pipe","-show_format",str(manifest)],capture_output=True,timeout=20,env=direct)
                if not Hits.count:self.skipTest("This FFmpeg build does not fetch DASH manifests")
                Hits.count=0
                with patch.dict(os.environ,{"C4PCUT_RENDER_NETNS":"off"}):  # the demuxer whitelist alone must hold
                    with self.assertRaises(subprocess.CalledProcessError):engine.probe(manifest)
                    with self.assertRaises(subprocess.CalledProcessError):
                        engine.run(["ffmpeg","-nostdin","-v","error","-y","-i",str(manifest),"-frames:v","1",str(Path(d)/"out.png")],20)
                    with self.assertRaises(subprocess.CalledProcessError):
                        engine.run_render(["ffmpeg","-nostdin","-v","error","-y","-i",str(manifest),"-t","1",str(Path(d)/"out.mp4")],1,threading.Event(),lambda value:None,timeout=20)
                    import music
                    with self.assertRaises(subprocess.CalledProcessError):music.analyze(manifest,2)
                self.assertEqual(Hits.count,0)
        finally:
            httpd.shutdown();httpd.server_close();thread.join(timeout=5)

    @unittest.skipUnless(FFMPEG,"FFmpeg required")
    def test_output_size_limit_stops_a_runaway_encode(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"big.nut"
            command=["ffmpeg","-nostdin","-v","error","-y","-f","lavfi","-i","testsrc2=s=640x480:r=30:d=20","-c:v","rawvideo","-pix_fmt","yuv420p",str(out)]
            with patch.dict(os.environ,{"C4PCUT_RENDER_MAX_FILE_MB":"1"}):
                with self.assertRaises(subprocess.CalledProcessError):engine.run(command,60)
            self.assertLessEqual(out.stat().st_size,1024*1024)
            small=Path(d)/"small.png"
            engine.run(["ffmpeg","-nostdin","-v","error","-y","-f","lavfi","-i","color=red:s=16x16","-frames:v","1",str(small)],30)
            self.assertTrue(small.is_file())

    @unittest.skipUnless(FFMPEG and sandbox._netns_available(),"Unprivileged network namespaces unavailable")
    def test_network_namespace_blocks_loopback_and_still_renders(self):
        Hits.count=0
        httpd=http.server.ThreadingHTTPServer(("127.0.0.1",0),Hits)
        thread=threading.Thread(target=httpd.serve_forever,daemon=True);thread.start()
        probe=f"import socket;socket.create_connection(('127.0.0.1',{httpd.server_port}),2).close()"
        try:
            self.assertEqual(subprocess.run([sys.executable,"-c",probe],capture_output=True,timeout=10).returncode,0)
            self.assertNotEqual(subprocess.run(sandbox.NETNS+[sys.executable,"-c",probe],capture_output=True,timeout=10).returncode,0)
            with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"C4PCUT_RENDER_NETNS":"required"}):
                self.assertTrue(sandbox.status()["network_namespace"])
                src=Path(d)/"s.mp4";out=Path(d)/"o.mp4"
                engine.run(["ffmpeg","-nostdin","-v","error","-y","-f","lavfi","-i","testsrc2=s=160x120:r=30:d=2","-f","lavfi","-i","sine=frequency=440:duration=2","-c:v","libx264","-c:a","aac","-pix_fmt","yuv420p",str(src)])
                engine.render(src,out,engine.segments(2,[1]),True,transition={"mode":"dissolve","seconds":.4},cancel=threading.Event(),progress=lambda value:None)
                self.assertAlmostEqual(engine.probe(out)["duration"],2,delta=.1)
                self.assertEqual(out.stat().st_uid,os.getuid())
        finally:
            httpd.shutdown();httpd.server_close();thread.join(timeout=5)

if __name__=="__main__":unittest.main()

class ImportEndpointTests(unittest.TestCase):
    @unittest.skipUnless(FFMPEG,"FFmpeg required")
    def test_uploaded_manifest_is_rejected_without_any_outbound_request(self):
        import http.client,json
        from http.server import ThreadingHTTPServer
        import server
        from usage import Ledger
        Hits.count=0
        target=http.server.ThreadingHTTPServer(("127.0.0.1",0),Hits)
        threading.Thread(target=target.serve_forever,daemon=True).start()
        body=('<?xml version="1.0"?>\n<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="static" mediaPresentationDuration="PT2S" minBufferTime="PT1S" profiles="urn:mpeg:dash:profile:isoff-on-demand:2011">'
              f'<Period><AdaptationSet mimeType="video/mp4"><Representation id="1" bandwidth="1000" codecs="avc1.64001f" width="16" height="16"><BaseURL>http://127.0.0.1:{target.server_port}/x.mp4</BaseURL><SegmentBase indexRange="0-1"/></Representation></AdaptationSet></Period></MPD>\n').encode()
        with tempfile.TemporaryDirectory() as d:
            httpd=ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
            httpd.storage=d;httpd.persistent=False;httpd.ledger=Ledger(Path(d),None)
            thread=threading.Thread(target=httpd.serve_forever,daemon=True);thread.start()
            try:
                with patch.dict(os.environ,{"C4PCUT_RENDER_NETNS":"off"}):
                    conn=http.client.HTTPConnection("127.0.0.1",httpd.server_port,timeout=30)
                    conn.request("POST","/api/import",body,{"Host":server.HOST,"X-C4PCUT-Token":server.TOKEN,"Content-Type":"application/octet-stream"})
                    response=conn.getresponse();data=response.read();conn.close()
                self.assertIn(response.status,(400,500),data)  # generic failure, no detail leaked
                self.assertNotIn(b"127.0.0.1",data)
                self.assertEqual(Hits.count,0)
                self.assertEqual([p for p in Path(d).iterdir() if p.is_dir()],[])
            finally:
                httpd.shutdown();httpd.server_close();thread.join(timeout=5);target.shutdown();target.server_close()
