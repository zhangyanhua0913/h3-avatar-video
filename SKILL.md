---
name: h3-avatar-video
description: |
  【云端照片口播】用一张静态照片 + 一段配音，调云端 MiniMax H3 接口生成"会开口说话"的数字人口播视频（口型/眨眼/微手势同步），多段拼接成一条干净成片。只出「画面+配音」净片，不烧字幕——字幕交给剪辑层（footage-polish / 剪映）做。适用于「一张照片做成口播」「照片开口说话」「数字人口播」「不用显卡做口播」「批量产口播视频」「H3 照片口播」。
  默认只用 H3（ai18-avatar-video，同类里最便宜）；换别的模型必须先征得客户同意。每次生成前必须把预计扣多少积分说清楚，客户点头才提交。
  没有令牌也能跑：plan.py 输出镜头规划与积分预算，不花钱不联网。
agent_created: true
version: 1.1.0
display_name: "H3 照片口播（云端生成·92K 接口版）"
display_name_en: "H3 Photo Talking Avatar (Cloud API Edition)"
description_zh: "用一张静态照片加一段配音，调云端 MiniMax H3 生成会对口型、会眨眼、有微手势的数字人口播视频，多段拼接成一条整片，只交付画面加配音的净片。全程云端，不需要本地显卡。使用边界：需自备 92K 账号与令牌、自己的克隆音色，并开通 ai18-avatar-video 接口；生成按成片秒数扣积分，约 6.2 积分每秒，一条 80 秒口播约 500 积分，以平台账单为准；默认只使用 H3 这一最便宜模型，没有令牌时仍可先用它算出镜头规划与积分预算。"
description_en: "Turn one static photo plus a voice track into a talking avatar video through the cloud MiniMax H3 API: lip sync, blinks and subtle gestures, split into shots and merged into one clean master with picture and voice only. Fully cloud based, no local GPU needed. Boundary: requires a 92K account, a token, your own cloned voice and access to ai18-avatar-video; billing is about 6.2 credits per finished second, roughly 500 credits for an 80 second clip; H3 is the only model used by default, and without a token it still returns a shot plan and credit estimate."
---

# H3 数字人口播（云端版）

## 定位

一张照片 → 一段声音 → 一个会开口讲话的人。

**这个 skill 只干两件事：生成会说话的视频、把多段拼成一条整片。字幕不做。**

理由：字幕要跟着账号模板走，样式经常改、要逐字高亮、要跟封面风格统一。把它焊在生成环节，等于每换一次样式就要重跑一遍云端（一条 80 秒片子 500 分）。所以这里交付**净片**（画面 + 配音，无任何文字），字幕在剪辑层加，改样式不花钱。

| 环节 | 谁做 |
|---|---|
| 文案 / 配音 | 本 skill（92K 克隆音色） |
| 照片开口说话 | 本 skill（H3 云端接口） |
| 拼接成整片 | 本 skill |
| **字幕 / 花字 / 片头片尾 / 封面** | **剪辑层**（footage-polish、剪映等） |

和另外两条容易混的路线区分：

| 路线 | 起点 | 适合 |
|---|---|---|
| **本 skill（H3 照片口播）** | **一张静态照片** | 没有拍摄条件、想批量产出、人物形象固定 |
| character-swap（换人） | 一段真人动作视频 | 想借真人动作和手势，只换脸 |
| footage-mix（混剪） | 一堆实拍素材 | 有素材库，做剪辑向内容 |

## 首次使用：先自检，别猜

```bash
python scripts/setup.py
```

一条命令把八件事查完：Python、ffmpeg、92k CLI、版本、登录、余额、克隆音色、接口状态。缺什么它会直接告诉你**去哪补**，全绿了才往下走。

要准备的四样东西（自检会逐项核对）：

