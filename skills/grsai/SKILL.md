---
name: grsai
description: "用 Grsai 中转站生成与编辑图片和视频：Nano Banana 3/2.1/2/Pro（支持提示词图层拆分与原生透明）、GPT Image 2.6/2.5/2（支持透明背景与 GIF/SVG）、HappyWan（45s 全能视频）、Wan 3.0（30s）、MiniMax H3（对白音效）与 Agnes Video 2.5（2K）。支持文生图、参考图编辑、文/图/音/视频生视频、首尾帧、实时查模型状态与 Key 额度；不处理 LLM 文本对话。"
---

# Grsai 图片 / 视频

通过 Grsai 中转节点统一生成与编辑图片和视频，核心接口：

- `POST {base}/v1/api/generate` — 提交图片/视频生成任务（默认 `replyType=async`）
- `GET  {base}/v1/api/result?id=<task-id>` — 轮询异步结果
- `GET  {base}/client/common/getModelStatus?model=<id>` — 实时查模型在线/维护状态
- `POST {base}/client/openapi/getAPIKeyCredits` — 免费验 Key 与查限额积分
- `POST {base}/client/serverGrsai/getModelListV2` — 实时拉取官网最新模型目录

相关文件（相对本技能目录 `{baseDir}`）：

- CLI 脚本：[grsai.py](./scripts/grsai.py)（纯 Python 标准库，Windows 用 `python` 执行）
- 本地模型目录：[models.json](./data/models.json)
- 图片模型菜单：[image-models.md](./references/image-models.md)
- 视频模型菜单：[video-models.md](./references/video-models.md)
- 完整接口规范：[api-reference.md](./references/api-reference.md)

**本技能只做图片和视频，不做 LLM 文本对话。**

## 首次使用：免费验 Key

1. 先跑：`python {baseDir}/scripts/grsai.py check`
   - 该命令调用 `/client/openapi/getAPIKeyCredits`，**完全免费**验证 Key 是否有效、是否过期及额度类型（`type=0` 为账户不限额，`type=1` 返回剩余积分）。
2. 没有 Key 时提示用户去 <https://grsai.ai/zh/dashboard/api-keys> 获取，然后二选一配置：
   - 会话内临时：PowerShell `$env:GRSAI_API_KEY = "sk-..."` / Bash `export GRSAI_API_KEY="sk-..."`
   - 永久配置：写入 `~/.grsai/config.json` → `{"apiKey": "sk-..."}`
3. 仅当需要验证真实出图链路时再跑 `check --probe`（**会产生少量费用**，先征得用户同意）。

节点策略：优先国内直连 `https://grsai.dakka.com.cn`，遇连接失败/超时/429/5xx 自动回退全球节点 `https://grsaiapi.com`。可用 `--base-url` 或环境变量 `GRSAI_BASE_URL` 强制指定单节点。

## 交互流程

1. **判断意图**：文生图 / 图生图或编辑 / 透明背景或图层拆分 / 文生视频 / 首尾帧视频 / 多模态参考视频。
2. **给菜单**：用户未指定模型时，按 [image-models.md](./references/image-models.md) 或 [video-models.md](./references/video-models.md) 展示简洁菜单（模型名 + 定位 + 关键参数）。不确定官网是否刚上新或维护时，先跑 `grsai.py models --live` 或 `grsai.py status -m <model>`。
3. **确认关键参数**：
   - **视频必确认**：模型、时长（秒）、分辨率、画幅（及是否用首尾帧或参考视频——注意参考视频会按输入秒数叠加计费）。
   - **图片按需确认**：比例/像素尺寸、分辨率（`1K`/`2K`/`4K`）、透明背景或 `gif`/`svg` 输出格式。
4. **调用脚本**：脚本会在提交前自动预检模型是否维护（`--skip-status-check` 可跳过）；长视频任务提醒用户预计耗时 1–10+ 分钟。
5. **交付成品**：结果链接有效期仅 2 小时，脚本会自动下载到本地并按文件头校正扩展名（多图拆分结果按 `_1`/`_2` 保存）。交付时直接给出本地文件的可点击路径，说明模型、分辨率/时长与文件路径。

## 图片

常用主力模型（完整列表见 [image-models.md](./references/image-models.md)）：

- **Nano Banana 系列（Google Gemini 图像）**：
  - **`nano-banana-3`**（推荐旗舰）：1K/2K/4K（不支持 8K），支持通过**提示词直接控制图层拆分与原生 PNG 透明背景**（拆出多张图以数组返回，按单次调用计费）。
  - `nano-banana-2.1` / `nano-banana-2` / `nano-banana-pro` 及 `-cl` 通道；`nano-banana-fast` / `nano-banana-2-lite` / `nano-banana-pro-cl/vip/4k-vip` 易受上游风控影响进入维护，调用前建议确认状态。
- **GPT Image 系列（OpenAI）**：
  - **`gpt-image-2.6`**（1K，支持比例/像素、透明背景及 `outputFormat=png/gif/svg`）
  - **`gpt-image-2.6-flare`** / **`gpt-image-2.6-sunburst`**（1–4K 自定义像素、质量 `low/medium/high`、支持透明背景与 `gif`，**不支持比例字符串**）
  - 以及 `gpt-image-2.5` / `gpt-image-2` 全系。

