# -*- coding: utf-8 -*-
"""第 1 步：文案 → 分段配音（92K 克隆音色）。

按「空行或换行」切段，逐段合成 mp3。一段配音对应成片里的一个语义段落，
后续会被切成若干 <=15 秒的镜头。

用法：
    python scripts/tts.py --config h3config.json
    python scripts/tts.py --script 文案.txt --project-dir . --voice <id> --force
"""
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h3lib  # noqa: E402

MAX_BLOCK_CHARS = 200  # 单块上限，超过再按句切，避免一次 TTS 太长发散


def split_blocks(text):
    """文案切块：先按空行/换行分段，超长段落再按句号切。

    每块 = 一段配音 = 成片里一个字幕段落。保持语义完整，不要按固定字数硬切。
    """
    text = text.replace("\r\n", "\n").strip()
    paras = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    blocks = []
    for para in paras:
        if len(para) <= MAX_BLOCK_CHARS:
            blocks.append(para)
            continue
        buf = ""
        for s in re.split(r"(?<=[。！？；])", para):
            if not s:
                continue
            if len(buf) + len(s) > MAX_BLOCK_CHARS and buf:
                blocks.append(buf.strip())
                buf = ""
            buf += s
        if buf.strip():
            blocks.append(buf.strip())
    return blocks


def synth(text, out_mp3, voice, cli):
    """quote -> create -> status -> result(wav) -> 转 mp3。平台只收 format=wav。"""
    with tempfile.TemporaryDirectory() as td:
        inp = Path(td) / "in.json"
        inp.write_text(json.dumps({"text": text, "voice_id": voice, "format": "wav"},
                                  ensure_ascii=False), encoding="utf-8")

        q = h3lib.run_cli(["speech", "quote", "--input", str(inp)], cli=cli)
        data = q.get("data") or {}
        handle, review = data.get("quote_handle"), data.get("review_hash")
        if not handle or not review:
            raise RuntimeError("配音报价失败：" + json.dumps(q, ensure_ascii=False)[:300])

        c = h3lib.run_cli(["speech", "create", "--quote", handle, "--confirm", review], cli=cli)
        if not c.get("success", True):
            raise RuntimeError("配音提交失败：" + json.dumps(c, ensure_ascii=False)[:300])

        state = None
        for _ in range(60):
            import time
            time.sleep(4)
            s = h3lib.run_cli(["speech", "status", "--quote", handle], cli=cli)
            st = s.get("data") or s
            state = st.get("state") or st.get("phase")
            if state == "succeeded":
                break
            if state in ("failed", "cancelled", "error"):
                raise RuntimeError("配音生成失败：" + json.dumps(st, ensure_ascii=False)[:300])
        else:
            raise RuntimeError(f"配音轮询超时，句柄 {handle} 可用 speech result 手动救回")

        raw = Path(td) / "out.wav"
        r = h3lib.run_cli(["speech", "result", "--quote", handle, "--save", str(raw)], cli=cli)
        if not raw.is_file():
            raise RuntimeError("配音下载失败：" + json.dumps(r, ensure_ascii=False)[:300])

        h3lib.ffmpeg(["-i", str(raw), "-b:a", "160k", str(out_mp3)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--project-dir")
    ap.add_argument("--script", help="文案 txt，默认读配置里的 script")
    ap.add_argument("--voice", help="克隆音色 id，默认读配置")
    ap.add_argument("--force", action="store_true", help="已有配音也重做")
    a = ap.parse_args()

    cfg = h3lib.load_config(a.config, a.project_dir)
    paths = h3lib.project_paths(cfg)
    proj = paths["project"]
    script = Path(a.script) if a.script else (proj / cfg["script"])
    voice = a.voice or cfg.get("voice_id")
    cli = h3lib.find_cli()

    if not voice:
        print("没有配置克隆音色 id —— 配音这一步必须用你自己的音色。\n"
              f"{h3lib.VOICE_HINT}\n"
              "  把 id 填进 h3config.json 的 voice_id，或用 --voice 传入。\n"
              "  环境不熟就先跑：python scripts/setup.py（会把缺的一次列清）",
              file=sys.stderr)
        return 1

    if not script.is_file():
        print(f"文案不存在：{script}", file=sys.stderr)
        return 1

    text = script.read_text(encoding="utf-8-sig")
    blocks = split_blocks(text)
    vdir = paths["voice"]
    vdir.mkdir(parents=True, exist_ok=True)
    print(f"文案 {len(re.sub(r'\\s', '', text))} 字 → {len(blocks)} 段配音（音色 {voice[:8]}…）")

    done = 0
    for i, blk in enumerate(blocks, 1):
        mp3 = vdir / f"{i:02d}.mp3"
        (vdir / f"{i:02d}.txt").write_text(blk, encoding="utf-8")
        if mp3.is_file() and not a.force:
            print(f"  [{i:02d}] 已有，跳过")
            done += 1
            continue
        print(f"  [{i:02d}] {len(blk)} 字：{blk[:20]}…", flush=True)
        synth(blk, mp3, voice, cli)
        print(f"  [{i:02d}] 完成 {mp3.stat().st_size // 1024}KB", flush=True)
        done += 1

    # 写一份时长清单，后面切分/字幕都要用
    meta = []
    for i in range(1, len(blocks) + 1):
        mp3 = vdir / f"{i:02d}.mp3"
        meta.append({"index": i, "file": str(mp3.relative_to(proj)).replace("\\", "/"),
                     "text": (vdir / f"{i:02d}.txt").read_text(encoding="utf-8"),
                     "seconds": round(h3lib.media_duration(mp3), 2)})
    h3lib.write_json(proj / "配音清单.json", meta)
    total = sum(m["seconds"] for m in meta)
    print(f"\n配音就绪：{len(meta)} 段 / {total:.1f} 秒，清单写在 配音清单.json")
    print("下一步：python scripts/split.py --config h3config.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
