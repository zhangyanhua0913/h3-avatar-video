#!/bin/sh
# h3-avatar-video 一键安装（macOS / Linux）
# 检查 Python / ffmpeg / 92K CLI，缺 CLI 就装，最后跑自检。
#
#   sh scripts/install-mac.sh
#   sh scripts/install-mac.sh --skip-cli
set -u

SKIP_CLI=0
[ "${1:-}" = "--skip-cli" ] && SKIP_CLI=1

SKILL_ROOT=$(cd "$(dirname "$0")/.." && pwd)
FAIL=0

ok()   { printf '\033[32m[OK]   %s\033[0m\n' "$1"; }
bad()  { printf '\033[31m[FAIL] %s\033[0m\n' "$1"; }
info() { printf '\033[36m[..]   %s\033[0m\n' "$1"; }

echo "=== h3-avatar-video 安装检查 ==="

# 1. Python
info "检查 Python…"
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1; then
    if "$c" -c 'import sys; sys.exit(0 if sys.version_info>=(3,9) else 1)' 2>/dev/null; then
      PY="$c"; ok "$("$c" --version 2>&1)"; break
    fi
  fi
done
[ -z "$PY" ] && { bad "需要 Python 3.9+"; echo "    macOS: brew install python"; FAIL=$((FAIL+1)); }

# 2. ffmpeg
info "检查 ffmpeg…"
if command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1; then
  ok "ffmpeg + ffprobe 就绪"
else
  bad "缺 ffmpeg / ffprobe"; echo "    macOS: brew install ffmpeg"; FAIL=$((FAIL+1))
fi

# 3. 92K CLI
info "检查 92k CLI…"
CLI=""
if [ -n "${N92K_CLI:-}" ] && [ -x "$N92K_CLI" ]; then CLI="$N92K_CLI"
elif [ -x "$HOME/.local/bin/92k" ]; then CLI="$HOME/.local/bin/92k"
elif command -v 92k >/dev/null 2>&1; then CLI=$(command -v 92k)
fi

if [ -z "$CLI" ]; then
  if [ "$SKIP_CLI" = "1" ]; then
    bad "未安装 92k CLI（已跳过安装）"; FAIL=$((FAIL+1))
  else
    info "未安装，拉取官方安装脚本…"
    D=$(mktemp -d)
    if curl -fsS 'https://api8.92k.fun/api/agent/v1/install.sh' -o "$D/install.sh"; then
      echo "    已下载：$D/install.sh"
      echo "    （来自 api8.92k.fun 官方；不放心可以先读一遍）"
      sh "$D/install.sh"
      if [ -x "$HOME/.local/bin/92k" ]; then CLI="$HOME/.local/bin/92k"; ok "已安装：$CLI"
      else bad "安装脚本跑完但没找到 $HOME/.local/bin/92k"; FAIL=$((FAIL+1)); fi
    else
      bad "下载安装脚本失败"; echo "    按 https://api8.92k.fun/api/agent/v1/install.md 手动装"; FAIL=$((FAIL+1))
    fi
  fi
else
  ok "92k CLI：$CLI"
fi

# 4. 登录
if [ -n "$CLI" ]; then
  info "检查令牌 / 登录…"
  if "$CLI" --site cn auth status 2>&1 | grep -q '"authenticated":true'; then
    ok "已登录"
  else
    echo ""
    echo "    还没登录，两步："
    echo "      1) 打开 https://92k.fun/225 生成令牌（只复制一次）"
    echo "      2) 在你自己的终端运行，按提示粘贴（隐藏输入）："
    echo "           $CLI --site cn auth login"
    echo "    令牌不要贴到聊天、截图或配置文件里。登录后重跑本脚本。"
    FAIL=$((FAIL+1))
  fi
fi

# 5. 自检
if [ -n "$PY" ] && [ "$FAIL" = "0" ]; then
  echo ""
  info "运行自检…"
  "$PY" "$SKILL_ROOT/scripts/setup.py"
fi

echo ""
if [ "$FAIL" = "0" ]; then
  echo "全部就绪。下一步："
  echo "  $PY scripts/init.py --project-dir ~/talk --photo ~/me.jpg"
else
  echo "有 $FAIL 项待处理，见上面提示。"
fi
