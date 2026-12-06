import subprocess
import shutil
import tempfile
import unittest
from pathlib import Path
import engine

class EngineTests(unittest.TestCase):
    def test_segments(self):
        self.assertEqual(engine.segments(4, [0.1, 2, 2.1, 3.9]), [{"id":0,"start":0.0,"end":2},{"id":1,"start":2,"end":4}])
    def test_selection(self):
        clips = engine.segments(4, [2])
        self.assertEqual(engine.validate_selection([1], clips), [clips[1]])
        for ids in ([], [0,0], [True], [-1], [2], "0"):
            with self.assertRaises(ValueError):
                engine.validate_selection(ids, clips)
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_render_synthetic_media(self):
        with tempfile.TemporaryDirectory() as d:
            src, out = Path(d)/"input.mp4", Path(d)/"output.mp4"
            engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","color=red:s=160x120:r=25:d=2","-f","lavfi","-i","color=blue:s=160x120:r=25:d=2","-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v]","-map","[v]","-c:v","libx264","-pix_fmt","yuv420p",str(src)])
            info = engine.probe(src)
            clips = engine.analyze(src, info)
            self.assertEqual(len(clips), 2)
            engine.render(src, out, clips[1:], False)
            self.assertAlmostEqual(engine.probe(out)["duration"], 2, delta=.2)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_render_two_output_timeline_audio_tracks_without_source_audio(self):
        import wave
        import array
        import math
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"silent.mp4";out=root/"mixed.mp4"
            engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","color=black:s=160x120:r=25:d=2","-c:v","libx264","-pix_fmt","yuv420p",str(src)])
            paths=[]
            for freq in (440,880):
                path=root/f"{freq}.wav";rate=48000
                with wave.open(str(path),"wb") as w:
                    w.setnchannels(2);w.setsampwidth(2);w.setframerate(rate)
                    samples=array.array("h")
                    for i in range(rate):
                        value=int(5000*math.sin(2*math.pi*freq*i/rate));samples.extend((value,value))
                    w.writeframes(samples.tobytes())
                paths.append(path)
            tracks=[{"path":paths[0],"start":0,"source_in":0,"duration":1,"gain":.7,"muted":False},{"path":paths[1],"start":.5,"source_in":0,"duration":1,"gain":.7,"muted":False}]
            engine.render(src,out,engine.segments(2,[]),False,audio_tracks=tracks)
            info=engine.probe(out);self.assertTrue(info["audio"]);self.assertAlmostEqual(info["duration"],2,delta=.2)
            raw=subprocess.run(["ffmpeg","-v","error","-i",str(out),"-map","0:a:0","-ac","1","-ar","8000","-f","s16le","-"],check=True,capture_output=True).stdout
            samples=array.array("h");samples.frombytes(raw)
            def correlation(freq,start,end):
                window=samples[int(start*8000):min(len(samples),int(end*8000))]
                return abs(sum(v*math.sin(2*math.pi*freq*i/8000) for i,v in enumerate(window)))/max(1,len(window))
            self.assertGreater(correlation(440,.2,.4),100);self.assertGreater(correlation(440,.7,.9),100)
            self.assertGreater(correlation(880,.7,.9),100);self.assertGreater(correlation(880,1.2,1.4),100)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_simultaneous_video_overlay_timing_and_position(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"base.mp4";overlay=root/"overlay.mp4";out=root/"composite.mp4"
            engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","color=blue:s=320x240:r=25:d=2","-c:v","libx264","-pix_fmt","yuv420p",str(src)])
            engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","color=red:s=64x64:r=25:d=1","-an","-c:v","libx264","-pix_fmt","yuv420p",str(overlay)])
            tracks=[{"path":overlay,"start":.5,"source_in":0,"duration":1,"position":"top_left","size":30,"hidden":False}]
            engine.render(src,out,engine.segments(2,[]),False,video_tracks=tracks)
            self.assertGreater(engine.probe(out)["width"],0)
            def pixel(time,x,y):
                raw=subprocess.run(["ffmpeg","-v","error","-ss",str(time),"-i",str(out),"-frames:v","1","-vf",f"crop=1:1:{x}:{y},format=rgb24","-f","rawvideo","-"],check=True,capture_output=True).stdout
                return tuple(raw[:3])
            before=pixel(.25,30,30);during=pixel(.75,30,30);center=pixel(.75,160,120);after=pixel(1.7,30,30)
            self.assertGreater(before[2],before[0]);self.assertGreater(during[0],during[2]);self.assertGreater(center[2],center[0]);self.assertGreater(after[2],after[0])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_video_overlays_stack_with_logo_pip_audio_tracks_and_titles(self):
        import titles
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"base.mp4";out=root/"stack.mp4"
            engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","color=blue:s=320x240:r=25:d=2","-f","lavfi","-i","sine=frequency=440:duration=2","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-shortest",str(src)])
            def clip(name,color):
                path=root/name
                engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i",f"color={color}:s=64x64:r=25:d=2","-an","-c:v","libx264","-pix_fmt","yuv420p",str(path)]);return path
            logo=root/"logo.png";engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","color=lime:s=64x64","-frames:v","1",str(logo)])
            wav=root/"track.wav";engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","sine=frequency=880:duration=2","-ac","2","-ar","48000",str(wav)])
            pip=clip("pip.mp4","yellow");red=clip("red.mp4","red");white=clip("white.mp4","white")
            pip_settings={"enabled":True,"position":"bottom_left","size":30,"start":0,"source_in":0,"length":2}
            audio=[{"path":wav,"start":0,"source_in":0,"duration":2,"gain":1,"muted":False}]
            videos=[{"path":red,"start":0,"source_in":0,"duration":2,"position":"top_left","size":30,"hidden":False},
                    {"path":white,"start":0,"source_in":0,"duration":2,"position":"bottom_right","size":30,"hidden":False}]
            title=titles.to_ass(titles.validate([{"start":0,"end":2,"text":"STACK","position":"center","style":"classic"}],2))
            engine.render(src,out,engine.segments(2,[]),True,title_ass=title,logo_path=logo,logo_position="top_right",
                          pip_path=pip,pip_settings=pip_settings,audio_tracks=audio,video_tracks=videos)
            info=engine.probe(out);self.assertEqual((info["width"],info["height"]),(320,240));self.assertTrue(info["audio"])
            def pixel(x,y):
                raw=subprocess.run(["ffmpeg","-v","error","-ss","1","-i",str(out),"-frames:v","1","-vf",f"crop=1:1:{x}:{y},format=rgb24","-f","rawvideo","-"],check=True,capture_output=True).stdout
                return tuple(raw[:3])
            r,g,b=pixel(30,30);self.assertGreater(r,150);self.assertLess(g,100)          # red overlay
            r,g,b=pixel(290,210);self.assertTrue(min(r,g,b)>180)                          # white overlay
            r,g,b=pixel(290,30);self.assertGreater(g,150);self.assertLess(r,100)          # lime logo
            r,g,b=pixel(30,210);self.assertGreater(r,150);self.assertGreater(g,150);self.assertLess(b,100)  # yellow PiP

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_visuals_with_real_audio(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d)/"input.mp4"
            engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","color=red:s=160x120:r=25:d=2","-f","lavfi","-i","sine=frequency=440:sample_rate=8000:duration=2","-c:v","libx264","-c:a","aac","-shortest",str(src)])
            info = engine.probe(src)
            clips = engine.segments(info["duration"], [1])
            data = engine.build_visuals(src, Path(d)/"visuals", clips, info)
            self.assertEqual(len(data), 2)
            for item in data:
                self.assertGreater(max(item["peaks"]), 0)
                self.assertTrue(all(0 <= p <= 1 for p in item["peaks"]))
                self.assertTrue((Path(d)/"visuals"/f"{item['id']}.jpg").read_bytes().startswith(b"\xff\xd8"))

    def test_edit_validation(self):
        clips = engine.segments(4, [2])
        edits = {"1": {"start": 2.25, "end": 3.75, "effect": "mono"}}
        self.assertEqual(engine.validate_edits([1], clips, edits)[0], {"id":1,"start":2.25,"end":3.75,"effect":"mono"})
        for invalid in ({"1":{"start":1}}, {"1":{"end":5}}, {"1":{"effect":"movie=/etc/passwd"}}, {"1":{"start":True}}, {"1":{"start":float("nan")}}, {"2":{}}, {"1":{"start":3,"end":3.01}}):
            with self.assertRaises(ValueError):
                engine.validate_edits([1], clips, invalid)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_render_trim_and_effect(self):
        with tempfile.TemporaryDirectory() as d:
            src,out=Path(d)/"source.mp4",Path(d)/"output.mp4"
            engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","color=red:s=160x120:r=25:d=2","-f","lavfi","-i","sine=frequency=440:duration=2","-c:v","libx264","-c:a","aac","-shortest",str(src)])
            info=engine.probe(src)
            clips=engine.validate_edits([0],engine.segments(info["duration"],[]),{"0":{"start":.5,"end":1.5,"effect":"mono"}})
            engine.render(src,out,clips,True)
            self.assertAlmostEqual(engine.probe(out)["duration"],1,delta=.15)
            pixel=subprocess.run(["ffmpeg","-v","error","-i",str(out),"-frames:v","1","-vf","scale=1:1","-f","rawvideo","-pix_fmt","rgb24","-"],check=True,capture_output=True).stdout
            self.assertEqual(len(pixel),3)
            self.assertLessEqual(max(pixel)-min(pixel),4)

    def test_explicit_scene_order(self):
        clips=engine.segments(4,[2])
        self.assertEqual(engine.validate_edits([1,0],clips,{}),clips)
        self.assertEqual(engine.validate_edits([0,1],clips,{},[1,0]),list(reversed(clips)))
        for order in ([0],[1,1],[0,2],[True,0],"1,0"):
            with self.assertRaises(ValueError):engine.validate_edits([0,1],clips,{},order)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_reversed_export_pixels_and_captions(self):
        import captions
        with tempfile.TemporaryDirectory() as d:
            src,out=Path(d)/"source.mp4",Path(d)/"output.mp4"
            engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","color=red:s=160x120:r=25:d=2","-f","lavfi","-i","color=blue:s=160x120:r=25:d=2","-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v]","-map","[v]","-c:v","libx264","-pix_fmt","yuv420p",str(src)])
            clips=engine.validate_edits([0,1],engine.segments(4,[2]),{},[1,0])
            engine.render(src,out,clips,False)
            def pixel(t):
                return subprocess.run(["ffmpeg","-v","error","-ss",str(t),"-i",str(out),"-frames:v","1","-vf","scale=1:1","-f","rawvideo","-pix_fmt","rgb24","-"],check=True,capture_output=True).stdout
            self.assertGreater(pixel(.5)[2],200)
            self.assertGreater(pixel(2.5)[0],200)
            mapped=captions.remap([{"start":0,"end":2,"text":"red"},{"start":2,"end":4,"text":"blue"}],clips)
            self.assertEqual([c["text"] for c in mapped],["blue","red"])
            self.assertEqual([c["start"] for c in mapped],[0,2])

    def test_dynamic_effect_validation(self):
        clips=engine.segments(4,[2])
        self.assertEqual(engine.validate_edits([0],clips,{"0":{"effect":"zoom"}})[0]["effect"],"zoom")
        self.assertIn("fade=t=out",engine.effect_filter("fade",.3))
        with self.assertRaises(ValueError):
            engine.effect_filter("zoom",2)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_cinematic_render(self):
        with tempfile.TemporaryDirectory() as d:
            src,out=Path(d)/"source.mp4",Path(d)/"output.mp4"
            engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","testsrc2=s=160x120:r=25:d=4","-c:v","libx264","-pix_fmt","yuv420p",str(src)])
            clips=[{"start":0,"end":2,"effect":"zoom"},{"start":2,"end":4,"effect":"fade"}]
            engine.render(src,out,clips,False)
            info=engine.probe(out)
            self.assertEqual((info["width"],info["height"]),(160,120))
            self.assertAlmostEqual(info["duration"],4,delta=.15)
            pixel=subprocess.run(["ffmpeg","-v","error","-ss","2","-i",str(out),"-frames:v","1","-vf","scale=1:1","-f","rawvideo","-pix_fmt","rgb24","-"],check=True,capture_output=True).stdout
            self.assertEqual(len(pixel),3)
            self.assertLess(max(pixel),30)

if __name__ == "__main__":
    unittest.main()