| 要什么 | 去哪 | 说明 |
|---|---|---|
| **92k CLI** | `https://api8.92k.fun/api/agent/v1/install.md` | 读说明再执行安装脚本，不用管理员权限。Windows 默认装到 `%LOCALAPPDATA%\92k\bin\92k.exe` |
| **令牌** | **https://92k.fun/225** | 生成后在自己终端跑 `92k --site cn auth login` **隐藏输入**。**绝不贴到聊天、截图、命令行参数或项目文件里** |
| **克隆音色** | **https://92k.fun/226** | 录一段自己的干声克隆。**令牌只能用自己的音色**，用别人的会扣对方余额 |
| **接口开通** | 同 92K 账号下申请 `ai18-avatar-video` | 没开通时 CLI 会拦报价，自检里会显示具体状态 |

另外两样本机依赖：

- **ffmpeg / ffprobe** 在 PATH（Windows：`winget install Gyan.FFmpeg`；macOS：`brew install ffmpeg`）
- **Python 3.9+**（只用标准库，不需要 pip 装包）

> 客户第一次装完就跑 `setup.py`，把输出整段发给你——比来回问"你装了什么"快十倍。详细排障见 `references/setup.md`。
>
> 命令里的 `python` 如果报"找不到命令"，Windows 上换成 `py`，macOS 换成 `python3`；下文示例不再重复说明。

**还没开户、没令牌？不用等。** `plan.py` 不依赖令牌也能跑，先把镜头数和积分预算算给客户看（见 0.5 步），开户后接着走后面的流程。

## 收费规矩（硬约束，不许简化）

**默认只用一个模型：`ai18-avatar-video`（H3）——同类里最便宜。**
换模型前必须做两件事，缺一不可：

1. 把**这个模型的单价、本次预计积分**明确告诉客户；
2. 客户明确同意后，命令加 `--allow-other-model`。不加这个参数，脚本会直接拒绝执行并说明原因。

**花钱的动作一律先报价，客户点头才执行。**

```bash
python scripts/plan.py --config ...            # 免费、免令牌：先算镜头数与预算
python scripts/generate.py --config ...        # 只报价，打印「用途/单价/次数/合计/预计实扣」，不扣费
python scripts/generate.py --config ... --yes  # 客户确认后才带 --yes 提交
```

**积分要在三个时点都讲清楚，一个都不能漏：**

| 时点 | 说什么 | 谁提供 |
|---|---|---|
| 动手前 | 会有几个镜头、大概多少秒、预计扣多少分（区间） | `plan.py`（免费、免令牌） |
| 提交前 | 用途、单价、次数、合计预占、预计实扣 | `generate.py`（不带 `--yes`，免费） |
| 做完后 | 本轮实际扣了多少分（逐段 + 合计） | `generate.py` 结尾汇总 + 平台账单 |

客户改了口径（段数变、分辨率变、模型变、用途变）就**重新确认**，不要拿旧授权接着跑。

转述给客户的话术示例：

> 这次用 H3（672p/16:9）生成 9 个镜头、成片共 79 秒，报价约 5.6 分/秒，预占 500 分，实际按成片秒数结算，预计实扣 445~484 分，多余自动退回。确认就跑。

报数只报脚本打印出来的真实值，**不要凭印象估**。拿不到报价（没令牌/接口没开）就直说"目前只能按公开价目估算"，不要编精确数字。

## 目录结构

```
h3-avatar-video/
  SKILL.md
  README.md                 给别人看的安装说明
  h3config.example.json     配置模板，拷成 h3config.json 改
  scripts/
    setup.py                首次自检：环境/令牌/音色/接口一次查完
    plan.py                 镜头规划 + 积分预算（免费、免令牌、不联网）
    init.py                 建项目 + 写配置
    tts.py                  文案 → 分段配音
    split.py                按 14 秒上限切镜头
    upload.py               上传照片+音频拿 asset（免费）
    generate.py             报价 → 确认 → 并发提交/轮询/下载（核心）
    compose.py              拼接成净片（无字幕）
    cover.py                可选：出横竖封面（依赖 footage-polish）
    findapi.py              手上没有的能力，去 92K 按需找接口
    install-windows.ps1     一键安装/检查（Windows，英文输出防编码乱码）
    install-mac.sh          一键安装/检查（macOS/Linux）
    h3lib.py                公共库：CLI/ffmpeg 定位、配置、日志
  references/
    setup.md                首次安装排障清单
    92k-cli.md              CLI 用法、令牌与收费的安全约定
    pitfalls.md             踩坑全记录（改之前先读）
    cost.md                 成本与耗时实测数据
```

