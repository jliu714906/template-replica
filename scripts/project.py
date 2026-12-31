"""Versioned video projects. Only open trusted local JSON files."""

import argparse, hashlib, json, os, re, shutil, subprocess, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
from studio import sample, probe, features

PLATFORMS = {k: [720, 1280] for k in ["抖音", "快手", "视频号", "小红书"]}
PLATFORMS["B站"] = [1280, 720]
PHOTOS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


def save(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def ff(*args):
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-filter_complex_threads",
            "2",
            *args,
        ],
        check=True,
    )


def duration(file):
    data = probe(file)
    return float(data["streams"][0].get("duration") or data["format"]["duration"])


def assess(file, seconds):
    if file.suffix.lower() in PHOTOS:
        with Image.open(file) as im:
            frame = np.asarray(
                ImageOps.exif_transpose(im).convert("RGB").resize((192, 108)), float
            )
        frames = [(0, frame)]
        length = seconds
    else:
        length = duration(file)
        frames = [(length * k, sample(file, length * k)) for k in (0.2, 0.5, 0.8)]

    def score(item):
        gray = item[1].mean(axis=2)
        return (
            np.abs(np.diff(gray)).mean() + gray.std() / 5 - abs(gray.mean() - 125) / 12
        )

    at, im = max(frames, key=score)
    d = min(length, seconds)
    return dict(
        seconds=d,
        offset=max(0, min(length - d, at - d / 2)),
        score=round(float(score((at, im))), 2),
        focus=0.5,
    ), np.array(features(im))


def init(a):
    style = dict(
        size=PLATFORMS[a.platform],
        platform=a.platform,
        seconds=3,
        voice="自然普通话",
        font="Noto Sans CJK SC",
        color="FFFFFF",
        saturation=1,
        ambient=0,
        fade=0,
    )
    if a.style:
        style.update(load(a.style))
        if a.platform_override:
            style.update(platform=a.platform, size=PLATFORMS[a.platform])
    shots = []
    seen = []
    skipped = []
    for file in sorted(
        a.folder.iterdir(),
        key=lambda x: [
            int(v) if v.isdigit() else v for v in re.split(r"(\d+)", x.name.lower())
        ],
    ):
        if file.suffix.lower() not in VIDEO | PHOTOS:
            continue
        shot, grid = assess(file, float(style["seconds"]))
        if (
            a.smart
            and shots
            and (shot["score"] < 0 or any(np.abs(grid - g).mean() < 4 for g in seen))
        ):
            skipped.append(file.name)
            continue
        shot["file"] = os.path.relpath(file, a.project.parent)
        shots.append(shot)
        seen.append(grid)
    if not shots:
        raise ValueError("没有支持的素材")
    if a.smart:
        shots.insert(
            0, shots.pop(max(range(len(shots)), key=lambda i: shots[i]["score"]))
        )
    save(
        a.project,
        dict(
            version=4,
            style=style,
            shots=shots,
            skipped=skipped,
            voice_file="",
            srt="",
            title=a.title,
            caption="",
            tags=["生活记录"],
            cover=1,
        ),
    )


def segment(src, s, style, cache):
    w, h = map(int, style["size"])
    n = max(1, round(float(s["seconds"]) * 30))
    photo = src.suffix.lower() in PHOTOS
    start = float(s["offset"])
    if not photo and start + n / 30 > duration(src) + 0.04:
        raise ValueError(f"{src.name} 长度不足，请调整入点或时长")
    key = [
        str(src),
        src.stat().st_mtime_ns,
        src.stat().st_size,
        s,
        style["size"],
        style["saturation"],
        style["fade"],
    ]
    path = cache / (
        hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest() + ".mov"
    )
    if path.exists():
        return path, True
    x = max(0, min(1, float(s["focus"])))
    vf = f"fps=30,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}:(iw-ow)*{x}:(ih-oh)/2,setsar=1"
    if photo:
        vf += f",zoompan=z='1+0.06*on/{n}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={n}:s={w}x{h}:fps=30"
    vf += f",eq=saturation={float(style['saturation'])},format=yuv420p,tpad=stop_mode=clone:stop_duration=1"
    fade = min(float(style["fade"]), n / 90)
    if fade > 0:
        vf += f",fade=in:d={fade},fade=out:st={n/30-fade}:d={fade}"
    has_audio = not photo and bool(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=index",
                "-of",
                "csv=p=0",
                src,
            ]
        ).strip()
    )
    extra = [] if has_audio else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        dst = Path(tmp) / "part.mov"
        ff(
            *([] if photo else ["-ss", str(start)]),
            "-i",
            src,
            *extra,
            "-map",
            "0:v:0",
            "-map",
            "0:a:0" if has_audio else "1:a:0",
            "-vf",
            vf,
            "-af",
            "apad",
            "-t",
            str(n / 30),
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            dst,
        )
        dst.replace(path)
    return path, False


