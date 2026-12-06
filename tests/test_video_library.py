import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import engine
import projects
import video_library

class VideoLibraryTests(unittest.TestCase):
    def test_real_clips_archive_activate_delete_and_saved_revision(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);job={"folder":folder,"metadata":{"duration":2},"clips":[]}
            (folder/"source.media").write_bytes(b"source")
            clip=folder/"pip.mp4"
            def generate(color):
                engine.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c="+color+":s=64x64:r=30:d=1","-an","-c:v","libx264","-threads","1","-pix_fmt","yuv420p",str(clip)],20)
                job["pip_meta"]=engine.probe(clip)
            generate("red")
            first=clip.read_bytes();one=video_library.archive(job)
            self.assertEqual(video_library.archive(job),one)
            projects.save(job,{"name":"Videos"})
            prior=projects.read(folder)
            generate("blue")
            self.assertEqual(len(video_library.archive(job)),2)
            clip.unlink()
            job.pop("pip_meta")
            self.assertEqual(video_library.activate(job,one[0]["id"])["duration"],1)
            self.assertEqual(clip.read_bytes(),first)
            video_library.delete(job,one[0]["id"])
            self.assertEqual(clip.read_bytes(),first)
            self.assertEqual(projects.read(folder),prior)
            with self.assertRaises(ValueError):video_library.activate(job,one[0]["id"])
    def test_limits_and_paths(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);job={"folder":folder}
            (folder/"pip.mp4").write_bytes(b"test")
            with patch.object(video_library,"metadata",return_value={"duration":1}):
                with patch.object(video_library,"MAX_TOTAL_BYTES",1):
                    with self.assertRaises(ValueError):video_library.archive(job)
                with patch.object(video_library,"MAX_VIDEOS",1):
                    video_library.archive(job)
                    (folder/"pip.mp4").write_bytes(b"other")
                    with self.assertRaises(ValueError):video_library.archive(job)
                for ident in ("../pip",None,"a"*64):
                    with self.assertRaises(ValueError):video_library.delete(job,ident)
                self.assertEqual(len(video_library.inventory(job)),1)
