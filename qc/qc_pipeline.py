"""Local shot QC for Between the Rain and the Glass."""

import argparse
from collections import Counter
from datetime import date
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
VIDEOS = {".mp4", ".mov", ".m4v", ".mkv"}
STILLS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
SHOT_ID = re.compile(r"^(CH[1-6]-(?:0[1-9]|1[01]))(?=$|[_ -])", re.IGNORECASE)
ANALYSIS_WIDTH = 960
TRIM_SECONDS = 4
OVERLAY_LIMIT = 0.07
HDR_TRANSFERS = {"arib-std-b67", "smpte2084"}
HDR_TO_SDR = (
    "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
    "tonemap=tonemap=mobius:desat=2,zscale=t=bt709:m=bt709:r=limited"
)
# Saturation, contrast and RGB biases matching the README's six chapter looks.
LOOKS = {
    1: (1.04, 1.04, (0.020, 0.007, -0.012)),
    2: (0.77, 1.01, (-0.013, 0.000, 0.020)),
    3: (0.73, 1.02, (0.015, 0.006, -0.009)),
    4: (0.88, 1.04, (-0.006, -0.012, 0.025)),
    5: (1.12, 1.04, (0.025, 0.008, -0.016)),
    6: (1.06, 1.06, (0.028, 0.013, -0.015)),
}


def run(*args, cwd=None, reject_error_output=False):
    result = subprocess.run(args, cwd=cwd, capture_output=True, check=False)
    if result.returncode or (reject_error_output and result.stderr.strip()):
        errors = result.stderr.decode(errors="replace").strip().splitlines()
        raise ValueError(f"{args[0]}: {errors[-1] if errors else 'command failed'}")
    return result.stdout


def positive_number(*values):
    for value in values:
        try:
            number = float(Fraction(str(value)))
        except (ValueError, ZeroDivisionError, OverflowError):
            continue
        if number > 0:
            return number
    return None


def packet_duration(path, fps):
    data = json.loads(run(
        "ffprobe", "-v", "error", "-select_streams", "V:0", "-show_packets",
        "-show_entries", "packet=pts_time,dts_time,duration_time", "-of", "json", str(path),
        reject_error_output=True,
    ))
    packets = data.get("packets", [])
    frame_interval = 1 / fps if fps else 0
    spans = []
    for packet in packets:
        start = packet.get("pts_time")
        if start in (None, "N/A"):
            start = packet.get("dts_time")
        if start in (None, "N/A"):
            continue
        start = float(start)
        length = positive_number(packet.get("duration_time")) or frame_interval
        spans.append((start, start + length))
    if spans:
        return round(max(end for _, end in spans) - min(start for start, _ in spans), 6) or None
    return len(packets) * frame_interval or None


def probe(path):
    data = json.loads(run(
        "ffprobe", "-v", "error", "-select_streams", "V:0",
        "-show_streams", "-of", "json", str(path),
    ))
    if not data.get("streams"):
        raise ValueError("No video stream")
    stream = data["streams"][0]
    width, height = stream["width"], stream["height"]
    rotation = next(
        (item["rotation"] for item in stream.get("side_data_list", []) if "rotation" in item),
        stream.get("tags", {}).get("rotate", 0),
    )
    if round(float(rotation) / 90) % 2:
        width, height = height, width
    fps = positive_number(stream.get("avg_frame_rate"), stream.get("r_frame_rate"))
    duration = positive_number(stream.get("duration")) or packet_duration(path, fps)
    return {
        "width": width,
        "height": height,
        "fps": fps,
        "duration_sec": duration,
        "color_transfer": stream.get("color_transfer"),
        "stream_index": stream["index"],
    }


def video_frames(path, media):
    duration = media["duration_sec"]
    if not duration:
        raise ValueError("Unknown video duration")
    # Stay clear of edit-list and encoder boundaries and sample throughout the take.
    margin = min(0.25, duration / 10)
    filters = []
    if media["color_transfer"] in HDR_TRANSFERS:
        filters.append(HDR_TO_SDR)
    filters.append(f"scale=min({ANALYSIS_WIDTH}\\,iw):-2")
    for time in np.linspace(margin, duration - margin, 5):
        encoded = run(
            "ffmpeg", "-v", "error", "-nostdin", "-threads", "2", "-ss", f"{time:.6f}",
            "-i", str(path), "-map", f"0:{media['stream_index']}", "-frames:v", "1",
            "-filter_threads", "2", "-vf", ",".join(filters),
            "-c:v", "png", "-f", "image2pipe", "pipe:1",
        )
        if encoded:
            frame = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR)
            if frame is not None:
                yield float(time), frame


