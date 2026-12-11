# 图片模型菜单与参数

来源：Grsai 官网模型目录 <https://grsai.ai/zh/models>、产品公告 <https://grsai.ai/zh/announcements> 及 `/v1/api/generate` 统一接口规范（截至 2026-12-11）。

> 实时状态可用 `grsai.py models --live --type image` 或 `grsai.py status -m <model>` 查询。

## 菜单（用户未指定模型时这样展示）

### A. Nano Banana 系列（Google Gemini 图像）— 中文理解强、综合主力

| 模型 id | 定位 | 分辨率 | 状态与说明 |
|---|---|---|---|
| `nano-banana-3` | **最新旗舰（推荐）** | `1K`/`2K`/`4K`（不支持 8K） | 正常；支持**图层拆分**与**原生 PNG 透明背景**（提示词控制），拆图层输出多张仍按单次计费 |
| `nano-banana-2.1` | 2.1 均衡版 | `1K`/`2K`/`4K` | 正常；综合稳定性好，全分辨率同价 |
| `nano-banana-2` | 第二代标准 | `1K`/`2K`/`4K` | 正常；`gemini-3.1-flash-image-preview`，支持极端比例 |
| `nano-banana-pro` | Pro 高质 | `1K`/`2K`/`4K` | 正常；`gemini-3-pro-image-preview`，复杂画面/文字细节 |
| `nano-banana-2-cl` / `-2-2k-cl` / `-2-4k-cl` | CL 企业稳定通道 | 分别仅 `1K` / `2K` / `4K` | 正常；高稳定高价，**失败返还但违规不返还** |
| `nano-banana-2-lite` / `nano-banana-fast` | 轻量特价版 | `1K`/`2K`/`4K` | 易受风控影响（2026-12-11 标注维护中，调用前请 `status` 确认） |
| `nano-banana-pro-cl` / `-vip` / `-4k-vip` | Pro 高价通道 | `1K` / `1K-2K` / `4K` | 2026-12-11 标注维护中；违规不返还 |

> 注：旧版 `nano-banana`（香蕉 1，`gemini-2.5-flash-image`）已于 2026-07-01 正式下架；`nano-banana-pro-vt` 已移出当前目录。

参数：
- `aspectRatio`：`auto`、`1:1`、`16:9`、`9:16`、`4:3`、`3:4`、`3:2`、`2:3`、`5:4`、`4:5`、`21:9`；2/3 代额外支持极端比例（`1:4`、`4:1`、`1:8`、`8:1`）
- `imageSize`：`1K`、`2K`、`4K`（**`nano-banana-3` 不支持 `8K`**）
- `images`：参考图数组（URL 或 base64），可做图生图、多图融合、抠图拆分

#### `nano-banana-3` 图层拆分与透明背景要点
- **控制方式**：无需额外字段，直接在 `--prompt` 里描述即可（官方示例：`"帮我把该图片里面的动物单独拆分出来，并且透明背景"`）。
- **透明格式**：仅支持 **PNG**。
- **多图输出**：拆分图层会返回多张图片 URL 数组（2 小时有效），脚本会自动保存为 `*_1.png`、`*_2.png`…；计费按**单次调用**（不按输出张数）。

---

### B. GPT Image 系列（OpenAI）— 文字排版、指令跟随、动图/矢量强

| 模型 id | 定位 | 支持尺寸（`aspectRatio`） | 质量（`quality`）与特性 |
|---|---|---|---|
| `gpt-image-2.6` | **2.6 最新标准** | 比例或 1K 像素值 | `auto`；支持 `background=transparent`，支持 `outputFormat=png/gif/svg` |
| `gpt-image-2.6-flare` | 2.6 进阶高速 | **仅 1–4K 像素值**（不收比例） | `auto`/`low`/`medium`/`high`；支持透明背景与 `png`/`gif`（不支持 `svg`/`xhigh`/`max`） |
| `gpt-image-2.6-sunburst` | **2.6 旗舰高质** | **仅 1–4K 像素值**（不收比例） | `auto`/`low`/`medium`/`high`；支持透明背景与 `png`/`gif`（不支持 `svg`/`xhigh`/`max`） |
| `gpt-image-2.5` | 2.5 标准 | 比例或 1K 像素值 | `auto` |
| `gpt-image-2.5-flare` | 2.5 进阶 | **仅 1–4K 像素值** | `auto`/`low`/`medium`/`high`，支持透明背景 |
| `gpt-image-2.5-sunburst` | 2.5 高质量 | **仅 1–4K 像素值** | `auto`/`low`/`medium`/`high`，支持透明背景 |
| `gpt-image-2` | 2 代标准 | 比例或 1K 像素值 | `auto` |
| `gpt-image-2-vip` | 2 代 VIP | **仅 1–4K 像素值** | `auto`/`low`/`medium`/`high`，支持透明背景 |

像素值约束（`vip`/`flare`/`sunburst` 自定义像素时）：最长边 ≤3840、宽高均为 16 的倍数、长短边比 ≤3:1、总像素 655,360–8,294,400。

常用比例对应像素（1K / 2K / 4K）：

| 比例 | 1K | 2K | 4K |
|---|---|---|---|
| 1:1 | `1024x1024` | `2048x2048` | `2880x2880` |
| 16:9 | `1280x720` | `2048x1152` | `3840x2160` |
| 9:16 | `720x1280` | `1152x2048` | `2160x3840` |
| 4:3 | `1152x864` | `2304x1728` | `3264x2448` |
| 3:4 | `864x1152` | `1728x2304` | `2448x3264` |
| 3:2 | `1536x1024` | `2048x1360` | `3504x2336` |
| 2:3 | `1024x1536` | `1360x2048` | `2336x3504` |
| 21:9 | `1456x624` | `2912x1248` | `3840x1648` |

> `gpt-image-2` / `2.5` / `2.6` 标准版可直接传比例（如 `16:9`）；`vip` / `flare` / `sunburst` 必须传像素值（如 `2048x1152`）。

## 选型建议

- **综合主力 / 摄影写实 / 中文语义 / 抠图拆图层 / 透明贴纸**：优先 `nano-banana-3`。
- **矢量 Logo/图标（SVG）、动图（GIF）**：用 `gpt-image-2.6`（SVG）或 `gpt-image-2.6-sunburst`（高清 GIF）。
- **海报排版 / 精准文字 / 强指令编辑**：优先 `gpt-image-2.6-sunburst` 或 `gpt-image-2.6-flare`。
- **脚本参数**：`--model`、`--prompt`、`--image`、`--aspect-ratio`、`--image-size`、`--quality`、`--background`、`--output-format`、`--mask`、`-o`。
