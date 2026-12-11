# -*- coding: utf-8 -*-
"""第 2 步：把配音按接口单次上限切分，产出 分段清单.json。

H3 照片口播单次最长 15 秒，实际按 14 秒切（留余量）。
一段长配音切成 N 段后，各段的文案按字数比例分摊，字幕时间轴才不会错位。

用法：
    python scripts/split.py --config h3config.json
"""
import argparse
import math
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h3lib  # noqa: E402


def cut(src, out, start, seconds):
    """切音频。先 copy 快切；时长异常时退回重编码。"""
    h3lib.ffmpeg(["-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", str(src),
                  "-c", "copy", str(out)])
    got = h3lib.media_duration(out)
    if abs(got - seconds) > 0.8:  # copy 切点落在帧边界上可能偏长，重编码兜底
        h3lib.ffmpeg(["-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", str(src),
                      "-c:a", "libmp3lame", "-b:a", "160k", str(out)])
        got = h3lib.media_duration(out)
    return got


def split_text(text, parts):
    """按字数比例把一段文案分摊到 N 个镜头，尽量落在标点上。"""
    if parts <= 1:
        return [text]
    per = len(text) / parts
    out, cursor = [], 0
    for i in range(parts - 1):
        target = per * (i + 1)
        # 在目标位置附近找最近的标点，避免把句子劈开
        window = text[int(target) - 6:int(target) + 6]
        cut_at = None
        for off, ch in enumerate(window):
            if ch in "，。！？；：、,.!?;:":
                cut_at = int(target) - 6 + off + 1
                break
        cut_at = cut_at or int(target)
        cut_at = max(cut_at, cursor + 1)
        out.append(text[cursor:cut_at])
        cursor = cut_at
    out.append(text[cursor:])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--project-dir")
    ap.add_argument("--max-seconds", type=float, help="单段上限，默认读配置 split_at")
    args = ap.parse_args()

    cfg = h3lib.load_config(args.config, args.project_dir)
    paths = h3lib.project_paths(cfg)
    proj = paths["project"]
    limit = args.max_seconds or float(cfg["split_at"])

    voice_meta = h3lib.read_json(proj / "配音清单.json", default=[])
    if not voice_meta:
        print("缺 配音清单.json，先跑 scripts/tts.py", file=sys.stderr)
        return 1

    outdir = paths["segments_audio"]
    if outdir.exists():
        shutil.rmtree(outdir)  # 只清本 skill 自己生成的中间音频目录
    outdir.mkdir(parents=True, exist_ok=True)

    plan = []
    for item in voice_meta:
        src = proj / item["file"]
        base = Path(item["file"]).stem
        total = item["seconds"]
        text = item.get("text", "")
        if total <= limit:
            dst = outdir / f"{base}.mp3"
            shutil.copy2(src, dst)
            plan.append({"file": str(dst.relative_to(proj)).replace("\\", "/"),
                         "sec": round(total, 2), "src": base, "part": 1, "parts": 1,
                         "text": text})
            continue

        parts = math.ceil(total / limit)
        step = total / parts
        texts = split_text(text, parts)
        pos = 0.0
        for i in range(parts):
            # 最后一段吃到末尾，避免累计误差丢尾
            length = (total - pos) if i == parts - 1 else step
            dst = outdir / f"{base}_{i + 1}.mp3"
            got = cut(src, dst, pos, length)
            plan.append({"file": str(dst.relative_to(proj)).replace("\\", "/"),
                         "sec": round(got, 2), "src": base, "part": i + 1,
                         "parts": parts, "text": texts[i] if i < len(texts) else ""})
            pos += length

    h3lib.write_json(paths["plan"], plan)
    print(f"切分完成：{len(voice_meta)} 段配音 → {len(plan)} 个镜头")
    for p in plan:
        print(f"  {Path(p['file']).name:16s} {p['sec']:5.1f}s  ({p['src']} {p['part']}/{p['parts']})")
    print(f"总时长 {sum(p['sec'] for p in plan):.1f}s，清单写在 分段清单.json")
    print("下一步：python scripts/upload.py --config h3config.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