def horizon_angle(edges):
    width = edges.shape[1]
    lines = cv2.HoughLinesP(
        edges, 1, np.pi / 180, threshold=45, minLineLength=int(width * 0.22),
        maxLineGap=int(width * 0.025),
    )
    candidates = []
    for x1, y1, x2, y2 in ([] if lines is None else lines[:, 0]):
        if x2 == x1:
            continue
        angle = np.degrees(np.arctan((y2 - y1) / (x2 - x1)))
        if abs(angle) <= 15:
            candidates.append((angle, float(np.hypot(x2 - x1, y2 - y1))))
    if not candidates:
        return None
    # Use the dominant near-horizontal direction, not a lone short perspective line.
    angle, support = max(
        ((angle, sum(w for other, w in candidates if abs(angle - other) <= 2))
         for angle, _ in candidates),
        key=lambda item: item[1],
    )
    total = sum(weight for _, weight in candidates)
    if support < 0.50 * width or support < 0.60 * total:
        return None
    return round(float(angle), 2)


def face_models():
    models = [
        cv2.CascadeClassifier(str(Path(cv2.data.haarcascades) / name))
        for name in ("haarcascade_frontalface_default.xml", "haarcascade_profileface.xml")
    ]
    if any(model.empty() for model in models):
        raise ValueError("OpenCV face models are not installed")
    return models


def face_height(gray, models):
    height = gray.shape[0]
    normalized = cv2.equalizeHist(gray)
    frontal, profile = models
    return max(
        (h / height for detector, image in
         ((frontal, normalized), (profile, normalized), (profile, cv2.flip(normalized, 1)))
         for _, _, _, h in detector.detectMultiScale(
             image, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30)
         )),
        default=0.0,
    )


