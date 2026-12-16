import shutil
import tempfile
import unittest
from pathlib import Path
import captions
import engine
import json

class CaptionTests(unittest.TestCase):
    def test_blank_separator_runs_preserve_multiline_cues_and_timing(self):
        expected = [{"start": 0, "end": 1, "text": "Bonjour\nMontréal"},
                    {"start": 1, "end": 2, "text": "Salut"}]
        for separator in ("\r\n\r\n\r\n", "\r\n \t\r\n\t\r\n", "\n\n\n\n\n"):
            with self.subTest(separator=separator):
                raw = ("\ufeff1\r\n00:00:00,000 --> 00:00:01,000\r\nBonjour\r\nMontréal"
                       + separator + "2\r\n00:00:01,000 --> 00:00:02,000\r\nSalut\r\n")
                cues = captions.parse_srt(raw, 2)
                self.assertEqual(cues, expected)
                self.assertEqual(captions.parse_srt(captions.to_srt(cues), 2), expected)
        with self.assertRaises(ValueError):
            captions.parse_srt("00:00:00,000 --> 00:00:01,000\nSalut\n\n\n2\nBroken", 2)

    def test_parse_and_remap(self):
        cues = captions.parse_srt("1\n00:00:01,000 --> 00:00:05,000\nHello\n\n2\n00:00:06,000 --> 00:00:07,000\nSalut\n", 8)
        mapped = captions.remap(cues, [{"start":2,"end":3},{"start":6,"end":8}])
        self.assertEqual(mapped, [{"start":0,"end":1,"text":"Hello"},{"start":1,"end":2,"text":"Salut"}])
        self.assertIn("00:00:01,000 --> 00:00:02,000", captions.to_srt(mapped))
    def test_last_millisecond_survives_trimming_and_reimport(self):
        # 1.001 - 1.000 is just below .001 in binary floating point.
        cues = captions.parse_srt("1\n00:00:01,000 --> 00:00:01,001\nFin", 2)
        mapped = captions.remap(cues, [{"start": 1, "end": 2}])
        self.assertEqual(captions.parse_srt(captions.to_srt(mapped), 1),
                         [{"start": 0, "end": .001, "text": "Fin"}])
        self.assertEqual(captions.remap(cues, [{"start": 1.0005, "end": 2}]), [])

    def test_end_tolerance_only_for_cues_starting_inside_source(self):
        valid = captions.validate([{"start": 3.9, "end": 4.001, "text": "Fin"}], 4)
        self.assertEqual(valid[0]["end"], 4)
        self.assertEqual(captions.validate(valid, 4), valid)
        with self.assertRaises(ValueError):
            captions.parse_srt("1\n00:00:04,000 --> 00:00:04,001\nFin", 4)

    def test_validation(self):
        for c in [{"start":0,"end":9,"text":"x"},{"start":True,"end":2,"text":"x"},{"start":0,"end":1,"text":""}]:
            with self.assertRaises(ValueError):
                captions.validate([c], 8)
        self.assertNotIn("<", captions.validate([{"start":0,"end":1,"text":"<b>"}],8)[0]["text"])
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_embed_subtitle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            src,out,srt=root/"source.mp4",root/"output.mp4",root/"captions.srt"
            engine.run(["ffmpeg","-nostdin","-y","-f","lavfi","-i","color=blue:s=160x120:r=25:d=2","-c:v","libx264","-pix_fmt","yuv420p",str(src)])
            srt.write_text(captions.to_srt([{"start":0,"end":1,"text":"Hello"}]),encoding="utf-8")
            engine.render(src,out,[{"start":0,"end":2}],False,srt)
            data=json.loads(engine.run(["ffprobe","-v","error","-show_streams","-of","json",str(out)]).stdout)
            self.assertTrue(any(s["codec_type"]=="subtitle" and s["codec_name"]=="mov_text" for s in data["streams"]))
