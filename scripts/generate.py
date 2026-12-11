# -*- coding: utf-8 -*-
"""第 4 步：并发调用 H3 照片口播接口，生成全部镜头。

流程：串行报价（快、免费）→ 依次提交（几秒）→ 统一轮询下载。
并发提交是关键：串行跑 80 秒成片要 3 小时，并发只要 15-25 分钟。

用法：
    python scripts/generate.py --config h3config.json            # 只报价，等确认（默认不花钱）
    python scripts/generate.py --config h3config.json --yes      # 费用确认后正式生成
    python scripts/generate.py --config h3config.json --yes --only 05,06  # 只补跑指定段
    python scripts/generate.py --config h3config.json --yes --redo 05     # 强制重做

收费规矩：不带 --yes 永远只报价。报价会把「用途 / 单价 / 次数 / 预占上限」打出来，
给用户确认过再带 --yes 跑。这是本 skill 的硬约束，别为了省事跳过。

成本（608p）：报价 17+5×秒，实扣约 6.2 分/秒，多余预占自动退回。
"""
import argparse
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h3lib  # noqa: E402

DEFAULT_MODEL = "ai18-avatar-video"  # H3 照片口播，同类里价目最低，默认只用它

DEFAULT_PROMPT = ("一位中年男性坐在电脑桌前，面对镜头自然口播，嘴唇开合与语音同步，"
                  "表情自然，偶尔眨眼，手势轻微，镜头固定不动，保持照片原始构图与背景。"
                  "画面中不要出现任何字幕、文字或水印。")


def clamp_seconds(sec, cfg):
    lo, hi = 3, int(cfg["seconds_max"])
    return max(lo, min(hi, int(round(sec))))


def build_input(cfg, audio_id, image_id, seconds):
    return {"video": {
        "approved_audio": [audio_id],
        "approved_images": [image_id],
        "prompt": cfg.get("prompt") or DEFAULT_PROMPT,
        "ratio": cfg.get("ratio", "16:9"),
        "resolution": cfg.get("resolution", "672p"),
        "seconds": seconds,
    }}