def measure(frame, time, models):
    height, width = frame.shape[:2]
    if min(height, width) < 5:
        raise ValueError("Frame dimensions below 5 pixels")
    if max(height, width) > ANALYSIS_WIDTH:
        scale = ANALYSIS_WIDTH / max(height, width)
        frame = cv2.resize(frame, (max(5, round(width * scale)), max(5, round(height * scale))),
                           interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape
    edges = cv2.Canny(gray, 55, 135)
    regions = {
        "upper-left": edges[:height // 3, :width * 2 // 5],
        "upper-center": edges[:height // 3, width // 5:width * 4 // 5],
        "upper-right": edges[:height // 3, width * 3 // 5:],
        "lower-left": edges[height * 2 // 3:, :width * 2 // 5],
        "lower-right": edges[height * 2 // 3:, width * 3 // 5:],
    }
    return {
        "time_sec": round(time, 4) if time is not None else None,
        "sharpness": round(float(cv2.Laplacian(gray, cv2.CV_32F).var()), 2),
        "shadow_clip_fraction": round(float(np.mean(gray <= 4)), 4),
        "highlight_clip_fraction": round(float(np.mean(gray >= 251)), 4),
        "horizon_estimate_deg": horizon_angle(edges),
        "overlay_edge_fraction": {
            name: round(np.count_nonzero(region) / region.size, 4)
            for name, region in regions.items()
        },
        "largest_detected_face_height_fraction": round(float(face_height(gray, models)), 4),
    }


def best_trim(frames, duration, overlay_zone):
    if duration is None or duration < TRIM_SECONDS or not frames:
        return None
    times = [frame["time_sec"] for frame in frames]
    scores = [
        min(frame["sharpness"] / 120, 1.0)
        - 2 * frame["highlight_clip_fraction"] - frame["shadow_clip_fraction"]
        - min(abs(frame["horizon_estimate_deg"] or 0) / 12, 1)
        - 3 * frame["overlay_edge_fraction"][overlay_zone]
        - 2 * frame["largest_detected_face_height_fraction"]
        for frame in frames
    ]
    latest = duration - TRIM_SECONDS
    starts = np.linspace(0, latest, max(2, min(1201, int(latest * 4) + 2)))
    offsets = np.linspace(0, TRIM_SECONDS, 17)
    values = np.interp(starts[:, None] + offsets, times, scores).mean(axis=1)
    # Prefer the center of the take when image quality cannot distinguish windows.
    index = max(range(len(starts)), key=lambda i: (round(values[i], 8), -abs(starts[i] - latest / 2)))
    start = int(starts[index] * 1000) / 1000
    return {"start_sec": start, "end_sec": round(start + TRIM_SECONDS, 3)}


def add_issue(shot, code, level, note):
    shot["issues"].append({"check": code, "severity": level, "note": note})
    if level == "RESHOOT" or (level == "FIX" and shot["verdict"] == "PASS"):
        shot["verdict"] = level


def classify(shot, privacy_review):
    media, frames, shot_id = (shot[key] for key in ("media", "frames", "shot_id"))
    video = shot["kind"] == "video"
    width, height = media["width"], media["height"]
    if width <= height or abs(width / height - 16 / 9) > 0.02:
        if video or width <= height:
            add_issue(shot, "framing", "RESHOOT",
                      "Hold Pixel 6 horizontally and enable the 16:9 video grid. "
                      "Keep the subject inside the crop and leave space for graphics.")
        else:
            add_issue(shot, "framing", "FIX",
                      "Preview a 16:9 crop around the subject. If it loses important detail or overlay space, "
                      "reshoot horizontally with the 16:9 video grid.")
    if video:
        if width < 3840 or height < 2160:
            add_issue(shot, "resolution", "RESHOOT",
                      "Choose 4K in Pixel Camera's Video mode; capture on the 1x or 0.7x lens.")
        if media["fps"] is None or min(abs(media["fps"] - fps) for fps in (30, 60)) > 0.5:
            add_issue(shot, "frame_rate", "RESHOOT",
                      "Set 30 fps for standard coverage or 60 fps for planned slow motion.")
        # Packet timestamps can round the last frame's duration down.
        frame_interval = 1 / media["fps"] if media["fps"] else 0
        if (media["duration_sec"] or 0) + frame_interval < 8:
            add_issue(shot, "duration", "RESHOOT",
                      "Record 10–15 seconds; hold the phone still for two seconds at both ends.")
        if len(frames) < 3:
            add_issue(shot, "sampling", "RESHOOT",
                      "Fewer than three frames decoded. Re-export the original or record a fresh take.")
        if not shot_id:
            add_issue(shot, "shot_id", "FIX",
                      "Rename the video to its storyboard ID, e.g. CH1-01_coal-harbour.mp4, then rerun.")
    if not frames:
        return

    if video:
        focus = [frame["sharpness"] for frame in frames]
        if np.median(focus) < 65:
            add_issue(shot, "focus",
                      "RESHOOT" if max(focus) < 35 else "FIX",
                      "Inspect the intended subject at 100%. If soft, wipe the lens, tap and lock "
                      "focus, brace the phone, and reshoot. For CH1-06 lock onto the intended window "
                      "droplet, not the city behind it.")

    high = float(np.median([frame["highlight_clip_fraction"] for frame in frames]))
    low = float(np.median([frame["shadow_clip_fraction"] for frame in frames]))
    if high >= 0.02:
        add_issue(shot, "highlight_clipping", "RESHOOT" if high >= 0.15 else "FIX",
                  "Check whether the bright area is a key subject. For lost detail, reshoot at "
                  "about −0.5 EV, checking the sky, wet reflections and neon before rolling.")
    if low >= 0.12:
        add_issue(shot, "shadow_clipping", "FIX",
                  "Check that dark areas are intentional silhouettes; if they hide the subject, "
                  "change angle or shoot earlier in blue hour rather than lifting crushed blacks.")

    angles = [frame["horizon_estimate_deg"] for frame in frames]
    tilted = [abs(angle) for angle in angles if angle is not None and abs(angle) >= 2.5]
    if len(tilted) >= (len(angles) + 1) // 2:
        add_issue(shot, "horizon", "FIX",
                  "Check the true horizon against the guide lines; level it with a small rotate/crop, "
                  "or reshoot with the Pixel grid and level if cropping cuts the subject.")
    elif not any(angle is not None for angle in angles):
        add_issue(shot, "horizon", "INFO",
                  "No dominant near-horizontal line; check the actual horizon or architectural verticals by eye.")

    zones = frames[0]["overlay_edge_fraction"]
    zone_cost = {zone: max(frame["overlay_edge_fraction"][zone] for frame in frames) for zone in zones}
    overlay_zone = {"CH2-01": "upper-center", "CH3-07": "upper-left"}.get(shot_id)
    if not overlay_zone:
        overlay_zone = min(zone_cost, key=zone_cost.get)
    shot["overlay_region"] = overlay_zone
    if zone_cost[overlay_zone] > OVERLAY_LIMIT:
        add_issue(shot, "overlay_space", "FIX",
                  f"Test the Remotion overlay in the {overlay_zone} zone. If it obscures the scene, "
                  "reshoot with the subject offset and a quiet, evenly lit third opposite it.")

    max_face = max(frame["largest_detected_face_height_fraction"] for frame in frames)
    shot["privacy_review"] = privacy_review
    if privacy_review == "unsafe":
        add_issue(shot, "privacy", "RESHOOT",
                  "Do not use this take. Reshoot from across the street or aim at signage, "
                  "architecture or wet pavement; exclude identifiable faces and reflections.")
    elif privacy_review != "clear":
        signal = ("Possible close-up face detected. " if max_face >= 0.12
                  else "Possible face detected. " if max_face else "No sampled face candidate; not a clearance. ")
        add_issue(shot, "privacy", "FIX" if video or max_face or (shot_id or "").startswith("CH3") else "INFO",
                  signal + "Review the entire source for identifiable people and reflections. "
                  "In DTES, keep only architecture, signs, reflections without faces or wide silhouettes.")
    elif max_face:
        add_issue(shot, "privacy", "INFO",
                  "A face detector candidate was present; the operator recorded manual clearance.")
    if video:
        shot["trim_window"] = best_trim(frames, media["duration_sec"], overlay_zone)


def inspect(path, source, models, review):
    match = SHOT_ID.match(path.stem)
    shot_id = match[1].upper() if match else None
    video = path.suffix.lower() in VIDEOS
    shot = {
        "source": source, "shot_id": shot_id, "kind": "video" if video else "still",
        "verdict": "PASS", "media": None, "frames": [], "privacy_review": review,
        "overlay_region": None, "trim_window": None, "graded_output": None, "issues": [],
    }
    try:
        if video:
            shot["media"] = probe(path)
            shot["frames"] = [measure(frame, time, models)
                              for time, frame in video_frames(path, shot["media"])]
        else:
            frame = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if frame is None or min(frame.shape[:2]) < 5:
                raise ValueError("Unreadable image or dimensions below 5 pixels")
            height, width = frame.shape[:2]
            shot["media"] = {"width": width, "height": height}
            shot["frames"] = [measure(frame, None, models)]
        classify(shot, review)
    except (ValueError, OSError, cv2.error) as exc:
        print(f"{source}: {str(exc).replace(str(path), source)}", file=sys.stderr)
        add_issue(shot, "input", "RESHOOT",
                  "Source could not be analyzed. Download the original (not a Drive preview); "
                  "if damaged, re-export it or reshoot in Pixel Camera.")
    return shot


def write_lut(path, chapter):
    saturation, contrast, bias = LOOKS[chapter]
    lines = [f'TITLE "Ai-film CH{chapter}"', "LUT_3D_SIZE 17"]
    for b in np.linspace(0, 1, 17):
        for g in np.linspace(0, 1, 17):
            for r in np.linspace(0, 1, 17):
                luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
                rgb = [
                    max(0, min(1, (luma + saturation * (value - luma) - 0.5) * contrast + 0.5
                              + shift * 4 * luma * (1 - luma)))
                    for value, shift in zip((r, g, b), bias)
                ]
                lines.append(" ".join(f"{value:.6f}" for value in rgb))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class IncompleteGradeError(ValueError):
    pass


def render(path, shot, out_dir, reviewed_sha256):
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{shot['shot_id']}.mp4"
    with tempfile.TemporaryDirectory(dir=out_dir) as name:
        work = Path(name)
        write_lut(work / "chapter.cube", int(shot["shot_id"][2]))
        filters = ["deshake=edge=mirror"]
        if shot["media"]["color_transfer"] in HDR_TRANSFERS:
            filters.append(HDR_TO_SDR)
        filters.extend(("format=gbrp", "lut3d=file=chapter.cube",
                        "scale=out_color_matrix=bt709:out_range=tv", "format=yuv420p"))
        run(
            "ffmpeg", "-v", "error", "-xerror", "-nostdin", "-threads", "2", "-i", str(path),
            "-map", f"0:{shot['media']['stream_index']}", "-map", "0:a:0?",
            "-filter_threads", "2", "-vf", ",".join(filters),
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-threads", "4",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-c:a", "aac", "-movflags", "+faststart", "graded.mp4", cwd=work,
            reject_error_output=True,
        )
        candidate = work / "graded.mp4"
        output_duration = probe(candidate)["duration_sec"]
        source_duration = shot["media"]["duration_sec"]
        frame_interval = 1 / shot["media"]["fps"]
        if output_duration is None or output_duration + frame_interval < source_duration:
            raise IncompleteGradeError("Graded video is shorter than its source")
        if file_sha256(path) != reviewed_sha256:
            shot["privacy_review"] = "pending"
            add_issue(shot, "privacy", "FIX",
                      "Source changed after privacy verification. Review the entire current file before exporting.")
            return
        candidate.replace(target)
    shot["graded_output"] = target.relative_to(ROOT).as_posix() if target.is_relative_to(ROOT) else target.name


def report_markdown(report):
    counts = report["counts"]
    lines = [
        f"# Shot QC — {report['date']}", "",
        f"{counts['PASS']} PASS · {counts['FIX']} FIX · {counts['RESHOOT']} RESHOOT", "",
        "A sampled face detector can flag candidates but cannot clear privacy. "
        "Only whole-source manual clearance permits video export.", "",
    ]
    for shot in report["shots"]:
        source = shot["source"].replace("\n", " ").replace("\r", " ").replace("`", "'")
        lines.append(f"## {shot['verdict']} — `{source}`")
        media = shot["media"]
        if media:
            metadata = f"{media['width']} × {media['height']}"
            if shot["kind"] == "video":
                fps = media["fps"]
                duration = media["duration_sec"]
                metadata += f" · {fps:.3g} fps" if fps else " · unknown fps"
                metadata += f" · {duration:.2f}s" if duration else " · unknown duration"
            lines.append(f"- Frame: {metadata}; {len(shot['frames'])} sample(s).")
        if shot["overlay_region"]:
            zone = shot["overlay_region"]
            edges = max(frame["overlay_edge_fraction"][zone] for frame in shot["frames"])
            lines.append(f"- Suggested overlay region: {zone} ({edges:.1%} peak edge coverage).")
            frames = shot["frames"]
            low = np.median([frame["shadow_clip_fraction"] for frame in frames])
            high = np.median([frame["highlight_clip_fraction"] for frame in frames])
            lines.append(f"- Median near-clipped luma: {low:.1%} shadows, {high:.1%} highlights.")
            angles = [frame["horizon_estimate_deg"] for frame in frames
                      if frame["horizon_estimate_deg"] is not None]
            if angles:
                lines.append(f"- Detected line tilt: {min(angles):.1f}° to {max(angles):.1f}°; verify against the scene.")
        if shot["trim_window"]:
            start, end = (shot["trim_window"][key] for key in ("start_sec", "end_sec"))
            lines.append(f"- Suggested 4s trim: **{start:.3f}s–{end:.3f}s**.")
        if shot["graded_output"]:
            lines.append(f"- Graded output: `{shot['graded_output']}`.")
        for issue in shot["issues"]:
            lines.append(f"- **{issue['severity']} · {issue['check']}**: {issue['note']}")
        lines.append("")
    return "\n".join(lines)


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as media:
        for block in iter(lambda: media.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_review(path):
    if path is None:
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or any(
        not isinstance(entry, dict) or entry.get("status") not in ("clear", "unsafe")
        or not isinstance(entry.get("sha256"), str) or not re.fullmatch(r"[a-fA-F0-9]{64}", entry["sha256"])
        for entry in data.values()
    ):
        raise ValueError("Privacy review must map source paths to objects with status (clear or unsafe) and SHA-256")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, default=ROOT / "footage/raw",
                        help="local media file or directory (searched recursively; default footage/raw)")
    parser.add_argument("--report-dir", type=Path, default=ROOT / "qc/reports")
    parser.add_argument("--graded-dir", type=Path, default=ROOT / "footage/graded")
    parser.add_argument("--date", type=date.fromisoformat, default=date.today(), help="report date (YYYY-MM-DD)")
    parser.add_argument("--privacy-review", type=Path, help="JSON map of input-relative paths to status and SHA-256")
    args = parser.parse_args(argv)

    root = args.input.resolve()
    if not root.exists():
        parser.error(f"Input does not exist: {args.input}")
    base = root if root.is_dir() else root.parent
    graded_dir = args.graded_dir.resolve()
    media_paths = sorted(
        path for path in (root.rglob("*") if root.is_dir() else [root])
        if path.is_file() and path.suffix.lower() in VIDEOS | STILLS and not path.is_relative_to(graded_dir)
    )
    paths = [path for path in media_paths
             if not (path.suffix.lower() in VIDEOS and path.stem.lower().endswith("_ambient"))]
    if not paths:
        parser.error("No supported media files found")
    if any(path.suffix.lower() in VIDEOS for path in paths):
        for command in ("ffprobe", "ffmpeg"):
            if not shutil.which(command):
                parser.error(f"{command} is required for video")
    sources = [path.relative_to(base).as_posix() for path in paths]
    try:
        review = load_review(args.privacy_review)
        if set(review) - {path.relative_to(base).as_posix() for path in media_paths}:
            raise ValueError("Privacy review includes paths not present in this input")
        cv2.setNumThreads(2)
        models = face_models()
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    shots = []
    verified_hashes = {}
    for path, source in zip(paths, sources):
        entry = review.get(source)
        status = "pending"
        if entry:
            approved_hash = entry["sha256"].lower()
            try:
                matches = file_sha256(path) == approved_hash
            except OSError:
                matches = False
            if matches:
                status = entry["status"]
                verified_hashes[source] = approved_hash
        shot = inspect(path, source, models, status)
        if entry and status == "pending":
            add_issue(shot, "privacy_review_mismatch", "FIX",
                      "This source does not match its reviewed SHA-256. Review the entire current source "
                      "and record its new hash before exporting.")
        shots.append(shot)
    eligible_ids = Counter(shot["shot_id"] for shot in shots
                           if shot["kind"] == "video" and shot["verdict"] != "RESHOOT")
    failed = False
    for path, shot in zip(paths, shots):
        if shot["kind"] != "video" or shot["verdict"] == "RESHOOT":
            continue
        if shot["shot_id"] and eligible_ids[shot["shot_id"]] > 1:
            add_issue(shot, "duplicate_shot_id", "FIX",
                      "More than one usable take shares this ID. Choose one before grading; none were overwritten.")
            continue
        if shot["privacy_review"] != "clear" or not shot["shot_id"]:
            continue
        try:
            render(path, shot, graded_dir, verified_hashes[shot["source"]])
        except IncompleteGradeError as exc:
            failed = True
            print(f"{shot['source']}: {exc}", file=sys.stderr)
            shot["trim_window"] = None
            add_issue(shot, "graded_output", "FIX",
                      "Grade was shorter than expected. Download the complete original and rerun; "
                      "reshoot if the original is damaged.")
        except (ValueError, OSError) as exc:
            failed = True
            print(f"{shot['source']}: {str(exc).replace(str(path), shot['source'])}", file=sys.stderr)
            add_issue(shot, "graded_output", "FIX",
                      "Grade failed. Check that the download is complete, check FFmpeg and output "
                      "permissions, then rerun. Reshoot if the original cannot be decoded.")

    report = {
        "date": args.date.isoformat(),
        "counts": {status: sum(s["verdict"] == status for s in shots) for status in ("PASS", "FIX", "RESHOOT")},
        "shots": shots,
    }
    args.report_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{args.date}-qc"
    json_path = args.report_dir / f"{stem}.json"
    md_path = args.report_dir / f"{stem}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(report_markdown(report), encoding="utf-8")
    print(f"Reviewed {len(shots)} file(s): {report['counts']}")
    print(f"Reports: {json_path} and {md_path}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
