"""Reference-only storyboard, reusable templates and batch conformance."""

import argparse, json, subprocess, sys, os, re
from pathlib import Path
from fractions import Fraction
from PIL import Image
import numpy as np

video = [sys.executable, Path(__file__).with_name("video.py")]


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf8")


def probe(path):
    return json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                path,
            ]
        )
    )


def sample(path, t):
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            str(t),
            "-i",
            path,
            "-frames:v",
            "1",
            "-vf",
            "scale=192:108",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "-",
        ]
    )
    if not raw and t:
        return sample(path, 0)
    return np.frombuffer(raw, dtype=np.uint8).reshape(108, 192, 3).astype(float)


def features(im):
    grid = im.reshape(3, 36, 3, 64, 3).mean(axis=(1, 3))
    return np.round(grid.flatten(), 1).tolist()


def ends(p):
    return [s["start"] for s in p["shots"][1:]] + [p["duration"]]


def analyze(ref, folder):
    path = folder / "template.json"
    subprocess.run(video + ["analyze", ref, path], check=True)
    p = json.loads(path.read_text())
    rows = [
        "<!doctype html><meta charset=utf-8><title>分镜表</title><style>body{background:#131722;color:white;font:16px system-ui;margin:4%}img{width:31%;vertical-align:top}section{padding:12px;background:#222838;margin-bottom:20px}</style>",
        f"<h1>分镜表 · {len(p['shots'])} 镜</h1><p>{p['width']} × {p['height']}　{p['duration']:.2f} 秒　每镜展示前、中、后三帧</p>",
    ]
    for i, (s, end) in enumerate(zip(p["shots"], ends(p)), 1):
        d = end - s["start"]
        ims = [sample(ref, s["start"] + d * k) for k in (0.12, 0.5, 0.85)]
        s["grid"] = features(ims[1])
        delta = np.mean(np.abs(ims[2] - ims[0]))
        light = ims[2].mean() - ims[0].mean()
        hint = (
            "变亮"
            if light > 35
            else "变暗" if light < -35 else "变化较小" if delta < 10 else "画面有变化"
        )
        s["brief"] = (
            f"准备 {d:.2f} 秒，参考第 {i} 镜的主体位置和动作，前后各留半秒。{hint}。"
        )
        rows.append(f"<section><h2>#{i:02}　{s['start']:.2f} – {end:.2f} s</h2>")
        for j, im in enumerate(ims):
            name = f"{i:03}-{j}.jpg"
            ratio = p["width"] / p["height"]
            Image.fromarray(im.astype("uint8")).resize(
                (int(320 * min(1, ratio)), int(320 * min(1, 1 / ratio)))
            ).save(folder / name)
            rows.append(f'<img src="{name}">')
        rows.append(f"<p>{s['brief']}</p></section>")
    save(path, p)
    (folder / "index.html").write_text("\n".join(rows), encoding="utf8")
    return p


def make(p, clips, out):
    out.mkdir()
    files = sorted(
        [
            f
            for f in clips.iterdir()
            if f.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
        ],
        key=lambda f: [
            int(x) if x.isdigit() else x for x in re.split(r"(\d+)", f.name.lower())
        ],
    )
    pool = {}
    for f in files:
        info = probe(f)
        if info["streams"]:
            duration = float(info["format"]["duration"])
            pool[f] = (duration, np.array(features(sample(f, duration / 2))))
    warnings = []
    for i, (s, end) in enumerate(zip(p["shots"], ends(p)), 1):
        d = end - s["start"]
        if not pool:
            s["file"] = ""
            warnings.append(f"缺第 {i} 镜，{d:.2f} 秒")
            continue
        grid = np.array(s["grid"])

        def cost(f):
            length, colors = pool[f]
            return np.abs(colors - grid).mean() + 100 * max(0, 1 - length / d)

        f = next(iter(pool)) if args.ordered else min(pool, key=cost)
        length, colors = pool.pop(f)
        s["file"] = os.path.relpath(f, out)
        s["offset"] = max(0, (length - d) / 2)
        if length < d:
            warnings.append(f"第 {i} 镜素材将循环")
        if args.tone:
            s["brightness"] = round(
                float(np.clip((grid.mean() - colors.mean()) / 255, -0.12, 0.12)), 3
            )
    save(out / "edit.json", p)
    report = {"提示": warnings, "未用素材": [f.name for f in pool]}
    if all(s["file"] for s in p["shots"]):
        target = out / "result.mp4"
        subprocess.run(
            video
            + ["render", out / "edit.json", target]
            + (["--audio", args.audio] if args.audio else []),
            check=True,
        )
        v = probe(target)["streams"][0]
        fps = Fraction(p["fps"])
        report["规格通过"] = (
            int(v["nb_frames"]) == round(p["duration"] * fps)
            and (v["width"], v["height"]) == (p["width"], p["height"])
            and Fraction(v["avg_frame_rate"]) == fps
        )
        report["各镜中帧分区颜色平均绝对差_0至255"] = [
            round(
                float(
                    np.abs(
                        np.array(s["grid"])
                        - features(sample(target, (s["start"] + e) / 2))
                    ).mean()
                ),
                1,
            )
            for s, e in zip(p["shots"], ends(p))
        ]
    save(out / "report.json", report)
    print(out, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path, help="参考视频或 template.json")
    parser.add_argument("project", type=Path)
    g = parser.add_mutually_exclusive_group()
    g.add_argument("--clips", type=Path)
    g.add_argument("--batch", type=Path)
    parser.add_argument("--ordered", action="store_true")
    parser.add_argument("--tone", action="store_true")
    parser.add_argument("--audio", type=Path)
    args = parser.parse_args()
    args.project.mkdir(parents=True)
    if args.source.suffix.lower() == ".json":
        plan = json.loads(args.source.read_text(encoding="utf8"))
        save(args.project / "template.json", plan)
    else:
        plan = analyze(args.source, args.project)
    if args.clips:
        make(plan, args.clips, args.project / "cut")
    if args.batch:
        for folder in sorted(args.batch.iterdir()):
            if folder.is_dir() and folder.resolve() != args.project.resolve():
                make(
                    json.loads(json.dumps(plan)),
                    folder,
                    args.project / ("cut-" + folder.name),
                )
