# -*- coding: utf-8 -*-
"""按需找接口：手上没有的能力，先去 92K 上捡现成的，不要自己造。

思路是「检索 → 挑一个 → 只 describe 它」，不批量拉目录、不装一堆用不上的东西。

用法：
    python scripts/findapi.py 照片口播                     # 接口 + Skill 一起搜
    python scripts/findapi.py 对口型 --detail              # 顺带看选中项的完整参数
    python scripts/findapi.py 数字人 --skill-only           # 只看 Skill
    python scripts/findapi.py --describe ai18-avatar-video  # 直接看某个接口契约

输出里 status 只有 ready 的才能直接调用；其余是 requires_review / not_verified 之类，
需要用户去平台侧开通，别硬试。
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h3lib  # noqa: E402


def search(kind, kw, cli):
    args = ["skill" if kind == "skill" else "api", "search", kw]
    r = h3lib.run_cli(args, cli=cli, retries=1)
    return (r.get("data") or {}).get("items") or []


def print_items(kind, items, limit):
    if not items:
        print(f"  （{kind} 没有匹配项）")
        return
    print(f"\n== {kind}（{len(items)} 条，显示前 {min(len(items), limit)}）==")
    for it in items[:limit]:
        ex = it.get("execution") or {}
        st = ex.get("status") or "?"
        flag = "可调用" if st == "ready" else f"待开通:{st}"
        kind_hint = ex.get("kind") or ""
        print(f"  [{flag}] {it.get('slug')}")
        print(f"      {str(it.get('title'))[:56]}  {kind_hint}")


def describe(slug, cli):
    r = h3lib.run_cli(["api", "describe", slug], cli=cli, retries=1)
    api = (r.get("data") or {}).get("api") or {}
    if not api:
        print(f"查不到 {slug} 的详情", file=sys.stderr)
        return 1
    print(f"\n== {slug} ==")
    print(f"标题：{api.get('title')}")
    print(f"执行：{json.dumps(api.get('execution'), ensure_ascii=False)}")
    print(f"价格：{json.dumps(api.get('price'), ensure_ascii=False)}")
    ts = api.get("task_schema") or {}
    if ts.get("input_example") is not None:
        print(f"输入示例：\n{json.dumps(ts['input_example'], ensure_ascii=False, indent=1)[:1500]}")
    params = ts.get("parameters") or api.get("parameters")
    if params:
        print(f"参数：\n{json.dumps(params, ensure_ascii=False, indent=1)[:1500]}")
    for note in ts.get("notes") or []:
        print(f"  注：{note}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("keyword", nargs="?", help="任务关键词，如 照片口播 / 对口型 / 换人")
    ap.add_argument("--describe", metavar="SLUG", help="直接看某个接口的完整契约")
    ap.add_argument("--detail", action="store_true", help="对首个 ready 项自动 describe")
    ap.add_argument("--skill-only", action="store_true")
    ap.add_argument("--api-only", action="store_true")
    ap.add_argument("--limit", type=int, default=8)
    args = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

    cli = h3lib.find_cli()
    if args.describe:
        return describe(args.describe, cli)
    if not args.keyword:
        ap.error("给个关键词，或用 --describe <slug>")

    apis = [] if args.skill_only else search("api", args.keyword, cli)
    skills = [] if args.api_only else search("skill", args.keyword, cli)
    print(f"关键词「{args.keyword}」")
    if not args.skill_only:
        print_items("接口", apis, args.limit)
    if not args.api_only:
        print_items("Skill", skills, args.limit)

    ready = [a for a in apis if (a.get("execution") or {}).get("status") == "ready"]
    if ready:
        print("\n可直接调用：" + "、".join(a["slug"] for a in ready[:5]))
        if args.detail:
            describe(ready[0]["slug"], cli)
        else:
            print(f"看它的参数：python scripts/findapi.py --describe {ready[0]['slug']}")
    print("\n调用前记住三条：")
    print("  1) 先 quote 拿报价，把「用途 / 单价 / 次数」给用户确认，再 create")
    print("  2) 每个任务用新的 task ID，别复用")
    print("  3) status 还没 ready 的接口要用户在平台开通，不要硬试")
    return 0


if __name__ == "__main__":
    sys.exit(main())
