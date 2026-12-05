import tempfile
import unittest
import wave
import array
from pathlib import Path
import audio_library
import audio_tracks
import engine

class AudioTrackStateTests(unittest.TestCase):
    def test_validate_bounds_and_resolve(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);job={"folder":folder,"metadata":{"duration":4}}
            path=folder/"music.wav"
            with wave.open(str(path),"wb") as w:
                w.setnchannels(2);w.setsampwidth(2);w.setframerate(48000);w.writeframes(array.array("h",[1000,-1000]*96000).tobytes())
            item=audio_library.archive(job)[0]
            valid=[{"id":item["id"],"start":.5,"source_in":.25,"duration":1,"gain":.6,"muted":False}]
            self.assertEqual(audio_tracks.validate(job,valid,2),valid)
            self.assertEqual(audio_tracks.resolve(job,valid)[0]["path"],audio_library.asset(job,item["id"]))
            for tracks,total in [([{**valid[0],"start":-1}],2),([{**valid[0],"duration":3}],2),([{**valid[0],"source_in":2}],2),([{**valid[0],"gain":1.1}],2),([{**valid[0],"muted":1}],2),([valid[0],valid[0]],2),([{**valid[0],"extra":1}],2),([valid[0]]*5,2),(valid,0)]:
                with self.assertRaises(ValueError):audio_tracks.validate(job,tracks,total)
    def test_engine_rejects_invalid_direct_track_paths(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);path=root/"track.wav";path.write_bytes(b"x")
            base={"path":path,"start":0,"source_in":0,"duration":1,"gain":1,"muted":False}
            for item in [{**base,"start":-1},{**base,"gain":2},{**base,"muted":"false"},{**base,"extra":1}]:
                with self.assertRaises(ValueError):engine.render(root/"missing.mp4",root/"out.mp4",[],False,audio_tracks=[item])
