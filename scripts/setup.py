# -*- coding: utf-8 -*-
"""首次使用自检：把「跑不起来」的原因一次性查完。

客户装完 skill 第一件事就跑这个，缺什么直接告诉去哪补，不用猜。

检查项（按执行顺序，前面的挂了后面的自动跳过）：
  1. Python 版本
  2. ffmpeg / ffprobe
  3. 92k CLI 是否存在、版本是否够
  4. 是否已登录（令牌）
  5. 账户余额
  6. 有没有自己的克隆音色
  7. H3 照片口播接口是否可用
  8. 网络与目录服务是否可达

用法：
    python scripts/setup.py
    python scripts/setup.py --quiet     # 只报问题，全绿时一句话
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h3lib  # noqa: E402

OK, BAD, SKIP = "OK  ", "FAIL", "SKIP"


class Report:
    def __init__(self):
        self.rows = []
        self.problems = []

    def add(self, name, state, detail="", fix=""):
        self.rows.append((state, name, detail))
        if state == BAD:
            self.problems.append((name, detail, fix))

    def show(self, quiet=False):
        if not quiet:
            print("=" * 68)
            for state, name, detail in self.rows:
                print(f"[{state}] {name:<22} {detail}")
            print("=" * 68)
        if not self.problems:
            print("\n全部就绪，可以直接跑：python scripts/init.py --project-dir <目录> --photo <照片>")
            return 0
        print(f"\n有 {len(self.problems)} 项要处理：\n")
        for i, (name, detail, fix) in enumerate(self.problems, 1):
            print(f"{i}. {name}")
            if detail:
                print(f"   现状：{detail}")
            if fix:
                for line in fix.strip().splitlines():
                    print(f"   → {line}")
            print()
        return 1


def check_python(rep):
    v = sys.version_info
    state = OK if v >= (3, 9) else BAD
    rep.add("Python", state, f"{v.major}.{v.minor}.{v.micro}（需 3.9+）",
            "装 Python 3.9 以上：https://www.python.org/downloads/")


def check_ffmpeg(rep):
    missing = []
    for name in ("ffmpeg", "ffprobe"):
        try:
            h3lib.find_ffmpeg(name)
        except RuntimeError:
            missing.append(name)
    if missing:
        rep.add("ffmpeg", BAD, "找不到 " + "、".join(missing),
                "Windows（推荐，一条命令）：winget install Gyan.FFmpeg\n"
                "macOS：brew install ffmpeg\n"
                "装完重开终端，或把 ffmpeg/bin 加进 PATH")
    else:
        rep.add("ffmpeg", OK, "ffmpeg + ffprobe 都在 PATH")


def check_cli(rep):
    try:
        cli = h3lib.find_cli()
    except RuntimeError as e:
        rep.add("92k CLI", BAD, "未安装", str(e))
        return None
    v = h3lib.run_cli(["--version"], cli=cli, retries=0).get("data", {}).get("version", "?")
    if v == "?":
        rep.add("92k CLI", BAD, f"已找到 {cli} 但版本读不出来", "跑 `92k --site cn doctor` 看报错")
        return cli
    ok = _ver_tuple(v) >= _ver_tuple(h3lib.CLI_VERSION_MIN)
    rep.add("92k CLI", OK if ok else BAD, f"{v}（需 {h3lib.CLI_VERSION_MIN}+）",
            "版本太旧：`92k --site cn update`，再跑一次自检")
    return cli


def _ver_tuple(s):
    return tuple(int(x) for x in str(s).split(".") if x.isdigit())[:3] or (0,)


def check_auth(rep, cli):
    if not cli:
        rep.add("令牌 / 登录", SKIP, "CLI 未安装，跳过")
        return None
    r = h3lib.run_cli(["auth", "status"], cli=cli, retries=0)
    st = (r.get("data") or {}).get("status") or {}
    if not st.get("authenticated"):
        rep.add("令牌 / 登录", BAD, "未登录或令牌失效",
                f"1) 打开 {h3lib.TOKEN_URL} 生成一个令牌（复制一次就好）\n"
                "2) 在**你自己的本机终端**运行：92k --site cn auth login\n"
                "3) 按提示粘贴令牌（隐藏输入，不要发到聊天/截图里）\n"
                "4) 再跑一次本自检")
        return None
    wallets = st.get("wallets") or {}
    basic = wallets.get("basic_points", 0)
    premium = wallets.get("premium_points", 0)
    rep.add("令牌 / 登录", OK, "已登录（凭据在系统凭据库）")
    if basic <= 0 and premium <= 0:
        rep.add("账户余额", BAD, f"基础 {basic} / 高级 {premium}",
                f"去 {h3lib.TOKEN_URL} 同一账号下充值。画面生成按成片秒数计费，"
                "一条 80 秒成片约 500 分")
    else:
        rep.add("账户余额", OK, f"基础 {basic} 分 / 高级 {premium} 分")
    return st


def check_voice(rep, cli):
    if not cli:
        rep.add("克隆音色", SKIP, "CLI 未安装，跳过")
        return []
    r = h3lib.run_cli(["speech", "voices", "--mine"], cli=cli, retries=1)
    items = (r.get("data") or {}).get("items") or []
    if not items:
        rep.add("克隆音色", BAD, "账号下没有音色",
                f"1) 打开 {h3lib.VOICE_URL}，按页面提示录一段干声克隆自己的音色\n"
                "   （**只能用自己账号的音色**，用别人的会扣对方余额）\n"
                "2) 克隆完运行：92k --site cn speech voices --mine\n"
                "3) 把返回的 id 填进 h3config.json 的 voice_id")
        return []
    usable = [i for i in items if i.get("status") in (None, "OK")]
    names = "、".join(f"{i.get('name')}({str(i.get('id'))[:8]}…)" for i in usable[:3])
    rep.add("克隆音色", OK if usable else BAD,
            f"{len(usable)} 个可用：{names}" if usable else "音色存在但状态异常",
            "状态不是 OK 的音色要回网站重新处理")
    return usable


def check_api(rep, cli):
    if not cli:
        rep.add("照片口播接口", SKIP, "CLI 未安装，跳过")
        return
    r = h3lib.run_cli(["api", "describe", h3lib.DEFAULT_SLUG], cli=cli, retries=1)
    api = (r.get("data") or {}).get("api") or {}
    if not api:
        rep.add("照片口播接口", BAD, "查不到接口详情",
                "先跑 `92k --site cn catalog refresh`，再重试。若一直不行，多半是网络问题")
        return
    ex = api.get("execution") or {}
    status = ex.get("status") or "unknown"
    if status == "ready":
        kind = ex.get("kind", "?")
        rep.add("照片口播接口", OK, f"{h3lib.DEFAULT_SLUG} 可调用（{kind}）")
    else:
        rep.add("照片口播接口", BAD, f"{h3lib.DEFAULT_SLUG} 状态 {status}",
                f"这个接口需要平台侧开通（你在 {h3lib.TOKEN_URL} 同一账号下申请）。\n"
                "开通后跑 `92k --site cn catalog refresh` 刷新目录即可")


def check_network(rep, cli):
    if not cli:
        rep.add("网络 / 目录", SKIP, "CLI 未安装，跳过")
        return
    r = h3lib.run_cli(["doctor"], cli=cli, retries=0)
    d = r.get("data") or {}
    reachable = d.get("catalog_reachable")
    rep.add("网络 / 目录", OK if reachable else BAD,
            f"{d.get('base_url', '?')} {'可达' if reachable else '不可达'}",
            "检查代理/防火墙；关掉会拦 HTTPS 的软件后重试")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true", help="只报问题")
    args = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

    rep = Report()
    check_python(rep)
    check_ffmpeg(rep)
    cli = check_cli(rep)
    check_network(rep, cli)
    check_auth(rep, cli)
    voices = check_voice(rep, cli)
    check_api(rep, cli)

    code = rep.show(args.quiet)
    if code == 0 and voices:
        print(f"音色 id 填这个进 h3config.json：{voices[0].get('id')}")
    return code


if __name__ == "__main__":
    sys.exit(main())
