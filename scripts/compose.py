# -*- coding: utf-8 -*-
"""最后一步：拼接镜头 + 对齐配音，出「口播净片」（无字幕）。

只做三件事：
1. 每段视频按「对应音频时长」trim —— H3 按整数秒补尾静音，不 trim 会累积音画偏移
2. 音轨用原始配音重新拼，丢掉 H3 自带音轨 —— 否则音画越走越歪
3. 逐段 concat 成一条完整视频，画面直接 copy 不二次编码（不掉画质）

**默认不烧字幕**。本 skill 只负责「照片 + 声音 → 会说话的视频」这一段，
字幕属于剪辑包装环节（footage-polish / 剪映 / 剪辑 skill），在那里做才能逐字高亮、随时改样式。

用法：
    python scripts/compose.py --config h3config.json            # 出净片（默认）
    python scripts/compose.py --config h3config.json --subs     # 保底：临时烧字幕
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h3lib  # noqa: E402

# 只在 --subs 保底模式下用到
DEFAULT_STYLE = {
    "font": "Microsoft YaHei",
    "font_size": 34,
    "color": "&H0000FFFF",
    "outline_color": "&H000000",
    "outline": 3,
    "margin_v": 42,
    "max_line_chars": 22,
}


def to_ts(t):
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")


def split_lines(text, max_chars):
    clauses = [p.strip() for p in re.split(r"(?<=[，。：；？！])", text) if p.strip()]
    lines, cur = [], ""
    for c in clauses:
        if len(cur) + len(c) <= max_chars:
            cur += c
        else:
            if cur:
                lines.append(cur)
            cur = c
    if cur:
        lines.append(cur)
    return lines or [text]


def build_srt(clips, style):
    max_chars = style.get("max_line_chars", 22)
    cues, idx = [], 0
    for text, ps, pe in clips:
        lines = split_lines(text, max_chars)
        total = sum(len(x) for x in lines) or 1
        span = max(pe - ps, 0.4)
        t = ps
        for line in lines:
            d = span * len(line) / total
            idx += 1
            cues.append((idx, t, t + d, line))
            t += d
    return cues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--project-dir")
    ap.add_argument("--out", default="口播净片.mp4")
    ap.add_argument("--subs", action="store_true",
                    help="保底模式：把文案烧成字幕（默认关闭，字幕请在剪辑层做）")
    ap.add_argument("--crf", default="18")
    args = ap.parse_args()

    cfg = h3lib.load_config(args.config, args.project_dir)
    paths = h3lib.project_paths(cfg)
    proj = paths["project"]
    style = {**DEFAULT_STYLE, **(cfg.get("subtitle") or {})}

    plan = h3lib.read_json(paths["plan"], default=[])
    if not plan:
        print("缺 分段清单.json", file=sys.stderr)
        return 1

    segs = []
    for item in plan:
        key = Path(item["file"]).stem
        video = paths["clips"] / f"{key}.mp4"
        audio = proj / item["file"]
        if not video.is_file():
            print(f"缺视频：{video}", file=sys.stderr)
            return 1
        if not audio.is_file():
            print(f"缺音频：{audio}", file=sys.stderr)
            return 1
        segs.append({"key": key, "video": video, "audio": audio,
                     "sec": h3lib.media_duration(audio), "text": item.get("text", "")})

    total = sum(s["sec"] for s in segs)
    print(f"{len(segs)} 个镜头，配音总长 {total:.2f}s")

    paths["work"].mkdir(parents=True, exist_ok=True)

    # 1) 视频逐段 trim 到配音时长后 concat（只编码一次）
    inputs, filters, labels = [], [], []
    for i, s in enumerate(segs):
        inputs += ["-i", str(s["video"])]
        filters.append(f"[{i}:v]trim=0:{s['sec']:.3f},setpts=PTS-STARTPTS[v{i}]")
        labels.append(f"[v{i}]")
    fc = ";".join(filters) + ";" + "".join(labels) + f"concat=n={len(segs)}:v=1:a=0[vout]"
    clean = paths["work"] / "clean.mp4"
    print("拼接画面…")
    h3lib.ffmpeg(inputs + ["-filter_complex", fc, "-map", "[vout]",
                           "-c:v", "libx264", "-crf", "16", "-preset", "medium",
                           "-pix_fmt", "yuv420p", str(clean)])
    print(f"  画面 {h3lib.media_duration(clean):.2f}s")

    # 2) 音轨：原始配音顺序拼接（丢 H3 音轨，保证音画同步）
    listf = paths["work"] / "audio_list.txt"
    listf.write_text("".join(f"file '{s['audio'].as_posix()}'\n" for s in segs), encoding="utf-8")
    voice = paths["work"] / "voice.m4a"
    h3lib.ffmpeg(["-f", "concat", "-safe", "0", "-i", str(listf),
                  "-c:a", "aac", "-b:a", "192k", str(voice)])
    print(f"  音轨 {h3lib.media_duration(voice):.2f}s")

    final = paths["clips"] / args.out

    if not args.subs:
        # 净片：画面直接 copy，不二次编码
        h3lib.ffmpeg(["-i", str(clean), "-i", str(voice), "-map", "0:v", "-map", "1:a",
                      "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                      "-shortest", str(final)])
    else:
        clips, t = [], 0.0
        for s in segs:
            clips.append((s["text"], t, t + s["sec"]))
            t += s["sec"]
        cues = build_srt(clips, style)
        srt = paths["work"] / "sub.srt"
        with open(srt, "w", encoding="utf-8") as f:
            for idx, a, b, txt in cues:
                f.write(f"{idx}\n{to_ts(a)} --> {to_ts(b)}\n{txt}\n\n")
        print(f"字幕 {len(cues)} 条")
        force = (f"FontName={style['font']},FontSize={style['font_size']},"
                 f"PrimaryColour={style['color']},OutlineColour={style['outline_color']},"
                 f"BorderStyle=1,Outline={style['outline']},Shadow=1,"
                 f"Alignment=2,MarginV={style['margin_v']}")
        h3lib.ffmpeg(["-i", str(clean), "-i", str(voice),
                      "-vf", f"subtitles=sub.srt:force_style='{force}'",
                      "-map", "0:v", "-map", "1:a",
                      "-c:v", "libx264", "-crf", args.crf, "-preset", "medium",
                      "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                      "-shortest", str(final)], cwd=str(paths["work"]))

    print(f"\n完成：{final}")
    print(f"  {h3lib.media_duration(final):.2f}s / {final.stat().st_size // 1024}KB")
    if not args.subs:
        print("  这是净片（画面+配音，无字幕）。字幕交给剪辑层：footage-polish / 剪映 / 剪辑 skill")
    return 0


if __name__ == "__main__":
    sys.exit(main())
