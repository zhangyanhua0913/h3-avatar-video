# 92K CLI 用法与安全约定

这个 skill 所有云端能力都走 92K CLI。记住它的规矩，比记住具体命令更重要。

官方接入说明：https://api8.92k.fun/api/agent/v1/install.md

---

## 一、绝不碰的三件事

### 1. 令牌不进入聊天

**令牌不进入聊天、URL、命令行参数或项目文件。**

- 用户要登录，让他自己在终端跑 `92k --site cn auth login`，CLI 隐藏输入
- 用户主动把令牌发到聊天里，也不转存、不写文件、不回显
- 不要在 `--input` 的 JSON 里塞令牌

凭据落在系统凭据库（Windows Credential Manager / macOS Keychain）。凭据库不可用时按 CLI 提示配 `N92K_TOKEN_CN` 环境变量，不落明文文件。

### 2. 收费前必须让人点头

任何花钱的调用，先报价、把四样东西讲清楚，确认后再执行：

| 必须告知 | 例子 |
|---|---|
| **用途** | 生成 9 段照片口播画面 |
| **单价** | 报价 4.5 分/秒，实测实扣约 6.2 分/成片秒 |
| **次数** | 9 段 / 共 79 秒 |
| **预占上限** | 预占 471 分，多余自动退回 |

本 skill 的 `generate.py` 已经把这条做成硬闸门：**不带 `--yes` 永远只报价**。别为了少打一个参数绕过它。

用户改了范围（段数、分辨率、用途）就**重新确认**，旧授权不覆盖新范围。

### 3. 不确定已受理的收费请求，不要重提

超时、`result_unknown`、网络断——**都可能已经受理并扣费**。这时：

- 保留原 quote handle / request-id
- 用 `api status <slug> --quote <handle>` 或 `api job status <slug> --request-id <id>` 核对
- 核对清楚再决定，**不要自动重提**

重提一次就是多扣一次钱。

---

## 二、按需取能力（不要批量安装）

需要手上没有的能力时：

```bash
92k --site cn api search <关键词>          # 先看摘要
92k --site cn api describe <选中的slug>    # 只 describe 你选中的那一个
92k --site cn skill search <关键词>
92k --site cn skill describe <slug>
```

规矩：

- **先摘要，再 describe 选中的**，不要批量拉目录、不要 `skill load` 一堆用不上的
- 只有 `execution.status == ready` 才能直接调，其余（`requires_review` / `not_verified`）要用户去平台开通
- `validation_level` 是可信度提示：`sampled` = 有抽样实测；`automated` = 只过了机器检查；`not_checked` = 没检查过。机器检查不等于业务一定成功
- 需要上传/下载、流式、异步或特殊依赖的条目，按它的 `execution.kind` 走，不要拿普通 JSON 硬套
- 不往项目根目录装东西；Skill 缓存放用户缓存目录

本 skill 的快捷入口：

```bash
python scripts/findapi.py 对口型
python scripts/findapi.py --describe ai18-avatar-video
```

---

## 三、四种接口类型怎么调

| `execution.kind` | 调用方式 | 本 skill 用到的 |
|---|---|---|
| `quoted_task` | `api quote` → 确认 → `api create --quote --confirm` → `api status` → `api result --save` | **`ai18-avatar-video`** |
| `creative_task` | 同上（1.9+ 支持，input 是 `{"video":{...}}`） | 同上的底层类型 |
| `native_speech` | `speech quote/create/status/result` | **配音 `tts.py`** |
| `async_json` | `api call --request-id` + `api job status/result` | 暂未用 |
| `json_read` | `api read <slug>`（免费只读） | 暂未用 |

### quoted_task 完整链条

```bash
92k --site cn api quote  <slug> --input q.json      # → quote_handle + review_hash + points + expires
92k --site cn api create <slug> --quote <h> --confirm <hash>   # 提交
92k --site cn api status <slug> --quote <h>         # → status / billing.charged_points
92k --site cn api result <slug> --quote <h> --save <未存在的路径>
```

- 报价有效期 **3 分钟**，过期重新 quote
- `result` 的 `--save` 路径必须**尚不存在**，否则报 `output_unavailable`
- 查询和下载**不再收费**，可以放心重试

### 上传素材

```bash
92k --site cn api upload <slug> --file <路径> --kind image|audio|video
# 返回 details.review_hash → 确认上传
92k --site cn api upload <slug> --file <路径> --kind audio --confirm <review_hash>
```

上传免费，但要二次确认（防误传）。返回的 `asset_id` 填进 input 的 `approved_images` / `approved_audio`。

### 配音专用

```bash
92k --site cn speech models
92k --site cn speech voices --mine
92k --site cn speech quote  --input tts.json     # {"text","voice_id","format":"wav"}
92k --site cn speech create --quote <h> --confirm <hash>
92k --site cn speech status --quote <h>          # 看 state 字段，不是 status
92k --site cn speech result --quote <h> --save <路径>
```

- **只收 wav**，mp3 会被拒；转码在本地做
- 600 字内短稿用绑定 model，超长（≤10000 字）走长稿模型，脚本不自动切分多次收费

---

## 四、排查命令

```bash
92k --site cn doctor           # 环境、目录可达性、凭据来源
92k --site cn auth status      # 登录状态 + 双钱包余额
92k --site cn catalog refresh  # 手动刷目录（返回 stale:true 就重试）
92k --site cn update           # 更新程序
```

常见错误码：

| 错误 | 含义 | 处理 |
|---|---|---|
| `adapter_not_verified` | 接口未通过 CLI 适配验收 | 用户去平台开通，别硬试 |
| `requires_review` | 需要审核 | 同上 |
| `client_upgrade_required` | CLI 太旧 | `92k --site cn update` |
| `api_contract_changed` | 契约/价格变了 | **不要按新价静默执行**，重新向用户确认 |
| `output_unavailable` | 保存路径已存在或不可写 | 换一个不存在的路径 |
| `skill_permissions_required` | Skill 要额外权限 | 核对 capabilities/requirements，用户确认后 `--confirm-permissions` |

---

## 五、一句话总结

**检索按需、收费先问、令牌不碰、超时不重提。**
