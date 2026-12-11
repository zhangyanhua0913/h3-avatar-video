# 首次安装排障清单

目标：从一台干净电脑到「跑出第一条口播」，全程 10 分钟内搞定，不来回问。

Agent 用法：按下面 0→6 顺序走，**每步先跑检查命令，看到实测结果再往下**。不要凭"应该装好了"假设成功。

---

## 0. 一条命令看全局

```bash
python scripts/setup.py
```

输出八行，每行 `[OK] / [FAIL] / [SKIP]`。有 FAIL 就照它给的指引补，补完重跑，直到全绿。

下面每一节对应自检里可能 FAIL 的一项。

---

## 1. Python 3.9+

```bash
python --version     # 或 python3 --version
```

- Windows：没装去 https://www.python.org/downloads/ ，安装时**勾选 Add python.exe to PATH**
- macOS：`brew install python`，或系统自带 python3 通常够（≥3.9 即可）
- 只用标准库，**不要** `pip install` 任何东西。这个 skill 一个第三方包都不需要

常见坑：

| 现象 | 原因 | 处理 |
|---|---|---|
| `python: command not found`，但 `py` 能用 | Windows 只装了 py launcher | 把下文所有 `python` 换成 `py` |
| 装完还是找不到 | PATH 没刷 | 关掉终端重开；仍不行就用绝对路径 |

---

## 2. ffmpeg / ffprobe

```bash
ffmpeg -version
ffprobe -version
```

两个都要有（ffprobe 通常跟 ffmpeg 一起装）。

- Windows：`winget install Gyan.FFmpeg`（推荐），或去 gyan.dev 下 zip 解压后把 `bin` 加进 PATH
- macOS：`brew install ffmpeg`
- 装完**关掉终端重开**再验

失败时会报 `找不到 ffmpeg，请先安装 ffmpeg 并加入 PATH`。

---

## 3. 92K CLI

先读官方接入说明：**https://api8.92k.fun/api/agent/v1/install.md**
（里面写明了当前版本、能力验证等级、令牌安全要求，别跳过）

### Windows

```powershell
$dir = Join-Path $env:TEMP ('92k-setup-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $dir | Out-Null
Invoke-WebRequest 'https://api8.92k.fun/api/agent/v1/install.ps1' -OutFile (Join-Path $dir 'install.ps1')
# 读一遍这个脚本，确认只做安装，再执行：
powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $dir 'install.ps1')
```

### macOS / Linux

```sh
d=$(mktemp -d)
curl -fsS 'https://api8.92k.fun/api/agent/v1/install.sh' -o "$d/install.sh"
# 读一遍再执行：
sh "$d/install.sh"
```

装完默认位置：

| 系统 | 路径 |
|---|---|
| Windows | `%LOCALAPPDATA%\92k\bin\92k.exe` |
| macOS/Linux | `$HOME/.local/bin/92k` |

**不在 PATH 也没关系**：`h3lib.find_cli()` 会按这个顺序找 —— 环境变量 `N92K_CLI` → 上述默认路径 → PATH。想手动指定就设 `N92K_CLI`。

### 验证

```bash
92k --site cn doctor      # 期望 catalog_reachable: true
92k --version             # 需要 1.9 以上（creative_task 类接口的最低要求）
```

版本太旧：`92k --site cn update`。跨主版本才需要 `--confirm-major`。

### 一键脚本（可选）

