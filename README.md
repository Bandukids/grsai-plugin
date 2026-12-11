<div align="center">
  <img src="assets/logo.svg" alt="Grsai Plugin Logo" width="96" height="96" />
  <h1>Grsai Agent Plugin &amp; Skill</h1>
  <p>
    <strong>Multi-Agent Image &amp; Video Generation Plugin for Antigravity, Claude Code, Gemini CLI, Codex, Cursor, and DeepSeek Harness (DSH)</strong>
  </p>
  <p>
    Nano Banana 3 · GPT Image 2.6 (PNG/GIF/SVG) · HappyWan (45s) · Wan 3.0 (30s) · MiniMax H3 · Agnes Video 2.5 (2K)
  </p>
</div>

---

通过 [Grsai](https://grsai.ai/zh/models) 统一中转接口（国内直连 `grsai.dakka.com.cn` 优先，自动回退全球节点 `grsaiapi.com`）在各类 AI Coding Agent 中生成与编辑图片和视频。纯 Python 标准库实现，**零第三方依赖**，内置官网实时模型同步、维护状态预检和免费 API Key 校验。

## 一键安装 / Quick Install

本仓库采用多生态清单结构（`plugin.json` + `.claude-plugin/` + `gemini-extension.json` + 标准 `skills/grsai/SKILL.md`），一份仓库兼容主流 Agent：

| Agent / 生态 | 安装方式 |
| --- | --- |
| **skills.sh / Codex / Cursor / Windsurf / DeepSeek Harness (DSH)** | `npx skills add Bandukids/grsai-plugin` |
| **Google Antigravity** | `agy plugin install https://github.com/Bandukids/grsai-plugin` |
| **Claude Code** | `/plugin marketplace add Bandukids/grsai-plugin` 然后 `/plugin install grsai@grsai-plugin` |
| **Gemini CLI** | `gemini extensions install https://github.com/Bandukids/grsai-plugin` |
| **DeepSeek Harness (DSH) / 手动安装 Skill** | 将本仓库 `skills/grsai` 复制到 `~/.agents/skills/grsai` |

## 支持模型 / Supported Models

### 图片模型 (20)
- **Nano Banana 系列（Google Gemini 图像）**
  - `nano-banana-3` — 1K / 2K / 4K（不支持 8K），支持**提示词控制图层拆分与原生 PNG 透明背景**（多图数组返回按单次调用计费）
  - `nano-banana-2.1` / `nano-banana-2` / `nano-banana-pro` 及 `-cl` / `-vip` / `-lite` / `-fast` 变体
- **GPT Image 系列（OpenAI）**
  - `gpt-image-2.6` — 1K，支持透明背景与 `outputFormat=png/gif/svg`
  - `gpt-image-2.6-flare` / `gpt-image-2.6-sunburst` — 1–4K 自定义像素、`quality=low/medium/high`、支持透明背景与 `gif`
  - `gpt-image-2.5` / `gpt-image-2` 全系（含 `-flare` / `-sunburst` / `-vip`）

### 视频模型 (4)
| 模型 | 分辨率 | 时长 | 多模态能力 |
| --- | --- | --- | --- |
| `happywan` | 480p / 720p / 1080p | 2–45 秒 | 官方直连免排队；首尾帧、≤50 图、≤10 视频（总长 ≤45s）、≤10 音频（总长 ≤45s） |
| `wan-3.0` | 480p / 720p / 1080p | 2–30 秒 | 官方直连免排队；与 `happywan` 同套接口，支持图/音/视频/首尾帧 |
| `minimax-h3` | 480p / 768p / 1080p | 1–15 秒（1080p ≤10s） | 中文对白、口型同步、音效设计、首尾帧、≤9 图、≤3 音频 |
| `agnes-video-2.5` | 720p / 1080p / **2k** | 4–12 秒 | 多画幅短视频、首尾帧、支持图/音/视频参考 |

> 注：首尾帧（`firstFrame`/`lastFrame`）与参考素材（`images`/`audios`/`videos`）互斥；`happywan` / `wan-3.0` / `agnes-video-2.5` 传入参考视频时按输入视频秒数与目标分辨率单价叠加计费。

## 核心特性

- **零依赖纯 Python 3**：只用标准库 `urllib`，Windows / macOS / Linux 开箱即用。
- **双节点自动回退**：默认优先国内直连 `grsai.dakka.com.cn`，遇超时/429/5xx 自动切换全球节点 `grsaiapi.com`。
- **免费验 Key 与查额度**：`grsai.py check` / `credits` 调用 `/client/openapi/getAPIKeyCredits` 零费用验证有效性、过期时间与限额积分。
- **实时模型状态预检**：`grsai.py status` 实时查模型是否在维护；生图/生视频提交前自动预检避免踩坑。
- **一键同步官网新模型**：`grsai.py models --live` 实时查看官网全部模型与参考价，`grsai.py models --sync` 自动更新本地 `data/models.json`。
- **智能扩展名校正**：根据下载文件 magic bytes 自动修正 `.png`/`.jpg`/`.webp`/`.gif`/`.svg`/`.mp4`。

## 配置 API Key

在 [Grsai 控制台](https://grsai.ai/zh/dashboard/api-keys) 获取 `sk-...` 后二选一：

```powershell
# 方式 1：环境变量
$env:GRSAI_API_KEY = "sk-..."

# 方式 2：永久配置文件 ~/.grsai/config.json
# {"apiKey": "sk-..."}
```

## CLI 常用命令

```powershell
# 1. 免费校验 Key 有效性及额度类型
python skills/grsai/scripts/grsai.py check

# 2. 实时查官网全部模型、维护状态与参考价 / 同步回本地目录
python skills/grsai/scripts/grsai.py models --live
python skills/grsai/scripts/grsai.py models --sync

# 3. 实时查指定模型是否处于维护中
python skills/grsai/scripts/grsai.py status -m nano-banana-3 -m happywan -m wan-3.0

# 4. Nano Banana 3 生成原生透明背景图 / 图层拆分
python skills/grsai/scripts/grsai.py image -m nano-banana-3 `
  -p "一只戴耳机的赛博朋克橘猫贴纸，原生透明背景，边缘干净" `
  --aspect-ratio 1:1 --image-size 2K -o grsai-output/cat.png

# 5. GPT Image 2.6 生成矢量 SVG
python skills/grsai/scripts/grsai.py image -m gpt-image-2.6 `
  -p "极简几何风格咖啡杯 Logo，纯透明背景" `
  --background transparent --output-format svg -o grsai-output/logo.svg

# 6. HappyWan 15 秒电影感视频（含参考视频）
python skills/grsai/scripts/grsai.py video -m happywan `
  -p "深夜雨夜科幻街头，电影感低沉中文对白与暴雨音效" `
  -r 1080p -d 15 -a 16:9 --video "https://example.com/motion.mp4" -o grsai-output/rain.mp4

# 7. Wan 3.0 首尾帧过渡
python skills/grsai/scripts/grsai.py video -m wan-3.0 `
  -p "缓慢推进，清晨薄雾散去" `
  --first-frame start.png --last-frame end.png -r 720p -d 6 -a 16:9 -o grsai-output/fade.mp4
```

## 目录结构

```text
grsai-plugin/
├── plugin.json                        # Antigravity 插件清单
├── .claude-plugin/
│   ├── plugin.json                    # Claude Code 插件清单
│   └── marketplace.json               # Claude Code 市场索引
├── gemini-extension.json              # Gemini CLI 扩展清单
├── assets/
│   └── logo.svg
└── skills/
    └── grsai/                         # AgentSkills 标准目录（skills.sh / DSH / Codex / Cursor）
        ├── SKILL.md
        ├── data/models.json
        ├── references/
        │   ├── api-reference.md
        │   ├── image-models.md
        │   └── video-models.md
        └── scripts/grsai.py
```

## License

[MIT](./LICENSE)