def render(a):
    p = load(a.project)
    root = a.project.resolve().parent
    style = p["style"]
    out = a.output.resolve()
    cache = root / ".replica-cache"
    cache.mkdir(exist_ok=True)
    total = sum(max(1, round(float(s["seconds"]) * 30)) for s in p["shots"]) / 30
    extra = []
    volume = float(style["ambient"])
    mix = f"[0:a]volume={volume}[a]"
    if p["voice_file"]:
        voice = root / p["voice_file"]
        length = float(probe(voice)["format"]["duration"])
        if length > total * 1.08:
            raise ValueError("旁白超长超过 8%，请加长画面或精简旁白")
        extra = ["-i", voice]
        mix = f"[0:a]volume={volume}[bg];[1:a]atempo={max(1,length/total)},loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,apad,asplit[v][key];[bg][key]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=350[bed];[bed][v]amix=duration=first:normalize=0,alimiter=limit=0.95:latency=1[a]"
    out.mkdir(parents=True)
    parts = [segment((root / s["file"]).resolve(), s, style, cache) for s in p["shots"]]
    target = out / "video.mp4"
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        listing = Path(tmp) / "list.txt"
        listing.write_text(
            "".join(
                f"file '../{path.name}'\n" for path, _ in parts
            )
        )
        picture = ["-c:v", "copy"]
        if p["srt"]:
            sub = Path(tmp) / "captions.srt"
            shutil.copyfile(root / p["srt"], sub)
            shutil.copyfile(sub, out / sub.name)
            font = style["font"]
            color = style["color"]
            if not re.fullmatch(r"[\w .-]+", font) or not re.fullmatch(
                "[0-9a-fA-F]{6}", color
            ):
                raise ValueError("字幕样式无效")
            picture = [
                "-vf",
                f"subtitles={sub}:force_style='FontName={font},PrimaryColour=&H00{color[4:]}{color[2:4]}{color[:2]},FontSize=14,Outline=1,MarginV=28'",
                "-c:v",
                "libx264",
            ]
        ff(
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            listing,
            *extra,
            "-filter_complex",
            mix,
            "-map",
            "0:v:0",
            "-map",
            "[a]",
            *picture,
            "-t",
            str(total),
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            target,
        )
    cover = parts[int(p["cover"]) - 1][0]
    ff(
        "-ss",
        str(duration(cover) * 0.5),
        "-i",
        cover,
        "-frames:v",
        "1",
        out / "cover.jpg",
    )
    (out / "发布.md").write_text(
        f"# {p['title']}\n\n{p['caption']}\n\n" + " ".join("#" + x for x in p["tags"]),
        encoding="utf8",
    )
    save(out / "style.json", style)
    check = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-i",
            target,
            "-vf",
            "blackdetect=d=0.3,freezedetect=d=1.5",
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )
    streams = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", target]
        )
    )["streams"]
    times = {s["codec_type"]: float(s["duration"]) for s in streams}
    save(
        out / "report.json",
        dict(
            seconds=total,
            durations=times,
            reused=sum(hit for _, hit in parts),
            timing_ok=all(abs(times[k] - total) < 0.1 for k in ["audio", "video"]),
            review=[
                line
                for line in check.stderr.splitlines()
                if any(
                    word in line
                    for word in [
                        "black_start",
                        "freeze_start",
                        "max_volume",
                        "mean_volume",
                    ]
                )
            ],
        ),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    commands = cli.add_subparsers(required=True)
    new = commands.add_parser("init")
    new.add_argument("folder", type=Path)
    new.add_argument("project", type=Path)
    new.add_argument("--style", type=Path)
    new.add_argument("--title", default="我的日常")
    new.add_argument("--platform", choices=PLATFORMS)
    new.add_argument("--smart", action="store_true")
    new.set_defaults(run=init)
    build = commands.add_parser("render")
    build.add_argument("project", type=Path)
    build.add_argument("output", type=Path)
    build.set_defaults(run=render)
    args = cli.parse_args()
    if args.run == init:
        args.platform_override = bool(args.platform)
        args.platform = args.platform or "小红书"
    args.run(args)
