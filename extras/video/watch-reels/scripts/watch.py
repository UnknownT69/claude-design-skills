#!/usr/bin/env python3
"""Turn an Instagram reel (or any yt-dlp link, or a video file) into things Claude can read:
timestamped frames, stamped contact sheets, a transcript, pacing figures and the caption.

Usage: watch.py URL_OR_FILE [more...] [--lang en] [--max-frames 40] [--quality base|small]
                            [--no-transcript] [--out DIR]

The first run installs its own tools in ~/.cache/watch-reels. Nothing else on the computer
is changed. Works on macOS, Windows and Linux.

Based on watch-instagram by Ramil Farzaliyev (MIT):
https://github.com/farzaliyevramil/watch-instagram
"""

import argparse
import datetime
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import urllib.request
from pathlib import Path

CACHE = Path.home() / ".cache/watch-reels"
VENV = CACHE / "venv"
VENV_PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
PACKAGES = ["yt-dlp[default]", "sherpa-onnx", "imageio-ffmpeg", "numpy", "pillow"]
MODEL_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{}.tar.bz2"
DEFAULT_ROOT = Path.home() / "Downloads/watch-reels"
VIDEO_EXTS = {".mp4", ".webm", ".mkv", ".mov", ".m4v"}
LOGIN_HINTS = ("login required", "log in", "rate-limit", "rate limit", "not available",
               "private", "cookies", "401", "403")
NETWORK_HINTS = ("tunnel connection failed", "proxyerror", "unable to connect to proxy",
                 "failed to resolve", "getaddrinfo", "network is unreachable")
FFMPEG = "ffmpeg"


def die(msg, code=1):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def bootstrap():
    """Re-run inside a private environment, creating it the first time."""
    if Path(sys.prefix).resolve() == VENV.resolve():
        return
    ready = VENV / "ready"
    if not ready.exists():
        if sys.version_info < (3, 10):
            die("Python 3.10 or newer is needed. Get it from https://www.python.org/downloads/")
        print("First run: installing tools (a minute or two)...", file=sys.stderr)
        subprocess.run([sys.executable, "-m", "venv", "--clear", str(VENV)], check=True)
        # fetch the speech model while the tools install, to shorten the first run
        speech = threading.Thread(target=prefetch_model, daemon=True)
        speech.start()
        install()
        speech.join()
        ready.touch()
    sys.exit(subprocess.run([str(VENV_PY), str(Path(__file__).resolve()), *sys.argv[1:]]).returncode)


def prefetch_model():
    try:
        get_model("base")
    except Exception:  # tried again when it's needed
        pass


def install():
    p = subprocess.run([str(VENV_PY), "-m", "pip", "install", "--quiet", "--upgrade", *PACKAGES])
    if p.returncode:
        die("Could not install the tools. Check the internet connection and try again.")


def run(cmd, check=True):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        tail = "\n".join((p.stderr or p.stdout).strip().splitlines()[-15:])
        die(f"{Path(cmd[0]).name} failed (exit {p.returncode}):\n{tail}")
    return p


def find_ffmpeg():
    """Use the installed ffmpeg, or the one that comes with imageio-ffmpeg."""
    global FFMPEG
    if shutil.which("ffmpeg"):
        return
    import imageio_ffmpeg
    exe = VENV_PY.parent / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if not exe.exists():
        shutil.copy(imageio_ffmpeg.get_ffmpeg_exe(), exe)
    FFMPEG = str(exe)


def fmt_t(seconds):
    m, s = divmod(max(seconds, 0), 60)
    return f"{int(m):02d}:{s:04.1f}"


def fmt_n(n):
    if n is None:
        return None
    for div, suf in ((1e6, "M"), (1e3, "k")):
        if n >= div:
            return f"{n / div:.1f}{suf}"
    return str(n)


# ---------------------------------------------------------------- download

def workdir_for(source, root):
    m = re.search(r"/(?:reels?|p|tv|stories/[^/]+)/([A-Za-z0-9_-]+)", source)
    if m:
        return root / m.group(1)
    return root / ("link-" + hashlib.sha1(source.encode()).hexdigest()[:10])


