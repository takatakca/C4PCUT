import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import projects
import engine

class ProjectTests(unittest.TestCase):
    def test_damaged_manifest_does_not_hide_other_projects_or_change_media(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bad, good = root / ("a" * 32), root / ("b" * 32)
            for folder in (bad, good):
                folder.mkdir()
                (folder / "source.media").write_bytes(b"source")
                projects.save({"folder": folder, "metadata": {"duration": 4}}, {"name": "Edit"})
            path = bad / "project.json"
            valid = json.loads(path.read_text())
            (bad / "music.wav").write_bytes(b"unsaved track")
            (bad / "export.mp4").write_bytes(b"last export")
            for value in (None, [], {**valid, "state": None}, {**valid, "metadata": []},
                          {**valid, "metadata": {}}, {**valid, "metadata": {"duration": 10**400}}):
                with self.subTest(manifest=value):
                    path.write_text(json.dumps(value))
                    before = {p.name: p.read_bytes() for p in bad.iterdir()}
                    items = projects.list_saved(root)
                    self.assertEqual([(p["id"], p["saved"]) for p in items],
                                     [(bad.name, False), (good.name, True)])
                    with self.assertRaises(ValueError):
                        projects.restore(bad)
                    self.assertEqual({p.name: p.read_bytes() for p in bad.iterdir()}, before)
                    self.assertEqual(projects.restore(good)[1]["name"], "Edit")

    def test_failed_save_keeps_working_tracks_and_saved_revision(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "source.media").write_bytes(b"source")
            (folder / "music.wav").write_bytes(b"saved track")
            job = {"folder": folder, "metadata": {"duration": 4}}
            projects.save(job, {"name": "Original"})
            previous = projects.read(folder)
            job["audio_tracks"] = [{"id": "a" * 64}]
            job["video_tracks"] = [{"id": "b" * 64}]
            (folder / "music.wav").write_bytes(b"working track")
            with patch("projects.os.fsync", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    projects.save(job, {"name": "New revision"})
            self.assertEqual(job["audio_tracks"], [{"id": "a" * 64}])
            self.assertEqual(job["video_tracks"], [{"id": "b" * 64}])
            self.assertEqual(projects.read(folder), previous)
            self.assertEqual(len(list(folder.glob("saved-*.wav"))), 1)
            self.assertFalse((folder / "project.pending").exists())

    def test_obsolete_copy_cleanup_can_retry_after_manifest_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "source.media").write_bytes(b"source")
            (folder / "music.wav").write_bytes(b"old music")
            job = {"folder": folder, "metadata": {"duration": 4}}
            projects.save(job, {"name": "First"})
            old = next(folder.glob("saved-*.wav"))
            (folder / "music.wav").write_bytes(b"new music")
            with patch.object(Path, "unlink", side_effect=PermissionError("busy")), self.assertLogs(level="WARNING"):
                projects.save(job, {"name": "Second"})
            self.assertTrue(old.exists())
            self.assertEqual(projects.read(folder)["state"]["name"], "Second")
            projects.save(job, {"name": "Third"})
            self.assertFalse(old.exists())
            self.assertEqual(len(list(folder.glob("saved-*.wav"))), 1)

    def test_late_probe_failure_keeps_all_working_media(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "source.media").write_bytes(b"source")
            (folder / "pip.mp4").write_bytes(b"damaged saved video")
            job = {"folder": folder, "metadata": {"duration": 4}, "pip_meta": {"duration": 2}}
            projects.save(job, {"name": "PiP"})
            for name in ("music.wav", "logo.png", "pip.mp4"):
                (folder / name).write_bytes(b"unsaved " + name.encode())
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            with patch("projects.engine.probe", side_effect=ValueError("corrupt video")):
                with self.assertRaisesRegex(ValueError, "corrupt video"):
                    projects.restore(folder)
            self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)

    def test_failed_publication_rolls_back_replacements_and_removals(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "source.media").write_bytes(b"source")
            (folder / "music.wav").write_bytes(b"saved music")
            (folder / "pip.mp4").write_bytes(b"saved video")
            meta = {"duration": 2, "width": 64, "height": 64, "audio": False}
            job = {"folder": folder, "metadata": {"duration": 4}, "pip_meta": meta}
            saved = projects.save(job, {"name": "PiP"})
            for name in ("music.wav", "logo.png", "pip.mp4"):
                (folder / name).write_bytes(b"unsaved " + name.encode())
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            replace = Path.replace

            def fail_last_replace(path, target):
                if target == folder / "pip.mp4":
                    raise OSError("video busy")
                return replace(path, target)

            with patch("projects.music.analyze", return_value={}), patch("projects.engine.probe", return_value=meta):
                with patch.object(Path, "replace", fail_last_replace):
                    with self.assertRaisesRegex(OSError, "video busy"):
                        projects.restore(folder)
                self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)
                _, state = projects.restore(folder)
            self.assertEqual(state, saved)
            self.assertEqual((folder / "music.wav").read_bytes(), b"saved music")
            self.assertEqual((folder / "pip.mp4").read_bytes(), b"saved video")
            self.assertFalse((folder / "logo.png").exists())

    def test_roundtrip_and_saved_music_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);folder=root/("a"*32);folder.mkdir()
            (folder/"source.media").write_bytes(b"source")
            (folder/"music.wav").write_bytes(b"saved track")
            meta={"duration":4,"width":160,"height":120,"audio":True}
            clips=engine.segments(4,[2])
            job={"folder":folder,"metadata":meta,"clips":clips}
            state=projects.save(job,{"name":"Music edit","selected":[1],"edits":{"1":{"start":2.2,"end":4,"effect":"warm"}},"use_music":True,"preset":"vertical"})
            (folder/"music.wav").write_bytes(b"unsaved track")
            self.assertEqual(projects.list_saved(root)[0]["name"],"Music edit")
            with patch("projects.music.analyze",return_value={"beats":[],"peaks":[],"estimated_bpm":None}):
                restored,saved=projects.restore(folder)
            self.assertEqual(saved,state)
            self.assertEqual(restored["clips"],clips)
            self.assertEqual((folder/"music.wav").read_bytes(),b"saved track")
            with self.assertRaises(ValueError):
                projects.save(job,{"name":"bad","selected":[99]})
            self.assertEqual(projects.read(folder)["state"],state)
    def test_scene_order_roundtrip_and_legacy_default(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);(folder/"source.media").write_bytes(b"source")
            meta={"duration":4,"width":160,"height":120,"audio":False}
            clips=engine.segments(4,[2]);job={"folder":folder,"metadata":meta,"clips":clips}
            projects.save(job,{"name":"Reordered","selected":[0,1],"order":[1,0]})
            self.assertEqual(projects.read(folder)["state"]["order"],[1,0])
            self.assertEqual(projects.validate_state({"name":"legacy","selected":[1,0]},clips,meta,False)["order"],[0,1])
            with self.assertRaises(ValueError):projects.save(job,{"name":"invalid","selected":[0,1],"order":[1,1]})
            self.assertEqual(projects.read(folder)["state"]["order"],[1,0])
    def test_audio_track_state_roundtrip_and_archive_reference_protection(self):
        import wave
        import array
        import audio_library
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);(folder/"source.media").write_bytes(b"source")
            meta={"duration":4,"width":160,"height":120,"audio":False};clips=engine.segments(4,[2])
            job={"folder":folder,"metadata":meta,"clips":clips};music_path=folder/"music.wav"
            with wave.open(str(music_path),"wb") as w:
                w.setnchannels(2);w.setsampwidth(2);w.setframerate(48000);w.writeframes(array.array("h",[1000,-1000]*96000).tobytes())
            item=audio_library.archive(job)[0]
            tracks=[{"id":item["id"],"start":.5,"source_in":.25,"duration":1,"gain":.6,"muted":False}]
            state=projects.save(job,{"name":"Multi audio","selected":[0,1],"audio_tracks":tracks})
            self.assertEqual(state["audio_tracks"],tracks);self.assertEqual(projects.read(folder)["state"]["audio_tracks"],tracks)
            with self.assertRaises(ValueError):audio_library.delete(job,item["id"])
            with self.assertRaises(ValueError):projects.save(job,{"name":"Bad","selected":[0],"audio_tracks":[{**tracks[0],"start":1.5}]})
            self.assertEqual(projects.read(folder)["state"]["audio_tracks"],tracks)
            job["audio_tracks"]=[]
            projects.save(job,{"name":"Multi audio","selected":[0,1],"audio_tracks":[]})
            audio_library.delete(job,item["id"])
            self.assertEqual(projects.read(folder)["state"]["audio_tracks"],[])

    def test_video_track_state_roundtrip_and_archive_reference_protection(self):
        import video_library
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);(folder/"source.media").write_bytes(b"source")
            meta={"duration":4,"width":320,"height":240,"audio":False};clips=engine.segments(4,[2])
            job={"folder":folder,"metadata":meta,"clips":clips};pip=folder/"pip.mp4"
            engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","color=red:s=64x64:r=25:d=1","-an","-c:v","libx264","-pix_fmt","yuv420p",str(pip)])
            item=video_library.archive(job)[0]
            tracks=[{"id":item["id"],"start":.5,"source_in":0,"duration":1,"position":"top_left","size":30,"hidden":False}]
            state=projects.save(job,{"name":"Video overlays","selected":[0,1],"video_tracks":tracks})
            self.assertEqual(state["video_tracks"],tracks);self.assertEqual(projects.read(folder)["state"]["video_tracks"],tracks)
            with self.assertRaises(ValueError):video_library.delete(job,item["id"])
            with self.assertRaises(ValueError):projects.save(job,{"name":"Bad","selected":[0],"video_tracks":[{**tracks[0],"start":1.5}]})
            self.assertEqual(projects.read(folder)["state"]["video_tracks"],tracks)
            job["video_tracks"]=[];projects.save(job,{"name":"Video overlays","selected":[0,1],"video_tracks":[]})
            video_library.delete(job,item["id"]);self.assertEqual(projects.read(folder)["state"]["video_tracks"],[])

    def test_empty_selection_and_invalid_state(self):
        meta={"duration":4}
        clips=engine.segments(4,[2])
        self.assertEqual(projects.validate_state({"name":"empty","selected":[]},clips,meta,False)["selected"],[])
        for payload in [{"name":"x","selected":[],"edits":{"1":{"effect":"bad"}}},{"name":"x","use_music":True},{"name":"x","preset":"bad"}]:
            with self.assertRaises(ValueError):
                projects.validate_state(payload,clips,meta,False)
        with self.assertRaises(ValueError):
            projects.validate_segments([{"id":0,"start":1,"end":4}],4)