```powershell
# Nano Banana 3 文生图 / 透明背景与图层拆分（通过提示词控制）
python {baseDir}/scripts/grsai.py image --model nano-banana-3 `
  --prompt "一只戴耳机的赛博朋克橘猫贴纸，原生透明背景，边缘干净" `
  --aspect-ratio 1:1 --image-size 2K `
  -o "grsai-output/cat_sticker.png"

# GPT Image 2.6 生成矢量 SVG 或动图 GIF
python {baseDir}/scripts/grsai.py image --model gpt-image-2.6 `
  --prompt "极简几何风格咖啡杯 Logo，干净线条，纯透明背景" `
  --background transparent --output-format svg `
  -o "grsai-output/coffee_logo.svg"

# GPT Image 2.6 Sunburst 高清图生图编辑（vip/flare/sunburst 传具体像素值）
python {baseDir}/scripts/grsai.py image --model gpt-image-2.6-sunburst `
  --prompt "把背景换成海边日落，保留人物与光影一致性" `
  -i "C:\path\to\input.png" --aspect-ratio 2048x1152 --quality high `
  -o "grsai-output/edit.png"
```

## 视频

全部 4 个视频模型（完整参数对照与提示词模板见 [video-models.md](./references/video-models.md)）：

- **`happywan`**（45s 长视频全能旗舰）：480p / 720p / 1080p，**2–45 秒**，官方直连免排队；支持首尾帧（与图/音/视频互斥）、≤50 张参考图、≤10 段参考视频（总长 ≤45s）、≤10 段参考音频（总长 ≤45s）。
- **`wan-3.0`**（高性价比多模态主力）：480p / 720p / 1080p，**2–30 秒**，官方直连免排队；接口与 `happywan` 完全一致，支持参考图/首尾帧/音频/视频。
- **`minimax-h3`**（中文对白与音效电影感）：480p / 768p / 1080p，**1–15 秒**（1080p ≤10 秒），画幅 `portrait`/`landscape`；支持中文对白、口型同步、音效设计、首尾帧、≤9 图、≤3 音频（不支持参考视频；`promptSkill` 默认开）。
- **`agnes-video-2.5`**（2K 多比例短视频）：720p / 1080p / **2k**，**4–12 秒**；支持 `16:9`/`9:16`/`21:9`/`4:3`/`1:1`/`3:4`、首尾帧及参考图/音频/视频。

```powershell
# HappyWan 15 秒电影感视频（支持参考图/音频/视频）
python {baseDir}/scripts/grsai.py video --model happywan `
  --prompt "深夜雨中的未来都市，男子手持蓝光金属球；0-5秒推进，5-10秒雨滴悬停，10-15秒传送门开启，配电影感低沉男声中文对白与暴雨雷声" `
  --duration 15 --resolution 1080p --aspect-ratio 16:9 `
  -i "C:\path\to\char.png" --video "https://example.com/motion_ref.mp4" `
  -o "grsai-output/scifi_rain.mp4"

# Wan 3.0 首尾帧过渡（注意：首尾帧不能与 -i / --audio / --video 同用）
python {baseDir}/scripts/grsai.py video --model wan-3.0 `
  --prompt "镜头缓慢推近，清晨薄雾散去，画面从黑白水墨渐变到暖阳实景" `
  --first-frame "C:\path\to\start.png" --last-frame "C:\path\to\end.png" `
  --duration 6 --resolution 720p --aspect-ratio 16:9 `
  -o "grsai-output/transition.mp4"

# MiniMax H3 中文对白剧情片段
python {baseDir}/scripts/grsai.py video --model minimax-h3 `
  --prompt "咖啡馆窗边对话，暖色胶片质感，女子抬头微笑说：'好久不见。'" `
  --duration 10 --resolution 1080p --aspect-ratio landscape `
  -o "grsai-output/cafe.mp4"
```

## 目录同步、状态与辅助命令

```powershell
# 查看本地模型目录 / 实时拉取官网最新模型 / 同步更新本地 models.json
python {baseDir}/scripts/grsai.py models --type all
python {baseDir}/scripts/grsai.py models --live
python {baseDir}/scripts/grsai.py models --sync

# 实时查询模型是否维护中
python {baseDir}/scripts/grsai.py status -m nano-banana-3 -m happywan -m wan-3.0

# 免费查询 API Key 有效性、额度类型与剩余积分
python {baseDir}/scripts/grsai.py credits

# 超时后用任务 ID 继续拉取并下载结果
python {baseDir}/scripts/grsai.py result --id 14-xxxx -o "grsai-output/out.mp4"

# Dry-run：只检查请求体 JSON，不扣费不发请求
python {baseDir}/scripts/grsai.py video --model happywan -p "test" -r 720p -d 5 -a 16:9 --dry-run
```

## 注意事项

- **不要编造模型名或最新价格**：模型是否在线或上新，以 `models --live` / `status` 为准；具体计费以 Grsai 控制台为准（注意 `happywan`/`wan-3.0`/`agnes-video-2.5` 传入参考视频时，总费用 = 生成秒数 + 输入参考视频秒数，均按生成分辨率单价计费）。
- **参考素材体积**：本地图片/音频/视频会自动转 base64 data URI；大文件（尤其是参考视频）建议传公网 URL 以防请求体超限。
- **失败定位**：脚本出错会输出 `{"ok": false, "error": ..., "message": ...}`，向用户清晰说明原因（维护中/参数互斥/违规/额度不足/超时）。