def download(url, media_dir):
    existing = [p for p in media_dir.glob("*") if p.suffix.lower() in VIDEO_EXTS]
    if existing:
        print(f"(using already-downloaded media in {media_dir})", file=sys.stderr)
        return
    media_dir.mkdir(parents=True, exist_ok=True)
    cmd = [str(VENV_PY), "-m", "yt_dlp", "--no-progress", "--write-info-json",
           "-f", "bv*[height<=1280]+ba/b[height<=1280]/bv*+ba/b", "--merge-output-format", "mp4",
           "-P", str(media_dir), "-o", "%(playlist_index|1)s-%(id)s.%(ext)s"]
    if FFMPEG != "ffmpeg":
        cmd += ["--ffmpeg-location", FFMPEG]
    p = run(cmd + [url], check=False)
    if p.returncode == 0:
        return
    err = "\n".join(p.stderr.strip().splitlines()[-8:])
    low = err.lower()
    if any(h in low for h in NETWORK_HINTS):
        die(f"This machine can't reach that site.\n{err}", 4)
    if "no video" in low:
        die(f"This post has no video (photo-only post).\n{err}", 3)
    if any(h in low for h in LOGIN_HINTS):
        die("The site refused the download. The post is private or needs a login, the site is "
            f"limiting requests, or the link is wrong or deleted.\n{err}", 2)
    die(f"yt-dlp could not download this link. Try again with --update.\n{err}")


def load_infos(media_dir):
    post, items = None, []
    for f in sorted(media_dir.glob("*.info.json")):
        try:
            info = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if info.get("_type") == "playlist":
            post = info
        else:
            items.append(info)
    items.sort(key=lambda i: i.get("playlist_index") or 1)
    return post, items


def media_file_for(media_dir, info):
    for p in sorted(media_dir.glob(f"*-{glob.escape(info['id'])}.*")):
        if p.suffix.lower() in VIDEO_EXTS:
            return p
    return None


# ---------------------------------------------------------------- frames

def probe(video):
    """Length, size and whether there is sound, read from ffmpeg (no ffprobe needed)."""
    text = run([FFMPEG, "-hide_banner", "-i", str(video)], check=False).stderr
    if not re.search(r"Stream #.*Video:", text):
        die(f"No video found in {video}")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    duration = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0
    return duration, bool(re.search(r"Stream #.*Audio:", text))


def scene_changes(video, threshold=0.3):
    p = run([FFMPEG, "-hide_banner", "-nostats", "-i", str(video), "-an",
             "-vf", f"scale=320:-2,select='gt(scene,{threshold})',showinfo",
             "-f", "null", "-"], check=False)
    return [float(t) for t in re.findall(r"pts_time:([\d.]+)", p.stderr)]


def pick_times(video, duration, max_frames):
    """One frame just after each cut, the first and last frame, even fill between, capped."""
    if duration <= 0:
        return [0.0], []
    end = max(duration - 0.3, 0.0)
    times = {min(0.3, end), end}
    cuts = scene_changes(video)
    times.update(min(t + 0.3, end) for t in cuts)
    times.update(t for t in (1.0, 2.0, 3.0) if t < end)  # look closely at the hook
    step = max(duration / min(max_frames, 16), 2.0)
    for k in range(1, int(duration / step) + 1):
        t = k * step
        if t < end and all(abs(t - x) > step / 2 for x in times):
            times.add(t)
    picked = []
    for t in sorted(times):
        if not picked or t - picked[-1] >= 0.5:
            picked.append(t)
    if len(picked) > max_frames:
        idx = [round(i * (len(picked) - 1) / (max_frames - 1)) for i in range(max_frames)]
        picked = [picked[i] for i in sorted(set(idx))]
    return picked, cuts


def extract_frames(video, times, frames_dir):
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob("*.jpg"):
        old.unlink()
    out = []
    scale = "scale='if(gt(iw,ih),960,-2)':'if(gt(iw,ih),-2,960)'"
    for i, t in enumerate(times, 1):
        m, s = divmod(int(t), 60)
        path = frames_dir / f"{i:02d}_{m:02d}m{s:02d}s.jpg"
        run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.2f}",
             "-i", str(video), "-frames:v", "1", "-vf", scale, "-q:v", "3", str(path)])
        if path.exists():
            out.append((t, path))
    return out


