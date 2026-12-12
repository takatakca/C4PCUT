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

class PerCutTransitionTests(unittest.TestCase):
    def test_validation_and_per_boundary_resolution(self):
        s=transitions.validate({"mode":"cut","seconds":.5,"cuts":{"2":{"mode":"dip_white","seconds":.4},"0":{"mode":"dissolve","seconds":.6}}})
        self.assertEqual(list(s["cuts"]),["0","2"])
        self.assertNotIn("cuts",transitions.validate({"mode":"cut","seconds":.5,"cuts":{}}))
        for bad in ({"-1":{"mode":"cut","seconds":.5}},{"01":{"mode":"cut","seconds":.5}},{"a":{"mode":"cut","seconds":.5}},{"1":{"mode":"wipe","seconds":.5}},
                    {"1":{"mode":"cut","seconds":9}},{"1":{"mode":"cut","seconds":.5,"cuts":{}}},{"1":None},[],"x",{str(i):{"mode":"cut","seconds":.5} for i in range(transitions.MAX_CUTS+1)}):
            with self.assertRaises(ValueError,msg=bad):transitions.validate({"mode":"cut","seconds":.5,"cuts":bad})
        with self.assertRaises(ValueError):transitions.validate({"mode":"cut","seconds":.5,"extra":1})
        clips=[{"id":2,"start":2.5,"end":3.5},{"id":0,"start":.5,"end":1.5},{"id":1,"start":1.5,"end":2.5}]
        per=transitions.per_boundary(clips,s)
        self.assertEqual([p["mode"] for p in per],["dip_white","dissolve"])  # keyed by the outgoing scene, follows reordering
        self.assertTrue(transitions.needs_source(clips,s))
        with self.assertRaises(ValueError):transitions.halves(clips,s)
        halves=transitions.halves(clips,s,4)
        self.assertAlmostEqual(halves[0],.2);self.assertAlmostEqual(halves[1],.3)
        self.assertEqual(transitions.dissolves(clips,halves,s),[False,True])
        self.assertIn("fade=t=out:st=0.800000:d=0.200000:color=white",transitions.filter_for(0,clips[0],halves,s,clips))
        self.assertEqual(transitions.filter_for(2,clips[2],halves,s,clips),"")
        # A dip-out after a dissolve handle is delayed by that handle.
        mixed=transitions.validate({"mode":"dip_black","seconds":.4,"cuts":{"2":{"mode":"dissolve","seconds":.6}}})
        halves=transitions.halves(clips,mixed,4)
        self.assertIn("fade=t=out:st=1.100000",transitions.filter_for(1,clips[1],halves,mixed,clips,.3))
        self.assertFalse(transitions.needs_source(clips[1:],mixed))
        segs=engine.segments(3,[1,2]);meta={"duration":3}
        state=projects.validate_state({"name":"x","selected":[0,1,2],"transition":s},segs,meta,False)
        self.assertEqual(state["transition"],s)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_real_render_mixes_dissolve_dip_and_cut_per_boundary(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"source.mp4"
            engine.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=red:s=160x120:r=30:d=2","-f","lavfi","-i","color=blue:s=160x120:r=30:d=2","-f","lavfi","-i","color=lime:s=160x120:r=30:d=2","-f","lavfi","-i","sine=frequency=440:duration=6",
                        "-filter_complex","[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]","-map","[v]","-map","3:a","-c:v","libx264","-c:a","aac","-pix_fmt","yuv420p",str(src)])
            def pixel(path,at):
                return tuple(subprocess.run(["ffmpeg","-v","error","-ss",str(at),"-i",str(path),"-frames:v","1","-vf","scale=1:1","-f","rawvideo","-pix_fmt","rgb24","-"],check=True,capture_output=True).stdout[:3])
            clips=[{"id":0,"start":.5,"end":1.5},{"id":1,"start":2.5,"end":3.5},{"id":2,"start":4.5,"end":5.5},{"id":3,"start":1.6,"end":1.9}]
            out=Path(d)/"mixed.mp4"
            setting={"mode":"cut","seconds":.5,"cuts":{"0":{"mode":"dissolve","seconds":.6},"1":{"mode":"dip_white","seconds":.6},"9":{"mode":"dip_black","seconds":2}}}
            engine.render(src,out,clips,True,transition=setting)
            meta=engine.probe(out)
            self.assertAlmostEqual(meta["duration"],3.3,delta=.1);self.assertTrue(meta["audio"])
            frames=int(subprocess.run(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=nb_read_frames","-of","csv=p=0",str(out)],check=True,capture_output=True,text=True).stdout.strip())
            self.assertEqual(frames,99)
            r,g,b=pixel(out,.4);self.assertTrue(r>180 and b<60 and g<60,(r,g,b))
            r,g,b=pixel(out,1.0);self.assertTrue(70<r<190 and 70<b<190 and g<60,(r,g,b))   # dissolve after scene 0
            r,g,b=pixel(out,1.5);self.assertTrue(b>180 and r<60 and g<60,(r,g,b))
            r,g,b=pixel(out,2.0);self.assertTrue(min(r,g,b)>150,(r,g,b))                   # dip to white after scene 1
            r,g,b=pixel(out,2.5);self.assertTrue(g>180 and r<60 and b<60,(r,g,b))
            r,g,b=pixel(out,2.93);self.assertTrue(g>180 and r<60 and b<60,(r,g,b))         # default hard cut after scene 2
            r,g,b=pixel(out,3.1);self.assertTrue(r>180 and g<60 and b<60,(r,g,b))
            # Reordering moves each transition with its outgoing scene.
            swapped=Path(d)/"swapped.mp4"
            engine.render(src,swapped,[clips[1],clips[0],clips[2]],True,transition=setting)
            r,g,b=pixel(swapped,1.0);self.assertTrue(min(r,g,b)>150,(r,g,b))               # scene 1 now first: dip to white
            r,g,b=pixel(swapped,2.0);self.assertTrue(r<190 and g>40 and r>40,(r,g,b))      # scene 0 then dissolves into scene 2

class AudioCrossfadeTests(unittest.TestCase):
    def test_flag_validation(self):
        self.assertNotIn("audio_crossfade",transitions.validate({"mode":"dissolve","seconds":.6,"audio_crossfade":False}))
        self.assertTrue(transitions.validate({"mode":"dissolve","seconds":.6,"audio_crossfade":True})["audio_crossfade"])
        for bad in (1,"yes",None):
            with self.assertRaises(ValueError):transitions.validate({"mode":"dissolve","seconds":.6,"audio_crossfade":bad})

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_real_audio_crossfade_follows_dissolves_only(self):
        import array,math
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"source.mp4"
            # Tone for the first two seconds, silence afterwards.
            engine.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc2=s=160x120:r=30:d=6","-f","lavfi","-i","sine=frequency=440:sample_rate=48000:duration=2","-f","lavfi","-i","anullsrc=r=48000:cl=mono:d=4",
                        "-filter_complex","[1:a][2:a]concat=n=2:v=0:a=1[a]","-map","0:v","-map","[a]","-c:v","libx264","-c:a","aac","-b:a","128k","-pix_fmt","yuv420p",str(src)])
            def rms(path,start,length=.08):
                raw=subprocess.run(["ffmpeg","-v","error","-i",str(path),"-vn","-ac","1","-ar","48000","-f","s16le","-"],check=True,capture_output=True).stdout
                pcm=array.array("h");pcm.frombytes(raw[:len(raw)//2*2])
                part=pcm[int(start*48000):int((start+length)*48000)]
                return math.sqrt(sum(x*x for x in part)/max(1,len(part)))
            clips=[{"id":0,"start":.5,"end":1.5},{"id":1,"start":2.5,"end":3.5},{"id":2,"start":4.5,"end":5.5}]
            plain=Path(d)/"plain.mp4";faded=Path(d)/"faded.mp4"
            setting={"mode":"cut","seconds":.5,"cuts":{"0":{"mode":"dissolve","seconds":.6},"1":{"mode":"dip_black","seconds":.6}}}
            engine.render(src,plain,clips,True,transition=setting)
            engine.render(src,faded,clips,True,transition={**setting,"audio_crossfade":True})
            full=rms(plain,.3)
            self.assertGreater(full,1000)
            self.assertGreater(rms(plain,.9),.8*full)       # hard audio cut: full level right up to the cut
            self.assertLess(rms(plain,1.05),.05*full)       # ...then silence
            self.assertAlmostEqual(rms(faded,.3),full,delta=.15*full)
            before=rms(faded,.9);after=rms(faded,1.05)
            self.assertTrue(.25*full<before<.8*full,(before,full))   # outgoing tone already fading before the cut
            self.assertTrue(.08*full<after<.6*full,(after,full))     # and still audible just after it
            self.assertLess(rms(faded,1.4),.05*full)                 # gone once the crossfade ends
            for path in (plain,faded):
                meta=engine.probe(path);self.assertAlmostEqual(meta["duration"],3,delta=.1)
                streams=subprocess.run(["ffprobe","-v","error","-show_entries","stream=codec_type,duration","-of","csv=p=0",str(path)],check=True,capture_output=True,text=True).stdout.split()
                durations=[float(x.split(",")[1]) for x in streams]
                self.assertLess(abs(durations[0]-durations[1]),.08,streams)
            # No dissolve in the edit: the flag changes nothing.
            only=Path(d)/"dip.mp4"
            engine.render(src,only,clips,True,transition={"mode":"dip_black","seconds":.6,"audio_crossfade":True})
            self.assertGreater(rms(only,.9),.8*full);self.assertLess(rms(only,1.05),.05*full)
