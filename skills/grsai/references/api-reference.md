# Grsai API 参考

来源：Grsai 官网 <https://grsai.ai/zh/models>、<https://grsai.ai/zh/announcements>、<https://grsai.ai/zh/documents/other> 及统一接口文档（截至 2026-12-11）。

## 节点

| 节点 | 地址 |
|---|---|
| 国内直连（默认首选） | `https://grsai.dakka.com.cn` |
| 全球（自动回退） | `https://grsaiapi.com` |

鉴权：`Authorization: Bearer sk-...`（仅 `/v1/api/generate` 需要；`/client/openapi/getAPIKeyCredits` 在 JSON Body 中传 `apiKey`）。Key 获取：<https://grsai.ai/zh/dashboard/api-keys>。

节点策略：按 **国内 → 全球** 顺序尝试，连接失败、超时、HTTP 429/5xx 时自动切换下一节点；`--base-url` / `GRSAI_BASE_URL` 显式指定后仅用单节点。

---

## 1. 统一生成接口

`POST {base}/v1/api/generate`，`Content-Type: application/json`

公共字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `model` | string | 模型 id（见 `data/models.json` 或 `models --live`） |
| `prompt` | string | 提示词 |
| `images` | string[] | 参考图，公网 URL 或 base64 data URI |
| `replyType` | string | `json`（同步）/ `stream` / `async`（推荐，脚本默认） |

按模型族追加字段：

- **Nano Banana 系列（含 `nano-banana-3`）**：
  - `aspectRatio`（比例字符串或 `auto`）、`imageSize`（`1K`/`2K`/`4K`，不支持 `8K`）
  - `nano-banana-3` 图层拆分与透明背景通过 `prompt` 描述控制；透明背景仅输出 PNG；拆分多图时 `results` 返回多条 URL 数组（按单次计费）
- **GPT Image 系列（`gpt-image-2` / `2.5` / `2.6` 全系）**：
  - `aspectRatio`（标准版支持比例或 1K 像素；`vip`/`flare`/`sunburst` 仅支持 1–4K 像素如 `2048x1152`）
  - `quality`（标准版 `auto`；`vip`/`flare`/`sunburst` 支持 `auto`/`low`/`medium`/`high`）
  - `background`（`transparent`）
  - `outputFormat`（2.6 系列：`png`/`gif`/`svg`，其中 `svg` 仅 `gpt-image-2.6`，`2.6-flare`/`2.6-sunburst` 支持 `png`/`gif`）
  - `mask`（遮罩图 URL 或 base64）
- **Wan 3.0 / HappyWan（`wan-3.0`、`happywan`）**：
  - `aspectRatio`（`16:9`/`9:16`/`1:1`/`4:3`/`3:4`/`21:9`/`auto`）
  - `resolution`（`480p`/`720p`/`1080p`）、`duration`（`wan-3.0`: 2–30；`happywan`: 2–45）
  - `images`（string[]）、`audios`（string[]）、`videos`（对象数组 `[{"url": "https://..."}]`）
  - `firstFrame`（string）、`lastFrame`（string）— **与 `images`/`audios`/`videos` 互斥**
  - `seed`（int）
- **MiniMax H3（`minimax-h3`）**：
  - `aspectRatio`（`portrait`/`landscape`）、`resolution`（`480p`/`768p`/`1080p`）、`duration`（1–15，1080p ≤10）
  - `images`（≤9）、`audios`（≤3）、`firstFrame`、`lastFrame`、`seed`、`promptSkill`（bool，默认 true）
- **Agnes Video 2.5（`agnes-video-2.5`）**：
  - `aspectRatio`（`16:9`/`9:16`/`21:9`/`4:3`/`1:1`/`3:4`）、`resolution`（`720p`/`1080p`/`2k`）、`duration`（4–12）
  - `images`（≤5）、`audios`（≤3）、`videos`（`[{"url": "..."}]`）、`firstFrame`、`lastFrame`（与参考素材互斥）、`seed`

同步/完成响应（200）：

```json
{
  "id": "14-5f3cf761-a4bb-486a-8016-77f490998f80",
  "status": "succeeded",
  "results": [{ "url": "https://.../xxx.png" }],
  "progress": 100
}
```

异步提交响应：`{"id": "6-...", "status": "running"}`。

---

## 2. 异步结果查询

`GET {base}/v1/api/result?id=<task-id>`

```json
{
  "id": "14-...",
  "status": "succeeded",
  "results": [{ "url": "https://.../xxx.mp4" }],
  "progress": 100,
  "error": ""
}
```

- `status`：`running` / `succeeded` / `failed` / `violation`
- 结果链接有效期约 **2 小时**，下载后本地保存；任务 id 即凭证，不要外泄。

---

## 3. 辅助公开接口（已集成进 `grsai.py`）

### 3.1 模型在线状态检查（`grsai.py status` / 生成前自动预检）

`GET {base}/client/common/getModelStatus?model=<modelName>`

```json
{
  "code": 0,
  "data": { "status": true, "error": "" },
  "msg": "success"
}
```

- `data.status == true` 表示正常可用；`false` 表示异常或维护中，`data.error` 为原因（如 `"模型维护中"`）。

### 3.2 API Key 有效性 & 积分额度查询（`grsai.py credits` / `check`）

`POST {base}/client/openapi/getAPIKeyCredits`

请求：`{"apiKey": "sk-..."}`

成功响应：

```json
{
  "code": 0,
  "data": {
    "createTime": 1792502906,
    "credits": 0,
    "expireTime": 0,
    "type": 0
  },
  "msg": "success"
}
```

- `code == 0` 即表示 Key 合法有效（失败时返回 `code: -1, msg: "apikey不存在"`）。
- `type == 0`：无独立额度上限的 Key（直接走账户余额，此时 `credits` 返回 0 属正常）。
- `type == 1`：限额 Key，`credits` 为剩余积分（控制台参考换算 20,000 积分 ≈ ¥1）。
- 注：查**账户总余额**另需用户控制台 Token 调 `POST /client/openapi/getCredits`（`{"token": "..."}`），未纳入免 Token 脚本流程。

### 3.3 在线模型目录拉取（`grsai.py models --live` / `--sync`）

`POST {base}/client/serverGrsai/getModelListV2`，请求体 `{}`

返回官网当前全部模型（`type`: `image` / `video` / `text`）、`closeModel`（是否维护中）、`cost`/`video` 积分价及中英文描述。本技能仅过滤并同步 `image` 与 `video`。

---

## 4. 未纳入本技能的接口（仅记录）

- **OpenAI 兼容接口**：`/v1/images/generations`、`/v1/images/edits`、`/v1/chat/completions`（`/v1/api/generate` 字段更全、异步更稳）。
- **Gemini 原生对话接口**：`/v1beta/models/{model}:generateContent`（属 LLM 对话）。
- **旧版路径**：`/v1/draw/completions`、`/v1/draw/nano-banana`、`/v1/draw/flux`、`/v1/video/veo`、`/v1/video/sora-video`、`/v1/draw/result`。