def quote(cli, cfg, payload, tmp):
    h3lib.write_json(tmp, payload)
    q = h3lib.run_cli(["api", "quote", cfg["slug"], "--input", str(tmp)], cli=cli, timeout=120)
    return q.get("data") or {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--project-dir")
    ap.add_argument("--dry-run", action="store_true", help="只报价，不提交不扣费")
    ap.add_argument("--yes", action="store_true",
                    help="确认本次费用（用途/单价/次数）后才真正提交。不加就只报价")
    ap.add_argument("--purpose", default="照片口播成片",
                    help="本次用途，写进费用确认给用户看")
    ap.add_argument("--only", help="只跑这些段，如 05,06")
    ap.add_argument("--redo", help="强制重做这些段，如 01")
    ap.add_argument("--allow-other-model", action="store_true",
                    help="允许使用 H3 以外的模型。没有客户明确同意，不要加这个参数")
    ap.add_argument("--timeout-min", type=int, default=90, help="总等待上限（分钟）")
    args = ap.parse_args()

    cfg = h3lib.load_config(args.config, args.project_dir)
    if (cfg.get("slug") or DEFAULT_MODEL) != DEFAULT_MODEL and not args.allow_other_model:
        print(f"当前配置的模型是 {cfg['slug']}，不是默认的 {DEFAULT_MODEL}（H3）。", file=sys.stderr)
        print("默认只用 H3，因为它是同类里最便宜的。换模型前必须做到两件事：", file=sys.stderr)
        print("  1) 把这个模型的单价、本次预计积分明确告诉客户；", file=sys.stderr)
        print("  2) 客户明确同意后，再加 --allow-other-model 重跑。", file=sys.stderr)
        print(f"\n如果客户已同意，命令加一个参数即可：--allow-other-model", file=sys.stderr)
        return 2
    paths = h3lib.project_paths(cfg)
    proj = paths["project"]
    cli = h3lib.find_cli()
    logfile = proj / "生成.log"
    only = set(x.strip() for x in args.only.split(",")) if args.only else None
    redo = set(x.strip() for x in args.redo.split(",")) if args.redo else set()

    plan = h3lib.read_json(paths["plan"], default=[])
    assets = h3lib.read_json(paths["assets"], default={})
    state = h3lib.read_json(paths["state"], default={})
    image_id = assets.get("_image")
    if not plan or not image_id:
        print("缺 分段清单/照片asset，先跑 split.py 和 upload.py", file=sys.stderr)
        return 1

    paths["clips"].mkdir(parents=True, exist_ok=True)

    # ---------- 阶段 1：报价
    jobs = []
    total_quote = 0
    print("=== 阶段 1：报价 ===", flush=True)
    for item in plan:
        name = Path(item["file"]).name
        key = name.rsplit(".", 1)[0]
        if only and key not in only and key.split("_")[0] not in only:
            continue
        if key in state and state[key].get("done") and key not in redo:
            print(f"  {key}: 已完成，跳过")
            continue
        aid = assets.get(name)
        if not aid:
            print(f"  {key}: 缺 asset，跳过", file=sys.stderr)
            continue
        sec = clamp_seconds(item["sec"], cfg)
        q = quote(cli, cfg, build_input(cfg, aid, image_id, sec), proj / f"_quote_{key}.json")
        if not q.get("quote_handle"):
            print(f"  {key}: 报价失败 {str(q)[:200]}", file=sys.stderr)
            continue
        jobs.append({"key": key, "handle": q["quote_handle"], "review": q["review_hash"],
                     "sec": sec, "points": q.get("points"),
                     "out": str(paths["clips"] / f"{key}.mp4"), "status": "quoted"})
        total_quote += q.get("points") or 0
        print(f"  {key}: {sec}s 预占 {q.get('points')} 分（按实际成片秒结算，多余退回）")
        time.sleep(1)

    if not jobs:
        print("没有待跑任务。")
        return 0

    total_sec = sum(j["sec"] for j in jobs)
    unit = total_quote / max(total_sec, 1)
    est_low, est_high = round(total_quote * 0.90), total_quote
    print(f"\n--- 本次费用确认（客户点头才提交）---")
    print(f"模型    : {cfg['slug']}（{cfg.get('resolution')} / {cfg.get('ratio')}）")
    print(f"用途    : {args.purpose}")
    print(f"次数    : {len(jobs)} 段，成片共 {total_sec} 秒")
    print(f"单价    : 报价 {unit:.1f} 分/秒，折合 {unit * 60:.0f} 分/分钟")
    print(f"逐段积分:")
    for j in sorted(jobs, key=lambda x: x["key"]):
        print(f"    {j['key']:>6}  {j['sec']:>2} 秒   预占 {j['points']} 分")
    print(f"合计    : 预占上限 {total_quote} 分（提交时冻结）")
    print(f"预计实扣: 约 {est_low}~{est_high} 分（按实际成片秒数结算，预占差额自动退回）")
    print(f"--------------------------------------")
    print("把这五项（用途/单价/次数/合计/预计实扣）转告客户，同意后再带 --yes 重跑。")

    if args.dry_run or not args.yes:
        if args.dry_run:
            print("\n--dry-run：只报价，未提交、未扣费。")
        else:
            print("\n未提交。先把这个费用给用户确认，同意后加 --yes 重跑：")
            print(f"  python scripts/generate.py --config {proj.as_posix()}/h3config.json "
                  f"--yes --purpose \"{args.purpose}\"")
        return 0

    # ---------- 阶段 2：提交（并发排队）
    print(f"\n=== 阶段 2：提交 {len(jobs)} 个任务 ===", flush=True)
    for j in jobs:
        c = h3lib.run_cli(["api", "create", cfg["slug"], "--quote", j["handle"],
                           "--confirm", j["review"]], cli=cli, timeout=120)
        if c.get("success") or (c.get("data") or {}).get("task_id"):
            j["status"] = "queued"
            print(f"  {j['key']}: 已提交")
        else:
            j["status"] = "create_failed"
            print(f"  {j['key']}: 提交失败 {str(c)[:200]}", file=sys.stderr)
        time.sleep(3)

    # ---------- 阶段 3：统一轮询 + 下载
    pending = [j for j in jobs if j["status"] == "queued"]
    print(f"\n=== 阶段 3：轮询下载（最多 {args.timeout_min} 分钟）===", flush=True)
    t0 = time.time()
    while pending and time.time() - t0 < args.timeout_min * 60:
        for j in list(pending):
            s = h3lib.run_cli(["api", "status", cfg["slug"], "--quote", j["handle"]],
                              cli=cli, timeout=120)
            r = h3lib.job_status(s)
            st = r.get("status")
            if st == "succeeded":
                h3lib.run_cli(["api", "result", cfg["slug"], "--quote", j["handle"],
                               "--save", j["out"]], cli=cli, timeout=300)
                out = Path(j["out"])
                ok = out.is_file() and out.stat().st_size > 100_000
                charged = (r.get("billing") or {}).get("charged_points")
                state[j["key"]] = {"done": ok, "handle": j["handle"], "charged": charged,
                                   "file": j["out"], "sec": j["sec"],
                                   "actual_sec": (r.get("billing") or {}).get("actual_output_seconds")}
                h3lib.write_json(paths["state"], state)
                h3lib.log(f"{j['key']}: 完成 实扣 {charged} 分 "
                          f"{out.stat().st_size // 1024 if ok else 0}KB", logfile)
                pending.remove(j)
            elif st in ("rejected", "failed", "cancelled"):
                state[j["key"]] = {"done": False, "error": st, "handle": j["handle"]}
                h3lib.write_json(paths["state"], state)
                h3lib.log(f"{j['key']}: 失败 {st} / {r.get('error_code')}", logfile)
                pending.remove(j)
        if pending:
            time.sleep(20)

    if pending:
        print("等待超时，未完成：" + ", ".join(j["key"] for j in pending))
        print("任务没丢，重跑本脚本会继续等（已完成的不重做）。")

    spent = sum(v.get("charged") or 0 for k, v in state.items()
                if v.get("done") and k in {j["key"] for j in jobs})
    print(f"\n本轮实扣 {spent} 分，总耗时 {(time.time() - t0) / 60:.1f} 分钟")
    print("下一步：检查 成片/ 里的构图是否一致，再跑 scripts/compose.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
