# -*- coding: utf-8 -*-
"""第 3 步：上传照片与分段音频，拿 asset_id（上传免费，但要 review_hash 二次确认）。

产物：素材asset.json
    {"_image": "<照片 asset_id>", "01.mp3": "<音频 asset_id>", ...}
已上传过的自动跳过，可反复跑。

用法：
    python scripts/upload.py --config h3config.json
    python scripts/upload.py --config h3config.json --reupload   # 强制重传
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h3lib  # noqa: E402


def upload_one(cli, slug, path, kind):
    """两步上传：先拿 review_hash，再带 confirm 确认。返回 asset_id 或 None。"""
    r1 = h3lib.run_cli(["api", "upload", slug, "--file", str(path), "--kind", kind], cli=cli)

    # 已经传过时平台可能直接返回 asset，不弹 review
    direct = (r1.get("data") or {}).get("result", {}).get("asset_id")
    if direct:
        return direct

    review = (r1.get("details") or {}).get("review_hash")
    if not review:
        print(f"    取 review_hash 失败：{str(r1)[:300]}", file=sys.stderr)
        return None

    r2 = h3lib.run_cli(["api", "upload", slug, "--file", str(path),
                        "--kind", kind, "--confirm", review], cli=cli)
    return (r2.get("data") or {}).get("result", {}).get("asset_id")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--project-dir")
    ap.add_argument("--photo", help="照片路径，默认读配置 photo")
    ap.add_argument("--reupload", action="store_true", help="忽略缓存强制重传")
    args = ap.parse_args()

    cfg = h3lib.load_config(args.config, args.project_dir)
    paths = h3lib.project_paths(cfg)
    proj = paths["project"]
    cli = h3lib.find_cli()
    slug = cfg["slug"]

    assets = {} if args.reupload else h3lib.read_json(paths["assets"], default={})

    # 1) 形象照片
    photo = Path(args.photo) if args.photo else Path(cfg.get("photo") or "")
    if not str(photo) or not photo.is_file():
        print(f"形象照片不存在：{photo or '(未配置 photo)'}", file=sys.stderr)
        return 1
    if "_image" not in assets:
        print(f"[照片] {photo.name}", flush=True)
        aid = upload_one(cli, slug, photo, "image")
        if not aid:
            print("  失败", file=sys.stderr)
            return 1
        assets["_image"] = aid
        h3lib.write_json(paths["assets"], assets)
        print(f"  -> {aid}", flush=True)
    else:
        print(f"[照片] 已上传 {assets['_image']}")

    # 2) 分段音频
    plan = h3lib.read_json(paths["plan"], default=[])
    if not plan:
        print("缺 分段清单.json，先跑 scripts/split.py", file=sys.stderr)
        return 1

    fail = 0
    for item in plan:
        p = proj / item["file"]
        name = p.name
        if name in assets:
            continue
        print(f"[音频] {name} ({item['sec']}s)", flush=True)
        aid = upload_one(cli, slug, p, "audio")
        if aid:
            assets[name] = aid
            h3lib.write_json(paths["assets"], assets)
            print(f"  -> {aid}", flush=True)
        else:
            fail += 1
            print("  失败", file=sys.stderr)

    missing = [Path(i["file"]).name for i in plan if Path(i["file"]).name not in assets]
    print(f"\n素材就绪：照片 1 + 音频 {len(plan) - len(missing)}/{len(plan)}")
    if missing:
        print("缺：" + ", ".join(missing), file=sys.stderr)
        return 1
    print("下一步：python scripts/generate.py --config h3config.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
