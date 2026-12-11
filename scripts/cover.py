# -*- coding: utf-8 -*-
"""第 6 步（可选）：出横竖两版封面。

复用 footage-polish 的 make_cover.py（rembg 抠图 + 科技背景 + 描边标题）。
没有装 footage-polish 时跳过即可，不影响成片。

注意：make_cover 依赖 Pillow / rembg，在本机要用带这些库的解释器跑
（我这台是 py -3.11），所以这里单独指定 --python。

用法：
    python scripts/cover.py --config h3config.json --title "一张照片|云端生成口播"
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h3lib  # noqa: E402


def crop_portrait(photo, ratio, out):
    """按比例裁出人像区域（原图是横构图时，竖版封面需要先裁）。ratio = 左,上,右,下 的百分比。"""
    from PIL import Image
    im = Image.open(photo)
    w, h = im.size
    l, t, r, b = [float(x) for x in ratio.split(",")]
    box = (int(w * l), int(h * t), int(w * r), int(h * b))
    im.crop(box).save(out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--project-dir")
    ap.add_argument("--title", required=True, help="主标题，用 | 分行")
    ap.add_argument("--subtitle", default="", help="副标题")
    ap.add_argument("--python", default="py -3.11", help="带 PIL/rembg 的解释器")
    ap.add_argument("--polish-dir", help="footage-polish 目录，默认读配置 cover.polish_dir")
    args = ap.parse_args()

    cfg = h3lib.load_config(args.config, args.project_dir)
    paths = h3lib.project_paths(cfg)
    proj = paths["project"]
    cover_cfg = cfg.get("cover") or {}

    polish = Path(args.polish_dir or cover_cfg.get("polish_dir") or
                  r"E:/自媒体/skills/footage-polish")
    maker = polish / "scripts" / "make_cover.py"
    if not maker.is_file():
        print(f"找不到 {maker}，跳过封面。需要封面请先装 footage-polish，"
              f"或在配置里用 cover.polish_dir 指定路径。", file=sys.stderr)
        return 0

    photo = Path(cover_cfg.get("portrait") or cfg.get("photo") or "")
    if not photo.is_file():
        print(f"封面人像不存在：{photo}", file=sys.stderr)
        return 1

    # 原照片是横构图时先裁人像，否则竖版封面里人像会被压得很小
    ratio = cover_cfg.get("crop")
    portrait = photo
    if ratio:
        portrait = paths["work"] / "_portrait_crop.png"
        portrait.parent.mkdir(parents=True, exist_ok=True)
        crop_portrait(photo, ratio, portrait)
        print(f"人像裁切 -> {portrait}")

    out = paths["clips"] / "封面.png"
    cmd = [*args.python.split(), str(maker),
           "--portrait", str(portrait), "--title", args.title,
           "--mode", cover_cfg.get("mode", "both"), "--out", str(out)]
    if args.subtitle:
        cmd += ["--subtitle", args.subtitle]
    if cover_cfg.get("no_cutout"):
        cmd.append("--no-cutout")

    print("生成封面…", flush=True)
    r = subprocess.run(cmd, cwd=str(polish), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print((r.stdout or "")[-800:], file=sys.stderr)
        print((r.stderr or "")[-800:], file=sys.stderr)
        return 1
    print((r.stdout or "")[-400:])
    for f in sorted(paths["clips"].glob("封面*.png")):
        print(f"  {f.name} {f.stat().st_size // 1024}KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
