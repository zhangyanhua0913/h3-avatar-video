# -*- coding: utf-8 -*-
"""不花钱、不需要令牌、不联网，先把镜头规划和积分预算算出来。

这是整个流程的「预算环节」：客户还没开户、没令牌，也能知道
「这条口播会切成几个镜头、每个镜头多长、大概要扣多少积分」。

数据来源：
- 时长按文本字数估算（中文口播实测 4.3 字/秒，345 字 → 80.00 秒，可按 --chars-per-sec 调）
- 积分按平台公开价目估算（672p: 16.5+4.5×秒；608p: 17+5×秒）
- 有令牌时可加 --live 让平台真实报价，数字更准

用法：
    python scripts/plan.py --config h3config.json
    python scripts/plan.py --script 文案.txt --photo 照片.jpg
    python scripts/plan.py --config h3config.json --json        # 只输出 JSON
    python scripts/plan.py --config h3config.json --live        # 有令牌时拉真实报价

输出契约（--json）：
    {"success": true, "code": "OK" | "PARTIAL_OK", "message": "...",
     "token_available": bool, "results": [ {镜头号, 文案, 估算秒数, 预估积分}, ... ],
     "summary": {"shots": n, "seconds": x, "points_quote": y, "points_actual": [lo, hi]}}
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h3lib  # noqa: E402

DEFAULT_MODEL = "ai18-avatar-video"

# 中文口播实测语速：390 字文案 → 80.00 秒配音（2026-12-11 实测于 1.2 倍速克隆音色）
# 其他音色语速不同，用 --chars-per-sec 调；已配音的项目直接读真实时长，不用估
CHARS_PER_SEC = 4.9

# 平台价目：预占 = base + per_sec × 秒数（报价口径），实扣按实际输出秒数结算
PRICE_QUOTE = {"672p": (16.5, 4.5), "608p": (17.0, 5.0)}
ACTUAL_PER_SEC = 6.2  # 实测实扣约 6.2 分/成片秒


def read_script(path):
    p = Path(path)
    if not p.is_file():
        return ""
    return p.read_text(encoding="utf-8")


def split_shots(text, split_at, chars_per_sec, real_durations=None):
    """按行切段；单行超过 split_at 秒就按字数均分成多个镜头。

    不需要音频文件，纯按字数估算，所以在配音之前就能给出规划。
    real_durations 是已配音项目的真实时长 {行序号: 秒}，有就用真实值，没有才按字数估。
    """
    shots = []
    line_no = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        line_no += 1
        dur = (real_durations or {}).get(line_no) or len(line) / chars_per_sec
        n = max(1, math.ceil(dur / split_at))
        step = max(1, math.ceil(len(line) / n))
        for i in range(n):
            part = line[i * step:(i + 1) * step]
            if not part:
                continue
            share = len(part) / len(line)
            shots.append({"text": part, "chars": len(part),
                          "est_sec": round(dur * share, 2)})
    return shots


def load_real_durations(cfg):
    """已配音的项目直接读真实时长，比按字数估准。读不到就返回空。"""
    if not cfg:
        return {}, False
    try:
        p = h3lib.project_paths(cfg)["project"] / "配音清单.json"
        if not p.is_file():
            return {}, False
        meta = h3lib.read_json(p, default=[]) or []
        return {int(m["index"]): float(m["seconds"]) for m in meta if m.get("seconds")}, True
    except Exception:
        return {}, False


def quote_points(sec, resolution):
    """按平台价目算预占积分。秒数按接口约束 clamp 到 3~15。"""
    sec = max(3, min(15, int(round(sec))))
    base, per = PRICE_QUOTE.get(resolution, PRICE_QUOTE["672p"])
    return round(base + per * sec), sec


def probe_account():
    """探一下本机 CLI 与登录态。任何异常都当「没有」，不影响出结果。"""
    info = {"cli": False, "logged_in": False, "wallets": None}
    try:
        cli = h3lib.find_cli()
        info["cli"] = True
    except Exception:
        return info
    try:
        r = h3lib.run_cli(["auth", "status"], cli=cli, timeout=25, retries=0)
        status = (r.get("data") or {}).get("status") or {}
        if status:
            info["logged_in"] = True
            info["wallets"] = status.get("wallets")
    except Exception:
        pass
    return info


def live_quote(cfg, secs, resolution, ratio):
    """有令牌时向平台真实报价；失败就返回空，不阻塞预估结果。"""
    try:
        cli = h3lib.find_cli()
    except Exception:
        return None
    h3lib.write_json(Path("_plan_quote.json"),
                     {"video": {"approved_audio": ["x"], "approved_images": ["x"],
                                "prompt": "口播", "ratio": ratio,
                                "resolution": resolution, "seconds": secs}})
    r = h3lib.run_cli(["api", "quote", cfg["slug"], "--input", "_plan_quote.json"],
                      cli=cli, timeout=60, retries=0)
    pts = (r.get("data") or {}).get("points")
    Path("_plan_quote.json").unlink(missing_ok=True)
    return pts


def main():
    ap = argparse.ArgumentParser(description="镜头规划与积分预算（免费、不需要令牌）")
    ap.add_argument("--config", help="h3config.json 路径")
    ap.add_argument("--project-dir", help="项目目录（配合默认配置名）")
    ap.add_argument("--script", help="文案文件；默认取配置里的 script")
    ap.add_argument("--photo", help="照片路径，仅用于回显检查")
    ap.add_argument("--resolution", help="672p / 608p；默认取配置")
    ap.add_argument("--ratio", help="16:9 / 9:16；默认取配置")
    ap.add_argument("--split-at", type=float, help="单镜头最长秒数，默认取配置或 14")
    ap.add_argument("--chars-per-sec", type=float, default=CHARS_PER_SEC,
                    help=f"中文口播语速，默认 {CHARS_PER_SEC} 字/秒")
    ap.add_argument("--model", help=f"接口 slug，默认 {DEFAULT_MODEL}（H3）")
    ap.add_argument("--live", action="store_true", help="有令牌时拉平台真实报价")
    ap.add_argument("--json", action="store_true", help="只输出 JSON（给程序用）")
    args = ap.parse_args()

    # 配置能读就读，读不到就用默认值——不强制要求项目已经初始化
    cfg = {}
    if args.config or args.project_dir:
        try:
            cfg = h3lib.load_config(args.config, args.project_dir)
        except Exception:
            cfg = {}

    model = args.model or cfg.get("slug") or DEFAULT_MODEL
    resolution = args.resolution or cfg.get("resolution") or "672p"
    ratio = args.ratio or cfg.get("ratio") or "16:9"
    split_at = args.split_at or float(cfg.get("split_at") or 14)

    script_path = args.script
    if not script_path and cfg:
        try:
            script_path = str(h3lib.project_paths(cfg)["project"] / cfg["script"])
        except Exception:
            script_path = None
    if not script_path:
        print("需要文案：--script 文案.txt（或先跑 init.py 生成配置）", file=sys.stderr)
        return 2

    text = read_script(script_path)
    if not text.strip():
        print(f"文案是空的或读不到：{script_path}", file=sys.stderr)
        return 2

    photo = args.photo or cfg.get("photo")
    account = probe_account()
    real_durations, has_voice = load_real_durations(cfg)
    shots = split_shots(text, split_at, args.chars_per_sec, real_durations)

    results = []
    total_sec = 0
    total_quote = 0
    for i, s in enumerate(shots, 1):
        pts, sec = quote_points(s["est_sec"], resolution)
        total_sec += sec
        total_quote += pts
        results.append({"index": f"{i:02d}", "text": s["text"], "chars": s["chars"],
                        "est_seconds": sec, "quote_points": pts})

    est_low, est_high = round(total_sec * ACTUAL_PER_SEC * 0.92), round(total_sec * ACTUAL_PER_SEC)
    actual_pts = None
    if args.live and account["logged_in"]:
        actual_pts = live_quote(cfg or {"slug": model}, max(3, min(15, math.ceil(
            sum(s["est_sec"] for s in shots) / max(len(shots), 1)))), resolution, ratio)

    token_available = bool(account["logged_in"])
    code = "OK" if token_available else "PARTIAL_OK"
    message = ("预估完成。" if not token_available else
               "预估完成，本机已登录，可加 --live 拿平台真实报价。")

    payload = {
        "success": True,
        "code": code,
        "message": message,
        "token_available": token_available,
        "model": model,
        "resolution": resolution,
        "ratio": ratio,
        "photo": photo,
        "script": str(script_path),
        "duration_source": "voice_audio" if has_voice else "text_estimate",
        "results": results,
        "summary": {
            "shots": len(results),
            "seconds": total_sec,
            "chars": sum(s["chars"] for s in shots),
            "points_quote": total_quote,
            "points_actual_range": [est_low, est_high],
            "live_sample_quote": actual_pts,
        },
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=1))
        return 0

    print(f"文案：{script_path}（{payload['summary']['chars']} 字）")
    print(f"照片：{photo or '未指定'}")
    print(f"模型：{model}   分辨率：{resolution}   画幅：{ratio}")
    if has_voice:
        print("时长口径：读取已生成的配音（真实时长，准确）\n")
    else:
        print(f"时长口径：{args.chars_per_sec} 字/秒估算（中文口播实测；配音后可复跑本脚本取真值）\n")
    print(f"{'镜头':^6}{'字数':>6}{'估算时长':>10}{'预估积分':>10}   文案")
    for r in results:
        print(f"{r['index']:^6}{r['chars']:>6}{r['est_seconds']:>9.1f}s{r['quote_points']:>10}"
              f"   {r['text'][:34]}{'…' if len(r['text']) > 34 else ''}")
    print("-" * 74)
    print(f"合计：{payload['summary']['shots']} 个镜头 / {total_sec} 秒 / 文案 {payload['summary']['chars']} 字")
    print(f"预占上限：{total_quote} 分（提交时冻结）")
    print(f"预计实扣：约 {est_low}~{est_high} 分（按实际成片秒数结算，预占差额退回）")
    if actual_pts:
        print(f"平台真实报价（单镜头样例）：{actual_pts} 分")
    print()
    if not token_available:
        print("提示：本机没有可用的 92K 令牌，以上为按公开价目估算。")
        print("     开户与令牌：https://92k.fun/225 ；克隆自己的音色：https://92k.fun/226")
        print("     装好令牌后再跑 generate.py 可拿到平台逐段精确报价。")
    else:
        print("下一步：python scripts/tts.py（配音）→ split.py → upload.py → generate.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