def contact_sheet(frames, path):
    """All frames on one image, left to right then down, each stamped with its time."""
    from PIL import Image, ImageDraw, ImageFont
    if not frames:
        return None
    images = [Image.open(p).convert("RGB") for _, p in frames]
    w, h = images[0].size
    cols = min(4 if h >= w else 3, len(images))
    tw = 300 if h >= w else 400
    th = round(tw * h / w)
    rows = -(-len(images) // cols)
    sheet = Image.new("RGB", (cols * (tw + 8) - 8, rows * (th + 8) - 8), "white")
    draw, font = ImageDraw.Draw(sheet), ImageFont.load_default(size=22)
    for i, ((t, _), im) in enumerate(zip(frames, images)):
        x, y = i % cols * (tw + 8), i // cols * (th + 8)
        sheet.paste(im.resize((tw, th)), (x, y))
        draw.rectangle((x, y, x + 82, y + 28), fill="black")
        draw.text((x + 5, y + 1), fmt_t(t), fill="yellow", font=font)
    sheet.save(path, quality=88)
    return path


# ---------------------------------------------------------------- transcript

def get_model(size):
    name = f"sherpa-onnx-whisper-{size}"
    model = CACHE / name
    if not (model / f"{size}-tokens.txt").exists():
        print(f"First run: downloading the {size} speech model...", file=sys.stderr)
        CACHE.mkdir(parents=True, exist_ok=True)
        archive = CACHE / f"{name}.part"
        urllib.request.urlretrieve(MODEL_URL.format(name), archive)
        with tarfile.open(archive) as t:
            keep = [m for m in t.getmembers() if m.name.endswith((".int8.onnx", "tokens.txt"))]
            # tokens last: its presence marks a complete model
            for m in sorted(keep, key=lambda m: m.name.endswith("tokens.txt")):
                t.extract(m, CACHE, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
        archive.unlink()
    return model


def split_speech(audio, rate):
    """Cut the sound at pauses, so each line gets its own time. Skips silence, which makes
    Whisper invent words. Returns (start, end) in samples; every piece is 12s or less."""
    import numpy as np
    hop = rate // 20
    n = len(audio) // hop
    if not n:
        return []
    level = np.sqrt((audio[:n * hop].reshape(n, hop) ** 2).mean(axis=1))
    quiet = level < max(0.004, 0.08 * float(np.percentile(level, 95)))
    pieces, i = [], 0
    while i < n:
        if quiet[i]:
            i += 1
            continue
        start, end = i, None
        for k in range(start + 50, min(start + 240, n)):  # 2.5s to 12s long
            if quiet[k:k + 6].all():  # a pause of 0.3s
                end = k
                break
        if end is None:  # no pause, for example music underneath
            stop = min(start + 240, n)
            end = n if stop == n else start + 120 + int(np.argmin(level[start + 120:stop]))
        pieces.append((max(start - 2, 0) * hop, min(end + 3, n) * hop))
        i = end
    return pieces


def transcribe(video, lang, size):
    """Returns the language and a list of (start, end, text)."""
    import numpy as np
    import sherpa_onnx
    rate = 16000
    raw = subprocess.run([FFMPEG, "-v", "error", "-i", str(video), "-vn", "-ac", "1",
                          "-ar", str(rate), "-f", "f32le", "-"], capture_output=True).stdout
    audio = np.frombuffer(raw, dtype=np.float32)
    pieces = split_speech(audio, rate)
    if not pieces:
        return lang, []
    model = get_model(size)

    def recogniser(language):
        return sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(model / f"{size}-encoder.int8.onnx"),
            decoder=str(model / f"{size}-decoder.int8.onnx"),
            tokens=str(model / f"{size}-tokens.txt"),
            language=language, num_threads=min(4, os.cpu_count() or 1))

    def hear(rec, part):
        stream = rec.create_stream()
        stream.accept_waveform(rate, part)
        rec.decode_stream(stream)
        return stream.result

    if lang == "auto":
        # settle the language once, or short lines can each come out in a different one
        first = hear(recogniser(""), audio[pieces[0][0]:pieces[0][0] + 25 * rate])
        lang = (getattr(first, "lang", "") or "").strip("<|>") or "auto"
    rec = recogniser("" if lang == "auto" else lang)
    lines = []
    for a, b in pieces:
        text = hear(rec, audio[a:b]).text.strip()
        if text:
            lines.append((a / rate, b / rate, text))
    return lang, lines


def is_words(text):
    """False for sound labels such as (Music) and [Applause]."""
    return not re.fullmatch(r"\W*[\(\[♪*].*[\)\]♪*]\W*", text)


def write_srt(lines, path):
    def t(x):
        ms = round(x * 1000)
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    path.write_text("\n".join(f"{i}\n{t(a)} --> {t(b)}\n{x}\n"
                              for i, (a, b, x) in enumerate(lines, 1)), encoding="utf-8")


# ---------------------------------------------------------------- pacing

def pacing(duration, cuts, lines):
    """Measured facts for judging a reel's edit."""
    edges = [0.0, *cuts, duration]
    shots = [(a, b) for a, b in zip(edges, edges[1:]) if b - a > 0.05]
    out = [f"- {len(shots)} shots, {duration / len(shots):.1f}s each on average" if len(shots) > 1
           else "- One continuous shot, no cuts"]
    if len(shots) > 1:
        a, b = max(shots, key=lambda x: x[1] - x[0])
        out.append(f"- First cut at {cuts[0]:.1f}s, {sum(c <= 3 for c in cuts)} cuts in the first 3s")
        out.append(f"- Longest shot: {b - a:.1f}s, from {fmt_t(a)} to {fmt_t(b)}")
        third = duration / 3
        counts = [sum(k * third <= c < (k + 1) * third for c in cuts) for k in range(3)]
        out.append(f"- Cuts in the opening, middle and final third: {counts[0]}, {counts[1]}, {counts[2]}")
    spoken = [x for x in lines if is_words(x[2])]
    if spoken:
        words = sum(len(x[2].split()) for x in spoken)
        talk = sum(b - a for a, b, _ in spoken)
        out.append(f"- First words at {spoken[0][0]:.1f}s; {words} words, "
                   f"{words / talk * 60:.0f} a minute while talking")
        out.append(f"- Talking for {min(talk / duration, 1) * 100:.0f}% of the reel")
    return out


# ---------------------------------------------------------------- report

def header_lines(source, workdir, meta, n_videos):
    out = []
    who = meta.get("channel") or meta.get("uploader_id") or meta.get("uploader")
    name = meta.get("uploader")
    title = f"@{who}" if who else "Video"
    if name and name != who:
        title += f" ({name})"
    out.append(f"# {title}")
    out.append(f"Source: {meta.get('webpage_url') or source}")
    out.append(f"Saved in: {workdir}")
    facts = []
    if meta.get("timestamp"):
        posted = datetime.datetime.fromtimestamp(meta["timestamp"], datetime.timezone.utc)
        facts.append("Posted " + posted.strftime("%Y-%m-%d %H:%M UTC"))
    elif meta.get("upload_date"):
        d = meta["upload_date"]
        facts.append(f"Posted {d[:4]}-{d[4:6]}-{d[6:]}")
    for key, label in (("view_count", "views"), ("like_count", "likes"),
                       ("comment_count", "comments")):
        if meta.get(key) is not None:
            facts.append(f"{fmt_n(meta[key])} {label}")
    if n_videos > 1:
        facts.append(f"{n_videos} videos in this post")
    if facts:
        out.append(" · ".join(facts))
    caption = (meta.get("description") or "").strip()
    out += ["", "## Caption", caption if caption else "(no caption)"]
    comments = [c for c in meta.get("comments") or [] if (c.get("text") or "").strip()]
    if comments:
        out += ["", f"## Comments (sample of {len(comments[:10])} that Instagram returned without a login)"]
        for c in comments[:10]:
            text = " ".join(c["text"].split())
            out.append(f"- @{c.get('author') or '?'}: {text[:200]}{'…' if len(text) > 200 else ''}")
    return out


def watch(source, args):
    local = Path(source).expanduser()
    if local.is_file():
        workdir = args.out / f"local-{re.sub(r'[^A-Za-z0-9_-]+', '_', local.stem)[:40]}"
        workdir.mkdir(parents=True, exist_ok=True)
        meta, videos = {"webpage_url": str(local)}, [local]
    else:
        if not re.match(r"https?://", source):
            die(f"Not a link or an existing file: {source}")
        workdir = workdir_for(source, args.out)
        media_dir = workdir / "media"
        download(source, media_dir)
        post, items = load_infos(media_dir)
        videos = [f for f in (media_file_for(media_dir, i) for i in items) if f]
        if not videos:
            die(f"Download finished but no video file was found in {media_dir}")
        meta = dict(items[0]) if items else {}
        if post:
            meta.update({k: v for k, v in post.items() if v is not None and k != "_type"})

    report = header_lines(source, workdir, meta, len(videos))
    for n, video in enumerate(videos, 1):
        item_dir = workdir if len(videos) == 1 else workdir / f"video{n}"
        item_dir.mkdir(parents=True, exist_ok=True)
        duration, has_audio = probe(video)
        times, cuts = pick_times(video, duration, args.max_frames)
        frames = extract_frames(video, times, item_dir / "frames")
        for old in item_dir.glob("contact_sheet*.jpg"):
            old.unlink()
        # 12 to a sheet, so on-screen text stays readable
        sheets = [contact_sheet(frames[i:i + 12], item_dir / f"contact_sheet_{i // 12 + 1}.jpg")
                  for i in range(0, len(frames), 12)]

        lang, lines, note = args.lang, [], None
        if args.no_transcript:
            note = "(skipped)"
        elif not has_audio:
            note = "(no audio track)"
        else:
            try:
                lang, lines = transcribe(video, args.lang, args.quality)
                note = None if lines else "(no speech found)"
            except Exception as e:  # the frames are still worth having
                note = f"(speech could not be transcribed: {e})"

        label = f"Video {n} of {len(videos)}" if len(videos) > 1 else "Video"
        report += ["", f"## {label}: {duration:.1f}s, audio: {'yes' if has_audio else 'no'}",
                   f"File: {video}"]
        report += [f"Contact sheet {i} of {len(sheets)} (left→right, top→bottom): {p}"
                   for i, p in enumerate(sheets, 1)]
        report += ["", "### Pacing", *pacing(duration, cuts, lines)]
        report += ["", "### Timeline (frames, with what was said from that point)"]
        events = [(t, 1, f"[{fmt_t(t)}] frame: {p}") for t, p in frames]
        events += [(a, 0, f'[{fmt_t(a)}] said: "{x}"' if is_words(x) else f"[{fmt_t(a)}] sound: {x}")
                   for a, _, x in lines]
        report += [e[2] for e in sorted(events)]
        report += ["", f"### Transcript (machine-made, {args.quality} model, language: {lang})"]
        report += [note] if note else [" ".join(x for *_, x in lines if is_words(x)) or "(no speech found)"]
        if any(is_words(x) for *_, x in lines):
            srt = item_dir / "subtitles.srt"
            write_srt([x for x in lines if is_words(x[2])], srt)
            report.append(f"Subtitles: {srt}")

    text = "\n".join(report) + "\n"
    (workdir / "report.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"Report saved: {workdir / 'report.md'}\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sources", nargs="+", metavar="URL_OR_FILE", help="one or more links or video files")
    ap.add_argument("--lang", default="auto", help="spoken language: auto (default), en, ar, so, ...")
    ap.add_argument("--max-frames", type=int, default=40,
                    help="most frames per video (default 40); short, slow clips use fewer")
    ap.add_argument("--out", type=Path, default=DEFAULT_ROOT, help=f"output folder (default {DEFAULT_ROOT})")
    ap.add_argument("--no-transcript", action="store_true", help="skip the speech")
    ap.add_argument("--quality", choices=["base", "small"], default="base",
                    help="speech model: base is quick, small is slower and more accurate")
    ap.add_argument("--update", action="store_true", help="update yt-dlp and the other tools first")
    args = ap.parse_args()
    args.max_frames = max(args.max_frames, 2)
    if args.update:
        install()
    find_ffmpeg()
    code = 0
    for source in args.sources:
        try:
            watch(source, args)
        except SystemExit as e:  # one bad link shouldn't stop the others
            if len(args.sources) > 1:
                print(f"Skipped: {source}", file=sys.stderr)
            code = e.code or 1
    sys.exit(code)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    bootstrap()
    main()
