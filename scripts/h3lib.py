# -*- coding: utf-8 -*-
"""h3-avatar-video 公共库：92K CLI 调用、配置加载、日志、媒体探测。

所有脚本都从这里取 CLI/ffmpeg 路径和项目配置，不要在业务脚本里硬编码绝对路径。
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_SLUG = "ai18-avatar-video"
CONFIG_NAME = "h3config.json"

# 首次使用要去的两个页面（别写死在文案里，统一从这里取）
TOKEN_URL = "https://92k.fun/225"
VOICE_URL = "https://92k.fun/226"
INSTALL_DOC = "https://api8.92k.fun/api/agent/v1/install.md"
CLI_VERSION_MIN = "1.9"  # creative_task 类接口要求

VOICE_HINT = (
    f"自己的克隆音色要在 {VOICE_URL} 建，不能共用别人的（会扣对方余额）\n"
    "  建好后运行 `92k --site cn speech voices --mine` 查 id"
)


# ---------------------------------------------------------------- 可执行文件定位

def find_cli():
    """按优先级找 92k CLI：环境变量 N92K_CLI > 常见安装路径 > PATH。"""
    env = os.environ.get("N92K_CLI")
    if env and Path(env).is_file():
        return env
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "92k" / "bin" / "92k.exe",
        Path.home() / "AppData" / "Local" / "92k" / "bin" / "92k.exe",
        Path("/usr/local/bin/92k"),
        Path("/opt/homebrew/bin/92k"),
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    found = shutil.which("92k")
    if found:
        return found
    raise RuntimeError(
        "找不到 92k CLI（本 skill 的所有云端调用都靠它）。\n"
        "  安装：先读安装说明再执行安装脚本（一次就够，不用管理员权限）\n"
        f"  说明：{INSTALL_DOC}\n"
        "  Windows: 下载 https://api8.92k.fun/api/agent/v1/install.ps1 后以当前用户执行\n"
        "  macOS/Linux: 下载 https://api8.92k.fun/api/agent/v1/install.sh 后 sh 执行\n"
        "  装好后若不在 PATH，设环境变量 N92K_CLI 指向 92k 可执行文件"
    )


def find_ffmpeg(name="ffmpeg"):
    """优先 PATH；Windows 上再兜底 WinGet 链接目录。"""
    found = shutil.which(name)
    if found:
        return found
    if os.name == "nt":
        guess = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / f"{name}.exe"
        if guess.is_file():
            return str(guess)
    raise RuntimeError(f"找不到 {name}，请先安装 ffmpeg 并加入 PATH。")


# ---------------------------------------------------------------- 配置

def load_config(path=None, project_dir=None):
    """读 h3config.json。

    path 显式指定配置文件；否则在 project_dir（或当前目录、脚本上级目录）找 h3config.json。
    返回的 dict 里会补上 _config_path / _project_dir 两个内部键（下划线开头）。
    """
    candidates = []
    if path:
        candidates.append(Path(path))
    if project_dir:
        candidates.append(Path(project_dir) / CONFIG_NAME)
    candidates.append(Path.cwd() / CONFIG_NAME)
    candidates.append(Path(__file__).resolve().parent.parent / CONFIG_NAME)

    cfg_path = next((c for c in candidates if c.is_file()), None)
    if cfg_path:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        base = cfg_path.parent
    else:
        cfg, base = {}, Path(project_dir or Path.cwd())

    cfg.setdefault("slug", DEFAULT_SLUG)
    cfg.setdefault("ratio", "16:9")
    cfg.setdefault("resolution", "672p")
    cfg.setdefault("seconds_max", 15)
    cfg.setdefault("split_at", 14.0)
    cfg.setdefault("script", "文案.txt")
    cfg.setdefault("subtitle", {})
    cfg.setdefault("cover", {})

    proj = Path(cfg.get("project_dir") or base)
    if not proj.is_absolute():
        proj = (base / proj).resolve()
    cfg["_project_dir"] = proj
    cfg["_config_path"] = cfg_path
    return cfg


def project_paths(cfg):
    """统一推导项目内各子目录，避免各脚本各写一套。"""
    proj = Path(cfg["_project_dir"])
    return {
        "project": proj,
        "voice": proj / "配音",
        "segments_audio": proj / "分段音频",
        "clips": proj / "成片",
        "work": proj / "合成中间",
        "plan": proj / "分段清单.json",
        "assets": proj / "素材asset.json",
        "state": proj / "生成状态.json",
        "config": proj / CONFIG_NAME,
    }


# ---------------------------------------------------------------- 92K 调用

def run_cli(args, cli=None, timeout=180, site="cn", retries=2):
    """调 92k CLI 并解析 JSON 输出。失败返回 {'success': False, ...}，不抛异常。"""
    cli = cli or find_cli()
    cmd = [cli] + (["--site", site] if site else []) + args
    last = {}
    for attempt in range(retries + 1):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired:
            last = {"success": False, "code": "timeout", "args": args[:3]}
        else:
            try:
                return json.loads(r.stdout)
            except Exception:
                last = {"success": False, "code": "unparsable",
                        "raw": (r.stdout or "")[:400], "stderr": (r.stderr or "")[:300]}
        if attempt < retries:
            time.sleep(3 * (attempt + 1))
    return last


def job_status(payload):
    """从 status 返回里取 result 对象（各接口层级略有差异，这里做兼容）。"""
    data = payload.get("data") or {}
    return data.get("result") or data


# ---------------------------------------------------------------- 媒体与日志

def media_duration(path):
    ffprobe = find_ffmpeg("ffprobe")
    out = subprocess.check_output(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)]
    )
    return float(out.decode().strip())


def ffmpeg(args, cwd=None):
    """跑 ffmpeg，失败打印 stderr 尾部。"""
    r = subprocess.run([find_ffmpeg("ffmpeg"), "-y", "-loglevel", "error"] + args,
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=cwd)
    if r.returncode != 0:
        print("ffmpeg 失败:", " ".join(str(a) for a in args)[:300], file=sys.stderr)
        print((r.stderr or "")[-1200:], file=sys.stderr)
        raise RuntimeError("ffmpeg 执行失败")
    return r


def log(msg, logfile=None):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    if logfile:
        with open(logfile, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def read_json(path, default=None):
    p = Path(path)
    if not p.is_file():
        return default if default is not None else {}
    return json.loads(p.read_text(encoding="utf-8-sig"))


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
