# -*- coding: utf-8 -*-
"""第 0 步：在一个新目录里初始化口播项目。

建目录、写 h3config.json、留一份文案模板。之后按 tts → split → upload → generate → compose 顺序跑。

用法：
    python scripts/init.py --project-dir "E:/自媒体/新口播" --photo "D:/我的照片.jpg"
    python scripts/init.py --project-dir . --photo photo.jpg --resolution 608p --ratio 9:16
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h3lib  # noqa: E402

TEMPLATE = Path(__file__).resolve().parent.parent / "h3config.example.json"

SCRIPT_HINT = """（这是文案模板，直接改内容。每行一段，一行对应一段配音；
字幕不在这里做，成片是净片，字幕交给剪辑层）

做口播视频，最费劲的从来不是说话本身，而是架机器、调灯光、说错了再来一遍。
我把自己的一张正面照上传到云端，配上提前克隆好的声音，云端直接返回一段会说话的视频。
这套流程不需要本地显卡，按成片秒数计费，用多少算多少。
写文案、克隆音色、调接口、拿成片，四步串起来，一个人也能批量产出。
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-dir", required=True, help="项目目录，不存在会自动创建")
    ap.add_argument("--photo", required=True, help="本人正脸照片（横构图最佳）")
    ap.add_argument("--script", default="文案.txt", help="文案文件名")
    ap.add_argument("--voice", help="自己的克隆音色 id，不填要先在 h3config.json 里补（不能借用别人的）")
    ap.add_argument("--resolution", default="672p", choices=["608p", "672p"])
    ap.add_argument("--ratio", default="16:9", choices=["16:9", "9:16"])
    ap.add_argument("--force", action="store_true", help="已有配置也覆盖")
    args = ap.parse_args()

    proj = Path(args.project_dir).resolve()
    cfg_file = proj / h3lib.CONFIG_NAME
    if cfg_file.is_file() and not args.force:
        print(f"已存在 {cfg_file}，未覆盖（加 --force 可强制重写）")
        return 0

    proj.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    cfg["project_dir"] = "."
    cfg["photo"] = str(Path(args.photo).resolve())
    cfg["script"] = args.script
    cfg["resolution"] = args.resolution
    cfg["ratio"] = args.ratio
    if args.voice:
        cfg["voice_id"] = args.voice
    h3lib.write_json(cfg_file, cfg)

    script_file = proj / args.script
    if not script_file.is_file():
        script_file.write_text(SCRIPT_HINT, encoding="utf-8")

    for sub in ("配音", "分段音频", "成片", "合成中间"):
        (proj / sub).mkdir(exist_ok=True)

    print(f"项目已初始化：{proj}")
    print(f"  配置 {cfg_file.name}  照片 {Path(args.photo).name}")
    print(f"  文案 {script_file.name}（先改成你要讲的内容，每行一段）")
    print("\n第一次用先自检一遍环境（缺什么会直接告诉你去哪补）：")
    print("  python scripts/setup.py")
    print("\n接着按顺序跑：")
    for step, desc in [("tts.py", "文案→分段配音（扣少量积分）"),
                       ("split.py", "按 14 秒切分镜头（免费）"),
                       ("upload.py", "上传照片和音频（免费）"),
                       ("generate.py", "先报价，确认后加 --yes 才扣费"),
                       ("compose.py", "拼接成净片，无字幕（免费）")]:
        print(f"  python scripts/{step} --config {proj.as_posix()}/h3config.json   # {desc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
