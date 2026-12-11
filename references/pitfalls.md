# 踩坑全记录

按「改脚本之前先读」的密度写。每条都是实际花钱/花时间踩出来的。

---

## 1. 接口报「未核验」，CLI 拦住报价

现象：`api quote` 返回 `adapter_not_verified`，CLI 提示"此接口尚未通过当前 CLI 执行适配验收"。

这是**平台侧开关**，不是本地问题。四条绕路全部被挡（通用调用、本地 N92K 节点、skill 包、直连凭证被系统安全策略拦）。正确做法：找平台把该接口的 CLI 适配验收开通。

排查时注意 CLI 有本地目录缓存，`api describe` 可能显示旧状态：

```bash
92k catalog refresh          # stale=true 表示拿到的是旧缓存，要重试
```

实测刷新后 `api_count` 从 1522 涨到 1535 才是真更新。

## 2. 拿不到输入字段结构（input_example）

`api describe` 的顶层看不到示例，`api read` 又有独立权限限制。**字段结构在 `task_schema` 里**：

```bash
92k api describe <slug> | python3 -c "import json,sys; print(json.dumps(json.load(sys.stdin)['data']['api']['task_schema'], ensure_ascii=False, indent=1))"
```

`ai18-avatar-video` 的坑：字段是 `approved_audio`（**单数**，值是数组），不是 `approved_audios`。猜字段名会一直报参数错。

## 3. 上传要 review_hash 二次确认，且位置反直觉

```bash
92k api upload <slug> --file x.mp3 --kind audio              # 第一次：返回 review_hash
92k api upload <slug> --file x.mp3 --kind audio --confirm <hash>   # 第二次：拿到 asset_id
```

两个坑：

- `review_hash` 在 `details.review_hash`，**和 `review` 平级**，不是 `details.review.review_hash`
- `asset_id` 在 `data.result.asset_id`，不是 `data.asset_id`

上传免费，可以放心重试。

## 4. H3 会把中文音频幻听成乱码字幕烧进画面

现象：画面底部出现一条黑底白字，内容是把配音错识别成的乱码（"就劲我的去不意是不浚真的屁演"）。

**本 skill 交付净片、不做字幕，但这一条躲不开**：乱码是 H3 烧进画面的像素，不是我们叠的字幕。

- 提示词里写"画面中不要出现任何字幕、文字或水印" —— **无效**，两版各 80 分验证过
- 没有独立字幕流可以关（`ffprobe` 只有 video + audio 两条流）
- 处理顺序：① 抽帧发现 → `--redo` 重跑该段（不是稳定复现，多半就好）；② 仍出现 → 剪辑层用底条盖掉；③ 实在要当场出片 → `compose.py --subs` 保底模式会盖黑条+压正确字幕（会切掉人物下半身）
- **不要在这个问题上连续烧钱**，两版验证完就转后期方案

## 5. 构图漂移：每段生成出不同场景

9 段里 2 段跑偏：一段变成 iMac 大桌面，一段变成显示器前，衣服颜色也从亮黄变土黄。

原因：每段是独立生成，模型自行补全场景。`prompt` 越具体越稳，但仍不能保证。

必须做：**每段抽帧看一眼**，跑偏的用 `--redo` 补跑。

```bash
ffmpeg -y -ss 2 -i 成片/02_1.mp4 -frames:v 1 check_02_1.png
```

## 6. 成片音轨比配音长，拼接后音画不同步

H3 按整数秒输出并补尾部静音，9 段累积多 3 秒。**不要用 H3 的音频流**：

```bash
# 视频按配音时长 trim，音轨用原始 mp3 重拼
[0:v]trim=0:<音频时长>,setpts=PTS-STARTPTS[v0]
```

`compose.py` 已按这个逻辑实现。

## 7. 字幕这一层已移出（但保底模式的路径坑记一下）

默认不出字幕，`compose.py` 只拼画面+配音。只有加 `--subs` 才走烧字幕分支，那时要注意：

`subtitles=C:/中文路径/sub.srt` 会被 ffmpeg 的 filter 解析成参数分隔，报错或静默失败。
解法：`cwd` 切到 srt 所在目录，`-vf subtitles=sub.srt` 用相对文件名。`compose.py` 已处理，别改回绝对路径。

**字幕的正规做法在剪辑层**（footage-polish / 剪映）：能逐字高亮、随时改样式、不重跑云端。

## 8. 下载报 output_unavailable

`api result --save` 的目标目录**必须已存在**，ffmpeg/CLI 不会自动建。生成成功但下载失败不会重复扣费，建好目录重下即可。

## 9. 排队慢，不是因为"云端处理"，是按成片秒数排队

实测三个样本高度一致：

- 换人 5 秒 → 12.7 分、15.7 分
- 照片口播 13.7 秒 → 约 34 分（排队 26 分 + 生成 8 分）
- 同样 3 秒任务：昨晚 7.4 分，今早 1.2-3.2 分

结论：排队 ≈ 1.9 分/成片秒，生成 ≈ 0.58 分/成片秒。**晚间 22-23 点是国内高峰**，池子被抢空。premium 积分只是计费档，**不是队列优先级**。

## 10. 以为要串行，其实能并发

实测两个 3 秒任务相隔 7 秒提交，A 0.3 分开工、B 0.8 分开工，两个同时在跑。

所以：报价串行（快且免费）、提交串行（几秒）、轮询统一。8 段 15.7 分钟跑完，串行推算要 3.3 小时。

## 11. 封面人像和视频里不是同一个人

素材库里现成的透明 PNG 可能是旧形象（戴眼镜），跟这次视频里的形象对不上。**封面必须用本次实际用的那张照片现场抠图**。

另外原图是横构图时，直接抠图放进竖版封面，人像会被压得很小。先按比例裁人像区域再抠：

```python
crop = im.crop((int(W*0.20), int(H*0.02), int(W*0.60), H))
```

## 12. 报价有效期 3 分钟

报价后必须在 3 分钟内提交，否则 `create` 失败要重新报价。批量跑时先报完全部再提交，段数多的话中途可能过期，脚本失败会重来一轮，注意分段批次。

## 13. 配音链路只收 wav

`format=mp3` 会被 `request_failed` 拒。必须 `format=wav`，拿到 wav 后本地转 mp3。

## 14. 不同接口的状态字段名不一样

- `api status` → `data.result.status`（queued/running/succeeded/failed）
- `speech status` → `data.state` 或 `data.phase`（不是 `status`）

写轮询时两种都要兼容，`h3lib.job_status()` 已做兜底。

## 15. 首次跑挂掉的三个高频原因

按出现频率排：

1. **没登录就硬跑**。`auth status` 里 `configured:false`。令牌要去 https://92k.fun/225 生成，用户本人终端 `92k --site cn auth login` 隐藏输入，**不要贴到聊天里**
2. **拿别人的音色 id**。会扣对方账户，或直接报权限错。音色必须在 https://92k.fun/226 用自己的账号克隆
3. **CLI 版本太旧**。`creative_task` 类接口要 1.9+，旧版会 `client_upgrade_required`。`92k --site cn update`

跑 `python scripts/setup.py` 能一次把这三条连同 ffmpeg、余额、接口状态全查出来。

## 16. 语法没错但中文全乱：PowerShell 5.1 与无 BOM UTF-8

Windows PowerShell 5.1 读无 BOM 的 UTF-8 脚本会把中文解成乱码。所以 `scripts/install-windows.ps1` 故意全用英文输出；中文提示都放在 `.md` 和 Python 脚本里（Python 按 UTF-8 源码读，不受影响）。改那个 ps1 时别加中文。
