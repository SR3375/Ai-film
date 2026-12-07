import contextlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from qc import qc_pipeline as qc


class ShotQCTests(unittest.TestCase):
    def test_horizontal_line_and_clipping(self):
        frame = np.full((540, 960, 3), 130, dtype=np.uint8)
        frame[:, :96] = 0
        frame[:, -96:] = 255
        cv2.line(frame, (120, 240), (840, 290), (200, 200, 200), 2)
        measured = qc.measure(frame, None, qc.face_models())
        self.assertAlmostEqual(measured["shadow_clip_fraction"], 0.1)
        self.assertAlmostEqual(measured["highlight_clip_fraction"], 0.1)
        self.assertAlmostEqual(measured["horizon_estimate_deg"], 4, delta=0.5)

    def test_trim_prefers_clearer_tail_and_keeps_four_seconds(self):
        frames = [
            dict(time_sec=t, sharpness=s, shadow_clip_fraction=0, highlight_clip_fraction=0,
                 overlay_edge_fraction={"upper-left": 0}, horizon_estimate_deg=None,
                 largest_detected_face_height_fraction=0)
            for t, s in ((0.2, 10), (2, 12), (4, 60), (6, 120), (8.1, 120))
        ]
        trim = qc.best_trim(frames, 8.37, "upper-left")
        self.assertGreater(trim["start_sec"], 4)
        self.assertLessEqual(trim["end_sec"], 8.37)
        self.assertAlmostEqual(trim["end_sec"] - trim["start_sec"], 4)
        self.assertIsNone(qc.best_trim(frames, 3.9, "upper-left"))

    def test_still_only_checks_and_manual_privacy_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "frame.jpg"
            cv2.imwrite(str(path), np.full((360, 480, 3), 128, dtype=np.uint8))
            shot = qc.inspect(path, path.name, qc.face_models(), "pending")
            self.assertEqual(shot["verdict"], "FIX")
            self.assertEqual({issue["check"] for issue in shot["issues"]}, {"framing", "horizon", "privacy"})
            self.assertIsNone(shot["trim_window"])
            self.assertIsNone(shot["graded_output"])
            self.assertEqual(qc.inspect(path, path.name, qc.face_models(), "unsafe")["verdict"], "RESHOOT")

    def test_render_does_not_publish_short_video_even_if_ffmpeg_succeeds(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shot = {"shot_id": "CH1-01", "graded_output": None,
                    "media": {"stream_index": 0, "duration_sec": 8, "fps": 30, "color_transfer": None}}
            with patch.object(qc, "run") as ffmpeg, patch.object(qc, "probe") as probe:
                probe.return_value = {"duration_sec": 6}
                with self.assertRaises(qc.IncompleteGradeError):
                    qc.render(root / "source.mp4", shot, root, "unused")
            self.assertIn("-xerror", ffmpeg.call_args.args)
            self.assertFalse((root / "CH1-01.mp4").exists())
            self.assertIsNone(shot["graded_output"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_mkv_uses_picture_duration_when_audio_outlasts_video(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "CH1-01_source.mkv"
            qc.run("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=128x128:r=30:d=6",
                   "-f", "lavfi", "-i", "sine=frequency=440:duration=10",
                   "-c:v", "libx264", "-c:a", "aac", str(source))
            metadata = json.loads(qc.run(
                "ffprobe", "-v", "error", "-select_streams", "V:0",
                "-show_streams", "-show_format", "-of", "json", str(source),
            ))
            self.assertIsNone(metadata["streams"][0].get("duration"))
            self.assertGreater(float(metadata["format"]["duration"]), 8)
            shot = qc.inspect(source, source.name, qc.face_models(), "clear")
            media = shot["media"]
            self.assertAlmostEqual(media["duration_sec"], 6, delta=1 / media["fps"])
            self.assertIn("duration", {issue["check"] for issue in shot["issues"]})
            self.assertLessEqual(shot["trim_window"]["end_sec"], media["duration_sec"])
            qc.render(source, shot, root, qc.file_sha256(source))
            self.assertAlmostEqual(
                qc.probe(root / shot["graded_output"])["duration_sec"], 6, delta=1 / media["fps"],
            )

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_truncated_mkv_is_rejected_by_probe_and_grade(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "CH1-01_truncated.mkv"
            qc.run("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=128x128:r=30:d=8",
                   "-c:v", "libx264", str(source))
            shot = {"shot_id": "CH1-01", "media": qc.probe(source)}
            original = source.read_bytes()
            source.write_bytes(original[:len(original) * 2 // 3])

            with contextlib.redirect_stderr(io.StringIO()):
                inspected = qc.inspect(source, source.name, qc.face_models(), "clear")
            self.assertEqual(inspected["verdict"], "RESHOOT")
            self.assertIsNone(inspected["trim_window"])
            with self.assertRaisesRegex(ValueError, "File ended prematurely"):
                qc.render(source, shot, root, qc.file_sha256(source))
            self.assertFalse((root / "CH1-01.mp4").exists())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_duration_gate_accepts_timestamp_rounding_but_not_a_missing_frame(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "CH1-01_source.mkv"
            models = qc.face_models()
            for duration, too_short in ((8, False), (7.9, True)):
                with self.subTest(duration=duration):
                    qc.run("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                           f"testsrc2=s=128x128:r=60:d={duration}", "-c:v", "libx264", str(source))
                    shot = qc.inspect(source, source.name, models, "clear")
                    self.assertAlmostEqual(shot["media"]["duration_sec"], duration, delta=0.002)
                    self.assertEqual("duration" in {issue["check"] for issue in shot["issues"]}, too_short)

            source = source.with_suffix(".mp4")
            qc.run("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=128x128:r=30:d=8",
                   "-frames:v", "239", "-c:v", "libx264", str(source))
            shot = qc.inspect(source, source.name, models, "clear")
            self.assertAlmostEqual(shot["media"]["duration_sec"], 239 / 30, places=5)
            self.assertIn("duration", {issue["check"] for issue in shot["issues"]})

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_render_converts_rgb_lut_pixels_to_bt709(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.mp4"
            qc.run("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=128x128:r=30:d=1",
                   "-c:v", "libx264", str(source))
            shot = {"shot_id": "CH1-01", "media": qc.probe(source)}

            def identity_lut(path, _chapter):
                path.write_text("LUT_3D_SIZE 2\n0 0 0\n1 0 0\n0 1 0\n1 1 0\n"
                                "0 0 1\n1 0 1\n0 1 1\n1 1 1\n")

            with patch.object(qc, "write_lut", side_effect=identity_lut):
                qc.render(source, shot, root, qc.file_sha256(source))
            target = root / shot["graded_output"]
            y = qc.run("ffmpeg", "-v", "error", "-i", str(target), "-vf", "extractplanes=y",
                       "-frames:v", "1", "-f", "rawvideo", "pipe:1")
            # Limited-range red has luma 63 in BT.709, vs. 81 in BT.601.
            self.assertAlmostEqual(float(np.frombuffer(y, dtype=np.uint8).mean()), 63, delta=3)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_4k_video_reports_and_exports_only_after_review(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "CH1-01_synthetic.mp4"
            qc.run(
                "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                "color=c=0x557798:s=640x360:r=30:d=8,drawgrid=w=36:h=36:t=2:c=0x9bb9cd",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=8", "-filter_threads", "2",
                "-vf", "scale=3840:2160", "-c:v", "libx264", "-threads", "4",
                "-preset", "ultrafast", "-c:a", "aac", str(source),
            )
            ambient = root / "CH1-01_ambient.mp4"
            shutil.copyfile(source, ambient)
            reports, graded = root / "reports", root / "graded"
            json_path = reports / "2026-12-05-qc.json"
            args = [str(root), "--report-dir", str(reports), "--graded-dir", str(graded),
                    "--date", "2026-12-05"]
            review = root / "review.json"
            review.write_text(json.dumps({source.name: {"status": "clear", "sha256": "0" * 64}}))
            args += ["--privacy-review", str(review)]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(qc.main(args), 0)
            pending = json.loads(json_path.read_text())["shots"][0]
            self.assertEqual(pending["verdict"], "FIX")
            self.assertEqual(pending["privacy_review"], "pending")
            self.assertIn("privacy_review_mismatch", {issue["check"] for issue in pending["issues"]})
            self.assertIsNone(pending["graded_output"])
            self.assertFalse(graded.exists())

            review.write_text(json.dumps({
                source.name: {"status": "clear", "sha256": qc.file_sha256(source)},
                ambient.name: {"status": "clear", "sha256": qc.file_sha256(ambient)},
            }))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(qc.main(args), 0)
            shots = json.loads(json_path.read_text())["shots"]
            self.assertEqual([shot["source"] for shot in shots], [source.name])
            cleared = shots[0]
            self.assertEqual(cleared["verdict"], "PASS")
            self.assertEqual(len(cleared["frames"]), 5)
            self.assertEqual(cleared["media"]["fps"], 30)
            trim = cleared["trim_window"]
            self.assertAlmostEqual(trim["end_sec"] - trim["start_sec"], 4)
            self.assertIn("Suggested 4s trim", (reports / "2026-12-05-qc.md").read_text())
            self.assertEqual(cleared["graded_output"], "CH1-01.mp4")
            result = qc.probe(graded / cleared["graded_output"])
            self.assertEqual((result["width"], result["height"], result["fps"]), (3840, 2160, 30))
            self.assertAlmostEqual(result["duration_sec"], 8)


if __name__ == "__main__":
    unittest.main()