## 流程（0→7，每步可单独重跑，已完成的不重做）

### 0. 自检

```bash
python scripts/setup.py
```

### 0.5 先算预算（免费，没令牌也能跑）

```bash
python scripts/plan.py --config "<项目>/h3config.json"
```

产出：**几个镜头、每段多长、每段多少分、合计预占、预计实扣区间**。纯本地计算，不联网、不扣分，客户还没开户也能先看清楚要花多少。

- 时长口径：已配音的项目读真实音频时长；还没配音就按 4.9 字/秒估算（中文口播实测，其他音色用 `--chars-per-sec` 调）
- 没有 `h3config.json` 时也能直跑：`--script 文案.txt --photo 照片.jpg`
- 加 `--json` 给程序用；加 `--live`（需已登录）拉平台真实报价
- **这个脚本的输出就是给客户看的"预计扣多少积分"**，报价阶段不要跳过它

### 1. 初始化

```bash
python scripts/init.py --project-dir "E:/自媒体/新口播" --photo "D:/照片.jpg"
```

产出项目目录 + `h3config.json` + `文案.txt` 模板。改文案（**每行一段**，一行 = 一段配音）。

### 2. 配音

```bash
python scripts/tts.py --config "<项目>/h3config.json"
```

- 按行切段，逐段合成，产物 `配音/01.mp3…` + `配音清单.json`
- 成本：约 1 分/段（实测 6 段 6 分）
- 平台这条链路**只收 wav**，脚本内部已转 mp3，别自己改
- 没填 `voice_id` 会直接报错并给 https://92k.fun/226 的指引

### 3. 切镜头

```bash
python scripts/split.py --config "<项目>/h3config.json"
```

- 接口单次上限 15 秒，按 `split_at`(默认 14) 切，留余量
- 长段切成 N 段时，文案按字数比例分摊（后面剪辑加字幕时才能对齐）
- 免费

### 4. 上传素材

```bash
python scripts/upload.py --config "<项目>/h3config.json"
```

- 照片传一次，分段音频逐条传，产物 `素材asset.json`
- 上传免费，但需要 `review_hash` 二次确认（脚本已处理）
- 已传过的跳过，可反复跑

### 5. 报价 → 确认 → 生成

```bash
python scripts/generate.py --config "<项目>/h3config.json"          # 报价，不花钱
python scripts/generate.py --config "<项目>/h3config.json" --yes    # 确认后正式跑
```

- **并发提交**是这套东西的关键：串行 80 秒成片要 3 小时，并发 15-25 分钟
- 产物 `成片/<段名>.mp4`，状态写 `生成状态.json`
- 断点续跑：重跑会跳过已完成段；`--redo 05` 强制重做，`--only 05,06` 只跑指定段

### 6. 抽帧验收（必做）

```bash
ffmpeg -y -ss 2 -i 成片/02_1.mp4 -frames:v 1 check.png
```

**H3 每段独立生成，机位/场景会漂移**。实测 9 段里有 2 段跑到了别的场景（土黄T恤+iMac 桌面）。逐段抽帧看一眼，跑偏的用 `--redo` 补跑。这一步免费，漏了要花 60-85 分重来。

### 7. 拼接出净片

```bash
python scripts/compose.py --config "<项目>/h3config.json"
```

产物 `成片/口播净片.mp4`：画面 + 配音，**无字幕**。

- 每段按配音时长 trim，**丢弃 H3 自带音轨、用原始配音重拼**（否则音画越走越歪）
- 画面直接 copy 不二次编码，不掉画质
- 后续接 footage-polish / 剪映做逐字字幕、片头片尾、封面

