import tempfile
import unittest
import video_library
import video_tracks
import engine
from pathlib import Path

class VideoTrackStateTests(unittest.TestCase):
    def test_validation_and_resolve(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);job={"folder":folder,"metadata":{"duration":4}}
            path=folder/"pip.mp4"
            engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","color=red:s=64x64:r=25:d=1","-an","-c:v","libx264","-pix_fmt","yuv420p",str(path)])
            item=video_library.archive(job)[0]
            valid=[{"id":item["id"],"start":.5,"source_in":0,"duration":.5,"position":"top_left","size":30,"hidden":False}]
            self.assertEqual(video_tracks.validate(job,valid,2),valid)
            self.assertEqual(video_tracks.resolve(job,valid)[0]["path"],video_library.asset(job,item["id"]))
            for tracks,total in [([{**valid[0],"start":-1}],2),([{**valid[0],"duration":2}],2),([{**valid[0],"source_in":1}],2),([{**valid[0],"size":70}],2),([{**valid[0],"position":"center"}],2),([{**valid[0],"hidden":1}],2),([valid[0],valid[0]],2),([valid[0]]*5,2),(valid,0)]:
                with self.assertRaises(ValueError):video_tracks.validate(job,tracks,total)
