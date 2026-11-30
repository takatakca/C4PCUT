import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
import audio_library
import projects

def make_wav(path,sample=0,channels=2):
    with wave.open(str(path),"wb") as out:
        out.setnchannels(channels);out.setsampwidth(2);out.setframerate(48000)
        out.writeframes(int(sample).to_bytes(2,"little",signed=True)*channels*48000)

class AudioLibraryTests(unittest.TestCase):
    def test_archive_activate_delete_saved_revision(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);job={"folder":folder,"metadata":{"duration":2},"clips":[]}
            (folder/"source.media").write_bytes(b"source")
            track=folder/"music.wav";make_wav(track,1)
            first=track.read_bytes();one=audio_library.archive(job)
            self.assertEqual(audio_library.archive(job),one)
            projects.save(job,{"name":"Audio"})
            prior=projects.read(folder)
            make_wav(track,2);self.assertEqual(len(audio_library.archive(job)),2)
            track.unlink()
            analysis=audio_library.activate(job,one[0]["id"])
            self.assertIn("beats",analysis)
            self.assertEqual(track.read_bytes(),first)
            audio_library.delete(job,one[0]["id"])
            self.assertEqual(track.read_bytes(),first)
            self.assertEqual(projects.read(folder),prior)
            with self.assertRaises(ValueError):audio_library.activate(job,one[0]["id"])
    def test_limits_paths_invalid_wav(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);job={"folder":folder,"metadata":{"duration":2}}
            track=folder/"music.wav";make_wav(track,channels=1)
            with self.assertRaises(ValueError):audio_library.archive(job)
            make_wav(track)
            with patch.object(audio_library,"MAX_TOTAL_BYTES",1):
                with self.assertRaises(ValueError):audio_library.archive(job)
            with patch.object(audio_library,"MAX_TRACKS",1):
                audio_library.archive(job);make_wav(track,3)
                with self.assertRaises(ValueError):audio_library.archive(job)
            for ident in ("../music",None,"a"*64):
                with self.assertRaises(ValueError):audio_library.delete(job,ident)
            self.assertEqual(len(audio_library.inventory(job)),1)
            track.write_bytes(track.read_bytes()[:-4])
            with self.assertRaises(ValueError):audio_library.archive(job)