懒人版，把「查 Python → 查 ffmpeg → 装 CLI → 引导登录 → 自检」串起来：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-windows.ps1
```

```sh
sh scripts/install-mac.sh
```

---

## 4. 令牌（关键，别搞错）

**去 https://92k.fun/225 生成一个令牌。**

拿到后在**自己的终端**里：

```bash
92k --site cn auth login
```

CLI 会隐藏输入，粘贴后回车即可。凭据存进系统凭据库（Windows Credential Manager / macOS Keychain）。

### 必须遵守的三条

1. **绝不把令牌贴到聊天、截图、命令行参数、配置文件里**。Agent 也不要索取，用户主动发来也不要转存
2. **不要让 Agent 帮忙输入**。登录必须由用户本人在本机终端完成 —— 隐藏输入的意义就在这
3. **令牌只对本站有效**，不要拿去配别的站点

### 验证

```bash
92k --site cn auth status
```

`authenticated: true` 且有 `wallets` 就对了。看余额：

- `basic_points`：基础积分
- `premium_points`：高级积分（`ai18-avatar-video` 扣这个池）

两个都是 0 就先去 https://92k.fun/225 同账号充值。一条 80 秒口播约 500 分。

### 常见报错

| 现象 | 原因 | 处理 |
|---|---|---|
| `configured: false` | 没登录过 | 跑 `auth login` |
| `authenticated: false` | 令牌失效/贴错 | 重新生成再 `auth login` |
| 登录成功但余额为 0 | 用的是另一个账号 | 确认令牌是在要用的账号下生成的 |
| `credential_store_available: false` | 系统凭据库不可用 | 按命令提示设该站点专用环境变量 `N92K_TOKEN_CN`，不要写成明文文件 |

---

## 5. 克隆音色（必须是自己账号的）

**去 https://92k.fun/226 克隆一个自己的音色。**

一段安静环境下的干声（别加背景音乐、别混响），录完等它处理完状态变 `OK`。

### 为什么不能用别人的

> **令牌只能使用自己账号下的音色。** 用别人的音色 id 会扣**对方账户**的余额，而且多数情况下直接报权限错误。

所以本 skill **故意不内置默认音色**：没填就报错，逼你去建自己的。

### 查自己的音色 id

```bash
92k --site cn speech voices --mine
```

返回里 `items[].id` 就是，填进 `h3config.json` 的 `voice_id`（或用 `--voice` 传）。

```json
{"data":{"items":[{"id":"cd105126e4254060a3ad75d70c8b374c","name":"我的音色","status":"OK","kind":"clone"}]}}
```

`status` 不是 `OK` 的别用，回网站重新处理。

---

## 6. 接口开通

```bash
92k --site cn api describe ai18-avatar-video
```

看 `execution.status`：

| 值 | 含义 | 能否跑 |
|---|---|---|
| `ready` | 可调用 | ✅ |
| `requires_review` / `not_verified` / `adapter_not_verified` | 平台侧未开通/未核验 | ❌ 需要账号下申请开通 |

开通后刷新本地目录：`92k --site cn catalog refresh`，再 `describe` 一次确认。

> 目录刷新偶尔会拿到旧缓存（返回里 `stale: true`），重试几次即可。

---

## 7. 跑第一条

```bash
python scripts/setup.py                                   # 全绿再往下
python scripts/init.py --project-dir "D:/口播测试" --photo "D:/我的照片.jpg"
# 改 文案.txt，每行一段
python scripts/tts.py     --config "D:/口播测试/h3config.json"   # 花钱：约 1 分/段
python scripts/split.py   --config "D:/口播测试/h3config.json"
python scripts/upload.py  --config "D:/口播测试/h3config.json"
python scripts/generate.py --config "D:/口播测试/h3config.json"        # 报价，不花钱
python scripts/generate.py --config "D:/口播测试/h3config.json" --yes  # 确认后跑
python scripts/compose.py --config "D:/口播测试/h3config.json"         # 出净片
```

---

## 8. 其他常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 中文乱码/UnicodeEncodeError | Windows 控制台默认 GBK | 脚本已设 UTF-8；若仍报错，先 `set PYTHONIOENCODING=utf-8` |
| 路径带中文或空格报错 | 个别 ffmpeg filter 对 `:` 敏感 | 项目放纯英文路径最稳；`compose.py` 已用相对路径规避 |
| `找不到 92k CLI` | 没装或不在 PATH | 见第 3 节，或设 `N92K_CLI` |
| 报价失败 `adapter_not_verified` | 接口未开通 | 见第 6 节 |
| 任务一直 `queued` | 云端排队（晚间高峰） | 正常现象，见 `cost.md` 的排队规律；别重复提交 |
| 生成失败 | 上游偶发 | 保留 quote handle，用 `api status` 核对，**不要自动重提**（可能已扣费） |
