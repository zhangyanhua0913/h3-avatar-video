# H3 数字人口播（云端版）

一张照片 + 一段配音 → 云端生成会开口说话的数字人视频，多段拼成一条干净成片。

**只出净片（画面 + 配音，无字幕）**。字幕、花字、片头片尾、封面交给剪辑层（footage-polish / 剪映）做——那样改样式不用重跑云端。

全程云端，本地不跑模型、不需要显卡，按成片秒数计费。

---

## 一、安装

**方式一（推荐）：WorkBuddy 界面导入**

1. 打开 WorkBuddy → 左侧「专家 · 技能 · 连接器」→ 技能
2. 「添加技能」→「上传技能」→ 选这个 zip
3. 新开一个任务才会生效

**方式二：手动放目录**

解压后把 `h3-avatar-video` 整个文件夹放到：

- 用户级（所有项目可用）：`~/.workbuddy/skills/`
- 项目级（只在某个项目）：`<项目>/.workbuddy/skills/`

---

## 二、第一次用：先自检

```bash
python scripts/setup.py
```

八项一次查完：Python、ffmpeg、92k CLI、版本、登录、余额、克隆音色、接口状态。缺什么直接告诉你**去哪补**。

### 要准备的四样

| 要什么 | 去哪 | 说明 |
|---|---|---|
| **92k CLI** | https://api8.92k.fun/api/agent/v1/install.md | 读说明再执行安装脚本，不用管理员权限 |
| **令牌** | **https://92k.fun/225** | 生成后在自己终端 `92k --site cn auth login` **隐藏输入**。绝不贴到聊天/截图/配置里 |
| **克隆音色** | **https://92k.fun/226** | 录自己的干声克隆。**令牌只能用自己的音色**，用别人的会扣对方余额 |
| **接口开通** | 同账号下申请 `ai18-avatar-video` | 未开通时 CLI 会拦报价 |

外加本机两样：**ffmpeg/ffprobe** 在 PATH、**Python 3.9+**（只用标准库，不用 pip）。

### 一键脚本（可选）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install-windows.ps1
```

```sh
sh scripts/install-mac.sh
```

会依次检查 Python / ffmpeg / CLI，缺 CLI 自动装，然后引导登录并跑自检。

> 卡住了看 `references/setup.md`，每条报错都有对照处理。

---

## 三、怎么用

```bash
# 0. 建项目
python scripts/init.py --project-dir "E:/我的口播" --photo "D:/我的照片.jpg"
# 改项目里的 文案.txt，每行一段

python scripts/plan.py     --config "<项目>/h3config.json"   # 先算预算（免费，没令牌也能跑）
python scripts/tts.py      --config "<项目>/h3config.json"   # 配音（约 1 分/段）
python scripts/split.py    --config "<项目>/h3config.json"   # 切镜头（免费）
python scripts/upload.py   --config "<项目>/h3config.json"   # 传素材（免费）
python scripts/generate.py --config "<项目>/h3config.json"        # 报价，不花钱
python scripts/generate.py --config "<项目>/h3config.json" --yes  # 确认后生成
python scripts/compose.py  --config "<项目>/h3config.json"   # 出净片（免费）
```

`plan.py` 会在花任何钱之前先告诉你：**切成几个镜头、每段多长、每段多少积分、合计多少、实际大概扣多少**。不联网、不需要令牌。

产出 `成片/口播净片.mp4`，拿去剪辑层加字幕。

也可以直接把需求丢给 Agent：「用 H3 照片口播把这张照片做成一条 60 秒口播」，它按 SKILL.md 自己跑。

---

## 四、几个必须知道的

- **默认只用 H3（`ai18-avatar-video`）**：同类里最便宜。换别的模型必须先跟客户说清单价和本次积分，同意后加 `--allow-other-model`，否则脚本直接拒绝
- **积分一路报清楚**：动手前 `plan.py` 预估 → 提交前 `generate.py` 报价（用途/单价/次数/合计/预计实扣）→ 做完后报实际扣了多少
- **不带 `--yes` 不花钱**：报价确认过再加 `--yes`
- **生成后必须抽帧看构图**：每段独立生成，机位会漂移，跑偏的用 `--redo 段号` 补
- **优先上午跑**：晚间高峰排队慢 3~5 倍
- **支持并发**：脚本已并发提交，80 秒成片约 15-25 分钟
- **没有的能力先去 92K 找**：`python scripts/findapi.py <关键词>`

成本明细见 `references/cost.md`，踩过的坑见 `references/pitfalls.md`，CLI 安全约定见 `references/92k-cli.md`。

<!-- sync-test 1796993605 -->
