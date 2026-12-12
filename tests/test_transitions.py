import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import engine
import projects
import transitions

class TransitionTests(unittest.TestCase):
    def test_validation_and_short_boundaries(self):
        clips=engine.segments(2,[.4])
        s=transitions.validate({"mode":"dip_white","seconds":2})
        self.assertAlmostEqual(transitions.halves(clips,s)[0],.4/3)
        self.assertEqual(transitions.filter_for(0,clips[0],transitions.halves(clips,s),s).count("fade="),1)
        self.assertEqual(transitions.validate(None)["mode"],"cut")
        for bad in ({"mode":"custom","seconds":.5},{"mode":"dip_black","seconds":True},{"mode":"dip_white","seconds":3}):
            with self.assertRaises(ValueError):transitions.validate(bad)
    def test_project_state(self):
        clips=engine.segments(2,[1]);meta={"duration":2}
        s={"mode":"dip_white","seconds":.6}
        self.assertEqual(projects.validate_state({"name":"x","selected":[0,1],"transition":s},clips,meta,False)["transition"],s)
        self.assertEqual(projects.validate_state({"name":"old"},clips,meta,False)["transition"]["mode"],"cut")
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_real_white_and_black_dips_preserve_duration_and_audio(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"source.mp4"
            engine.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=red:s=160x120:r=30:d=2","-f","lavfi","-i","sine=frequency=440:duration=2","-c:v","libx264","-c:a","aac","-shortest","-pix_fmt","yuv420p",str(src)])
            clips=engine.segments(2,[1])
            for mode in ("dip_white","dip_black"):
                out=Path(d)/(mode+".mp4")
                engine.render(src,out,clips,True,transition={"mode":mode,"seconds":.6})
                meta=engine.probe(out)
                self.assertAlmostEqual(meta["duration"],2,delta=.15)
                self.assertTrue(meta["audio"])
                def pixel(at):
                    return subprocess.run(["ffmpeg","-v","error","-ss",str(at),"-i",str(out),"-frames:v","1","-vf","scale=1:1","-f","rawvideo","-pix_fmt","rgb24","-"],check=True,capture_output=True).stdout
                self.assertGreater(pixel(.3)[0],180)
                if mode=="dip_white":self.assertGreater(min(pixel(1.0)),190)
                else:self.assertLess(max(pixel(1.0)),40)
                self.assertGreater(pixel(1.7)[0],180)

class CrossDissolveTests(unittest.TestCase):
    def test_handles_limit_and_disable_boundaries(self):
        s=transitions.validate({"mode":"dissolve","seconds":.6})
        clips=[{"start":.5,"end":1.5},{"start":2.5,"end":4},{"start":0,"end":1}]
        first,second=transitions.halves(clips,s,4)
        self.assertAlmostEqual(first,.3)
        self.assertEqual(second,0)  # no footage after the source end, none before its start
        self.assertAlmostEqual(transitions.halves([{"start":.1,"end":1.5},{"start":.1,"end":1.5}],s,4)[0],.1)
        self.assertEqual(transitions.halves([{"start":0,"end":1},{"start":.02,"end":1}],s,4),[0])
        self.assertEqual(transitions.filter_for(0,clips[0],[.3,0],s),"")
        with self.assertRaises(ValueError):transitions.halves(clips,s)
        clips=engine.segments(2,[1]);meta={"duration":2}
        self.assertEqual(projects.validate_state({"name":"x","selected":[0,1],"transition":s},clips,meta,False)["transition"],s)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_real_dissolve_blends_scenes_and_preserves_duration_and_audio(self):
        import titles
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"source.mp4"
            engine.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=red:s=160x120:r=30:d=2","-f","lavfi","-i","color=blue:s=160x120:r=30:d=2","-f","lavfi","-i","sine=frequency=440:duration=4",
                        "-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v]","-map","[v]","-map","2:a","-c:v","libx264","-c:a","aac","-pix_fmt","yuv420p",str(src)])
            def pixel(path,at):
                return subprocess.run(["ffmpeg","-v","error","-ss",str(at),"-i",str(path),"-frames:v","1","-vf","scale=1:1","-f","rawvideo","-pix_fmt","rgb24","-"],check=True,capture_output=True).stdout
            def frames(path):
                return int(subprocess.run(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=nb_read_frames","-of","csv=p=0",str(path)],check=True,capture_output=True,text=True).stdout.strip())
            clips=[{"id":0,"start":.5,"end":1.5},{"id":1,"start":2.5,"end":3.5}]
            cut=Path(d)/"cut.mp4";out=Path(d)/"dissolve.mp4"
            engine.render(src,cut,clips,True)
            engine.render(src,out,clips,True,transition={"mode":"dissolve","seconds":.6})
            meta=engine.probe(out)
            self.assertAlmostEqual(meta["duration"],2,delta=.1)
            self.assertAlmostEqual(meta["duration"],engine.probe(cut)["duration"],delta=.08)
            self.assertEqual(frames(out),60)
            self.assertTrue(meta["audio"]);self.assertEqual((meta["width"],meta["height"]),(160,120))
            r,g,b=pixel(out,.4);self.assertGreater(r,180);self.assertLess(b,60)       # before: outgoing scene only
            r,g,b=pixel(out,1.0);self.assertTrue(70<r<190 and 70<b<190,(r,g,b))      # midpoint: both scenes visible
            r,g,b=pixel(out,.85);self.assertGreater(r,b)                              # ramp starts on the outgoing side
            r,g,b=pixel(out,1.15);self.assertGreater(b,r)
            r,g,b=pixel(out,1.6);self.assertGreater(b,180);self.assertLess(r,60)      # after: incoming scene only
            r,g,b=pixel(cut,1.1);self.assertGreater(b,180);self.assertLess(r,60)      # a hard cut has no blend
            # Mixed chain: a dissolve, then a boundary without handles that must stay a hard cut.
            mixed=Path(d)/"mixed.mp4"
            three=clips[:1]+[{"id":1,"start":2.5,"end":4},{"id":2,"start":0,"end":1,"effect":"zoom"}]
            title=titles.to_ass(titles.validate([{"start":0,"end":1,"text":"MIX","position":"center","style":"classic"}],3.5))
            engine.render(src,mixed,three,True,transition={"mode":"dissolve","seconds":.6},preset="square",framing="crop",title_ass=title)
            meta=engine.probe(mixed)
            self.assertAlmostEqual(meta["duration"],3.5,delta=.1);self.assertEqual((meta["width"],meta["height"]),(720,720));self.assertTrue(meta["audio"])
            r,g,b=pixel(mixed,2.4);self.assertGreater(b,180);self.assertLess(r,60)
            r,g,b=pixel(mixed,2.65);self.assertGreater(r,180);self.assertLess(b,60)