### 8. 封面（可选）

```bash
python scripts/cover.py --config "<项目>/h3config.json" --title "第一行|第二行" --subtitle "副标题"
```

依赖 `footage-polish`（rembg 抠图），没装就跳过，不影响成片。

## 关键参数

| 参数 | 建议 | 说明 |
|---|---|---|
| `slug` | **保持 `ai18-avatar-video`** | 默认 H3，同类里最便宜。换其他模型要先报单价和积分、客户同意后再加 `--allow-other-model` |
| `resolution` | **672p** | 价格反而比 608p 低约 9%，分辨率还更高，没理由用 608p（见 cost.md） |
| `ratio` | 16:9 / 9:16 | 竖版口播用 9:16 |
| `seconds` | 3~15 | 脚本按音频时长自动取整并 clamp |
| `prompt` | 见模板 | 描述人物/场景/动作，写具体；模糊的 prompt 会让每段跑出不同场景 |

## 成本与耗时（实测）

| 项目 | 数值 |
|---|---|
| 默认模型 | `ai18-avatar-video`（H3），同类里价目最低 |
| 报价预占 | 608p：17+5×秒；672p：16.5+4.5×秒 |
| 实扣 | 约 6.2 分/秒（按实际输出秒数，多余退回） |
| 5 秒单条 | 预占 42，实扣约 31 |
| 80 秒成片 | 约 500 分（9 段） |
| 配音 | 约 1 分/段 |
| 排队 | 晚间 22-23 点高峰 2.5 分/成片秒；上午 0.4~1.1 分/成片秒 |
| 并发 | 支持，8 段并发 15.7 分钟（串行要 3.3 小时） |

`plan.py` 就是按上面这套口径算预算的，客户在花钱前就能拿到"几个镜头 / 多少秒 / 多少分"。

**优先上午/白天跑**，晚间高峰排队翻几倍。

## 六条铁律

1. **不带 `--yes` 不花一分钱**：报价先给客户看，用途/单价/次数/合计/预计实扣确认过再提交
2. **只默认 H3，换模型必须先问**：别的模型要先说清单价和本次积分、客户同意后，才加 `--allow-other-model`
3. **每次都要报积分**：动手前（plan.py 预估）、提交前（报价）、做完后（实扣），三个时点都讲，不许含糊带过
4. **别串行等**：报价串行、提交串行、轮询统一，任务在云端并发排队
5. **别省抽帧验收**：构图漂移重跑一段要 60-85 分，抽帧是免费的
6. **别用 H3 音轨**：它按整数秒补静音，9 段能累积 3 秒偏差，必须用原始配音重拼

## 扩展到别的能力

这个 skill 只覆盖「照片口播」。以后要生成别的（对口型、换人、图生视频、音乐、数字人模板……），**先去 92K 上找，不要自己从零造**：

```bash
python scripts/findapi.py 对口型             # 接口 + Skill 一起搜
python scripts/findapi.py --describe <slug>  # 看选中项的完整参数契约
```

规则（来自官方接入说明）：先检索摘要 → 只 describe 选中的那一个 → 状态是 `ready` 才调；不批量拉目录、不往项目里堆一堆用不上的接口。详见 `references/92k-cli.md`。

## 已知限制

- 中文音频在**特定条件下**会被 H3 幻听成乱码字幕烧进画面底部（2026-12-10 那版出现过，次日同样参数没出现）。集成后处理是：抽帧时留意底部，出现就重跑该段（提示词加"不要字幕"实测无效）。净片交付给你时若发现底部有字，属于这条，剪辑层也可用底条盖掉
- 单次最长 15 秒，更长的内容靠切段 + 拼接
- 同一人物多段之间，场景/机位不保证一致，必须抽帧筛选
- 生成结果无法精确复现，同一输入两次出片细节不同

详细排错见 `references/pitfalls.md`，成本实测见 `references/cost.md`。
