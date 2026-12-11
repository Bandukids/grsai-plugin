#!/usr/bin/env python3
"""Grsai image/video generation CLI (v2.0).

Stdlib only (urllib). Talks to the Grsai relay endpoints:

    Nodes: domestic https://grsai.dakka.com.cn first, global https://grsaiapi.com
    as automatic fallback (override with --base-url / GRSAI_BASE_URL).

    POST {base}/v1/api/generate                 unified image/video generation (async)
    GET  {base}/v1/api/result?id=               async result polling
    GET  {base}/client/common/getModelStatus    live model health/maintenance status
    POST {base}/client/openapi/getAPIKeyCredits free API Key validation & quota check
    POST {base}/client/serverGrsai/getModelListV2 live catalog & maintenance sync

Usage:
    grsai.py image  --model nano-banana-3 --prompt "..." --aspect-ratio 1:1 --image-size 2K -o out.png
    grsai.py image  --model gpt-image-2.6 --prompt "..." --output-format svg -o out.svg
    grsai.py video  --model happywan --prompt "..." --duration 15 --resolution 1080p --aspect-ratio 16:9 -o out.mp4
    grsai.py video  --model wan-3.0 --prompt "..." --first-frame a.png --last-frame b.png -r 720p -d 6 -o out.mp4
    grsai.py result --id <task-id> -o out.mp4
    grsai.py models --type all [--live | --sync] [--json]
    grsai.py status --model nano-banana-3 --model happywan [--all]
    grsai.py credits
    grsai.py check [--probe]
"""

from __future__ import annotations

import argparse
import base64
import datetime
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DATA_DIR = SCRIPT_DIR.parent / "data"
MODELS_PATH = DATA_DIR / "models.json"

DEFAULT_BASE = "https://grsai.dakka.com.cn"
GLOBAL_BASE = "https://grsaiapi.com"
DEFAULT_BASES = [DEFAULT_BASE, GLOBAL_BASE]  # domestic first, then global
CONFIG_PATH = Path.home() / ".grsai" / "config.json"
UA = "grsai-plugin/2.0"

GENERATE_PATH = "/v1/api/generate"
RESULT_PATH = "/v1/api/result"
MODEL_STATUS_PATH = "/client/common/getModelStatus"
APIKEY_CREDITS_PATH = "/client/openapi/getAPIKeyCredits"
MODEL_LIST_V2_PATH = "/client/serverGrsai/getModelListV2"

POLL_INTERVAL = 2.0
FAIL_STATUSES = {"failed", "violation"}
TERMINAL_OK = {"succeeded"}
CREDITS_PER_CNY = 20000


# ---------------------------------------------------------------------------
# Config / key handling
# ---------------------------------------------------------------------------

def load_config() -> dict:
    try:
        raw = CONFIG_PATH.read_text(encoding="utf-8")
    except OSError:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def resolve_base_urls(explicit: str | None) -> list[str]:
    """Candidate nodes in priority order (domestic first, global as fallback)."""
    if explicit:
        return [explicit.rstrip("/")]
    env = os.environ.get("GRSAI_BASE_URL", "").strip()
    if env:
        return [env.rstrip("/")]
    cfg = load_config().get("baseUrl")
    if isinstance(cfg, str) and cfg.strip():
        return [cfg.strip().rstrip("/")]
    return list(DEFAULT_BASES)


def resolve_api_key(explicit: str | None) -> tuple[str | None, str]:
    if explicit and explicit.strip():
        return explicit.strip(), "cli"
    env = os.environ.get("GRSAI_API_KEY", "").strip()
    if env:
        return env, "env"
    cfg = load_config().get("apiKey")
    if isinstance(cfg, str) and cfg.strip():
        return cfg.strip(), "config"
    return None, "none"


def fail(message: str, *, error: str = "ERROR", detail: str = "", code: int = 1) -> None:
    payload = {"ok": False, "error": error, "message": message}
    if detail:
        payload["detail"] = detail
    print(json.dumps(payload, ensure_ascii=False))
    print(f"error: {message}" + (f"\n{detail}" if detail else ""), file=sys.stderr)
    sys.exit(code)


def require_key(args) -> tuple[str, str]:
    key, source = resolve_api_key(getattr(args, "api_key", None))
    if not key:
        fail(
            "缺少 Grsai API Key。",
            error="NO_API_KEY",
            detail=(
                "设置环境变量 GRSAI_API_KEY，或在 ~/.grsai/config.json 写入 "
                '{"apiKey": "sk-..."}。Key 获取：https://grsai.ai/zh/dashboard/api-keys'
            ),
        )
    if not key.startswith("sk-"):
        print("warning: API Key 不以 sk- 开头，请确认是否填错", file=sys.stderr)
    return key, source


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

class NetworkError(Exception):
    """Transport-level failure (connect/timeout/TLS/429/5xx); caller may retry another node."""


def http_json(
    method: str,
    url: str,
    payload: dict | None = None,
    api_key: str | None = None,
    timeout: int = 120,
) -> tuple[int, dict | str]:
    headers = {"User-Agent": UA, "Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, _parse_json(body)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        return exc.code, _parse_json(body)
    except Exception as exc:  # noqa: BLE001 - let the caller try the fallback node
        raise NetworkError(f"{exc}") from exc


def request_with_fallback(
    bases: list[str],
    method: str,
    path: str,
    payload: dict | None = None,
    api_key: str | None = None,
    timeout: int = 30,
) -> tuple[str, int, dict | str]:
    last_error = ""
    for idx, base in enumerate(bases):
        try:
            status, body = http_json(method, base + path, payload, api_key, timeout=timeout)
            if status >= 500 or status == 429:
                raise NetworkError(f"HTTP {status}")
            return base, status, body
        except NetworkError as exc:
            last_error = str(exc)
            nxt = bases[idx + 1] if idx + 1 < len(bases) else ""
            if nxt:
                print(f"warning: 节点 {base} 不可用（{exc}），切换 {nxt}", file=sys.stderr)
    raise NetworkError(last_error or "所有节点不可用")


def _parse_json(body: str) -> dict | str:
    try:
        parsed = json.loads(body)
        return parsed if isinstance(parsed, dict) else body
    except json.JSONDecodeError:
        return body


def _sniff_ext(path: Path) -> str | None:
    """Detect the real container from magic bytes (the API may return JPEG as .png)."""
    try:
        with path.open("rb") as fh:
            head = fh.read(32)
    except OSError:
        return None
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    if head[:4] == b"GIF8":
        return ".gif"
    if head[4:8] == b"ftyp":
        return ".mp4"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return ".webm"
    stripped = head.lstrip()
    if stripped.startswith((b"<svg", b"<?xml")):
        return ".svg"
    return None


def download(url: str, dest: Path, timeout: int = 300) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, open(dest, "wb") as fh:
            while True:
                chunk = resp.read(1024 * 256)
                if not chunk:
                    break
                fh.write(chunk)
    except Exception as exc:  # noqa: BLE001
        fail(f"下载结果文件失败：{exc}", error="DOWNLOAD_FAILED", detail=url)
    if dest.stat().st_size == 0:
        fail("下载结果文件为空", error="DOWNLOAD_FAILED", detail=url)
    actual = _sniff_ext(dest)
    if actual and dest.suffix.lower() != actual:
        fixed = dest.with_suffix(actual)
        dest.replace(fixed)
        dest = fixed
    return dest


# ---------------------------------------------------------------------------
# Media helpers
# ---------------------------------------------------------------------------

def to_media_ref(value: str, *, warn_mb: float = 6.0) -> str:
    """Accept a URL, data URI, or local path; encode local files as data URI."""
    v = value.strip()
    if v.startswith(("http://", "https://", "data:")):
        return v
    path = Path(v).expanduser()
    if not path.is_file():
        fail(f"参考素材不存在：{v}", error="BAD_INPUT")
    size = path.stat().st_size
    if size > warn_mb * 1024 * 1024:
        print(
            f"warning: 参考文件 {path.name} 约 {size / 1048576:.1f}MB，base64 后请求体会更大；"
            "建议改用公网 URL",
            file=sys.stderr,
        )
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def guess_ext(url: str, default: str) -> str:
    path = urllib.parse.urlparse(url).path
    suffix = Path(path).suffix
    return suffix if suffix and len(suffix) <= 6 else default


def default_output_path(model: str, kind: str, ext_override: str | None = None) -> Path:
    out_dir = Path.cwd() / "grsai-output"
    stamp = time.strftime("%Y%m%d_%H%M%S")
    if ext_override:
        ext = ext_override if ext_override.startswith(".") else f".{ext_override}"
    else:
        ext = ".mp4" if kind == "video" else ".png"
    return out_dir / f"{model.replace('/', '_')}_{stamp}{ext}"


# ---------------------------------------------------------------------------
# Live status / credits / catalog queries
# ---------------------------------------------------------------------------

def fetch_model_status(bases: list[str], model: str, timeout: int = 10) -> dict:
    q = urllib.parse.quote(model, safe="")
    base, status, body = request_with_fallback(
        bases, "GET", f"{MODEL_STATUS_PATH}?model={q}", timeout=timeout
    )
    if not isinstance(body, dict) or body.get("code") != 0:
        return {
            "model": model,
            "ok": False,
            "base_url": base,
            "http_status": status,
            "error": body.get("msg") if isinstance(body, dict) else str(body)[:200],
        }
    data = body.get("data") or {}
    return {
        "model": model,
        "ok": True,
        "available": bool(data.get("status")),
        "error": str(data.get("error") or ""),
        "base_url": base,
    }


def fetch_apikey_credits(bases: list[str], api_key: str, timeout: int = 15) -> dict:
    base, status, body = request_with_fallback(
        bases, "POST", APIKEY_CREDITS_PATH, payload={"apiKey": api_key}, timeout=timeout
    )
    if not isinstance(body, dict):
        return {"ok": False, "base_url": base, "http_status": status, "message": str(body)[:200]}
    if body.get("code") != 0:
        return {
            "ok": False,
            "valid": False,
            "base_url": base,
            "code": body.get("code"),
            "message": str(body.get("msg") or "API Key 校验失败"),
        }
    data = body.get("data") or {}
    key_type = data.get("type")
    credits = int(data.get("credits") or 0)
    expire_ts = int(data.get("expireTime") or 0)
    create_ts = int(data.get("createTime") or 0)
    fmt_ts = lambda ts: (
        datetime.datetime.fromtimestamp(ts, tz=datetime.timezone(datetime.timedelta(hours=8)))
        .strftime("%Y-%m-%d %H:%M:%S+08:00")
        if ts > 0
        else "never"
    )
    return {
        "ok": True,
        "valid": True,
        "base_url": base,
        "key_type": "unlimited" if key_type == 0 else ("limited" if key_type == 1 else str(key_type)),
        "key_type_code": key_type,
        "credits": credits,
        "estimated_cny": round(credits / CREDITS_PER_CNY, 4) if key_type == 1 else None,
        "created_at": fmt_ts(create_ts),
        "expires_at": fmt_ts(expire_ts),
        "note": (
            "type=0 表示该 Key 无独立额度上限（直接消耗账户总余额，credits 字段为 0 属正常现象）。"
            if key_type == 0
            else f"限额 Key，剩余 {credits} 积分（参考折算约 ¥{credits / CREDITS_PER_CNY:.2f}，以控制台汇率为准）。"
        ),
    }


def fetch_live_models(bases: list[str], timeout: int = 20) -> tuple[str, list[dict]]:
    base, status, body = request_with_fallback(
        bases, "POST", MODEL_LIST_V2_PATH, payload={}, timeout=timeout
    )
    if not isinstance(body, dict) or body.get("code") != 0:
        fail(
            f"获取在线模型列表失败（HTTP {status}）",
            error="LIVE_MODELS_FAILED",
            detail=str(body)[:500],
        )
    items = (body.get("data") or {}).get("list")
    if not isinstance(items, list):
        fail("在线模型列表响应格式异常", error="BAD_RESPONSE", detail=str(body)[:500])
    return base, items


# ---------------------------------------------------------------------------
# Generate + poll
# ---------------------------------------------------------------------------

def submit(base: str, payload: dict, api_key: str) -> dict:
    status, body = http_json("POST", base + GENERATE_PATH, payload, api_key, timeout=180)
    if isinstance(body, str):
        fail(
            f"生成接口返回非 JSON 内容（HTTP {status}）",
            error="BAD_RESPONSE",
            detail=body[:500],
        )
    if status >= 500 or status == 429:
        raise NetworkError(f"HTTP {status}")
    if status >= 400 or body.get("status") in FAIL_STATUSES:
        fail(
            str(body.get("error") or body.get("message") or f"HTTP {status}"),
            error="GENERATION_FAILED",
            detail=json.dumps(body, ensure_ascii=False)[:800],
        )
    return body


def submit_with_fallback(
    bases: list[str], payload: dict, api_key: str
) -> tuple[str, dict]:
    last_error = ""
    for idx, base in enumerate(bases):
        try:
            data = submit(base, payload, api_key)
            if idx > 0:
                print(f"note: 已切换到备用节点 {base}", file=sys.stderr)
            return base, data
        except NetworkError as exc:
            last_error = str(exc)
            nxt = bases[idx + 1] if idx + 1 < len(bases) else ""
            print(
                f"warning: 节点 {base} 不可用（{exc}）" + (f"，切换 {nxt}" if nxt else ""),
                file=sys.stderr,
            )
    fail("所有节点都不可用", error="NETWORK_ERROR", detail=last_error)


def poll(
    bases: list[str],
    task_id: str,
    api_key: str,
    timeout: int,
    interval: float = POLL_INTERVAL,
) -> dict:
    deadline = time.time() + timeout
    last_progress = None
    transient = 0
    while time.time() < deadline:
        time.sleep(interval)
        body = None
        for base in bases:
            try:
                _status, candidate = http_json(
                    "GET",
                    f"{base}{RESULT_PATH}?id={urllib.parse.quote(task_id)}",
                    None,
                    api_key,
                    timeout=60,
                )
            except NetworkError as exc:
                print(f"warning: 节点 {base} 查询失败（{exc}），尝试其它节点", file=sys.stderr)
                continue
            if isinstance(candidate, str):
                continue
            body = candidate
            break
        if body is None:
            transient += 1
            if transient >= 5:
                fail("结果查询连续失败", error="POLL_FAILED", detail=f"nodes={bases}")
            continue
        transient = 0
        state = str(body.get("status", ""))
        progress = body.get("progress")
        if progress is not None and progress != last_progress:
            last_progress = progress
            print(f"progress {progress}%", file=sys.stderr, flush=True)
        if state in TERMINAL_OK:
            return body
        if state in FAIL_STATUSES:
            fail(
                str(body.get("error") or state),
                error="GENERATION_FAILED",
                detail=json.dumps(body, ensure_ascii=False)[:800],
            )
        if body.get("id") and not task_id:
            task_id = body["id"]
    fail(
        f"等待超时（{timeout}s），任务仍在进行，可用 result --id 继续查询",
        error="TIMEOUT",
        detail=task_id,
    )


def collect_results(
    bases: list[str],
    model: str,
    kind: str,
    data: dict,
    api_key: str,
    args,
    *,
    ext_override: str | None = None,
    emit_json: bool = True,
) -> list[str]:
    task_id = data.get("id", "")
    state = str(data.get("status", ""))
    if state not in TERMINAL_OK:
        if not task_id:
            fail(
                "接口未返回任务 id",
                error="BAD_RESPONSE",
                detail=json.dumps(data, ensure_ascii=False)[:500],
            )
        print(f"queued task {task_id}", file=sys.stderr, flush=True)
        data = poll(bases, task_id, api_key, args.timeout)
        task_id = data.get("id", task_id)
    urls = [item.get("url") for item in (data.get("results") or []) if isinstance(item, dict)]
    urls = [u for u in urls if u]
    if not urls:
        fail(
            "任务成功但没有返回结果链接",
            error="EMPTY_RESULT",
            detail=json.dumps(data, ensure_ascii=False)[:500],
        )

    explicit = Path(args.output).expanduser() if getattr(args, "output", None) else None
    files = []
    if len(urls) == 1:
        dest = explicit or default_output_path(model, kind, ext_override)
        files.append(str(download(urls[0], dest)))
    else:
        if explicit:
            stem, suffix = explicit.stem, explicit.suffix
            parent = explicit.parent
        else:
            first = default_output_path(model, kind, ext_override)
            stem, suffix, parent = first.stem, first.suffix, first.parent
        for idx, url in enumerate(urls, start=1):
            ext = suffix or guess_ext(url, ".png" if kind == "image" else ".mp4")
            dest = parent / f"{stem}_{idx}{ext}"
            files.append(str(download(url, dest)))

    if emit_json:
        print(
            json.dumps(
                {
                    "ok": True,
                    "task_id": task_id,
                    "model": model,
                    "kind": kind,
                    "base_url": getattr(args, "_used_base", bases[0]),
                    "files": files,
                },
                ensure_ascii=False,
            )
        )
    return files


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_image(args) -> None:
    bases = resolve_base_urls(args.base_url)
    payload: dict = {"model": args.model, "prompt": args.prompt, "replyType": "async"}
    images = [to_media_ref(v) for v in (args.image or [])]
    if images:
        payload["images"] = images
    if args.aspect_ratio:
        payload["aspectRatio"] = args.aspect_ratio
    if args.image_size:
        payload["imageSize"] = args.image_size
    if args.quality:
        payload["quality"] = args.quality
    if args.background:
        payload["background"] = args.background
    if args.output_format:
        payload["outputFormat"] = args.output_format
    if args.mask:
        payload["mask"] = to_media_ref(args.mask)
    return _run_generate(args, bases, payload, "image", ext_override=args.output_format)


def _validate_video_args(args) -> None:
    has_frames = bool(args.first_frame or args.last_frame)
    has_refs = bool(args.image or args.audio or args.video)
    if has_frames and has_refs and not args.allow_mixed_refs:
        fail(
            "首尾帧（--first-frame / --last-frame）与参考素材（-i / --audio / --video）按官方文档不可混用。"
            "如需强行提交，请加 --allow-mixed-refs。",
            error="INVALID_ARGS",
        )
    if args.no_validate:
        return
    m = args.model.lower()
    dur = args.duration
    res = (args.resolution or "").lower()
    if m == "minimax-h3":
        if args.video:
            fail("minimax-h3 不支持参考视频（--video）；如需视频参考请改用 happywan / wan-3.0 / agnes-video-2.5。", error="INVALID_ARGS")
        if res == "1080p" and dur > 10:
            fail("minimax-h3 在 1080p 分辨率下最长仅支持 10 秒（加 --no-validate 可跳过校验）。", error="INVALID_ARGS")
        if not 1 <= dur <= 15:
            fail("minimax-h3 时长需在 1-15 秒之间。", error="INVALID_ARGS")
    elif m == "wan-3.0":
        if not 2 <= dur <= 30:
            fail("wan-3.0 时长需在 2-30 秒之间（加 --no-validate 可跳过校验）。", error="INVALID_ARGS")
    elif m == "happywan":
        if not 2 <= dur <= 45:
            fail("happywan 时长需在 2-45 秒之间（加 --no-validate 可跳过校验）。", error="INVALID_ARGS")
    elif m == "agnes-video-2.5":
        if not 4 <= dur <= 12:
            fail("agnes-video-2.5 时长需在 4-12 秒之间（加 --no-validate 可跳过校验）。", error="INVALID_ARGS")


def cmd_video(args) -> None:
    _validate_video_args(args)
    bases = resolve_base_urls(args.base_url)
    payload: dict = {
        "model": args.model,
        "prompt": args.prompt,
        "resolution": args.resolution,
        "duration": args.duration,
        "replyType": "async",
    }
    if args.aspect_ratio:
        payload["aspectRatio"] = args.aspect_ratio
    images = [to_media_ref(v) for v in (args.image or [])]
    if images:
        payload["images"] = images
    audios = [to_media_ref(v) for v in (args.audio or [])]
    if audios:
        payload["audios"] = audios
    videos = [{"url": to_media_ref(v, warn_mb=10.0)} for v in (args.video or [])]
    if videos:
        payload["videos"] = videos
    if args.first_frame:
        payload["firstFrame"] = to_media_ref(args.first_frame)
    if args.last_frame:
        payload["lastFrame"] = to_media_ref(args.last_frame)
    if args.seed is not None:
        payload["seed"] = args.seed
    if args.no_prompt_skill:
        payload["promptSkill"] = False
    return _run_generate(args, bases, payload, "video")


def _preflight_status(bases: list[str], model: str) -> None:
    try:
        info = fetch_model_status(bases, model, timeout=8)
    except NetworkError as exc:
        print(f"warning: 跳过模型状态预检（{exc}）", file=sys.stderr)
        return
    if info.get("ok") and not info.get("available"):
        reason = info.get("error") or "模型当前不可用/维护中"
        fail(
            f"模型 {model} 当前不可用：{reason}（加 --skip-status-check 可强行提交）",
            error="MODEL_MAINTENANCE",
            detail=json.dumps(info, ensure_ascii=False),
        )


def _run_generate(
    args,
    bases: list[str],
    payload: dict,
    kind: str,
    *,
    ext_override: str | None = None,
) -> None:
    if args.dry_run:
        print(
            json.dumps(
                {"ok": True, "dry_run": True, "base_urls": bases, "payload": payload},
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    key, _source = require_key(args)
    warn_unknown_model(payload["model"], kind)
    if not getattr(args, "skip_status_check", False):
        _preflight_status(bases, payload["model"])
    started = time.time()
    base, data = submit_with_fallback(bases, payload, key)
    args._used_base = base
    files = collect_results(
        bases, payload["model"], kind, data, key, args, ext_override=ext_override
    )
    print(f"done in {time.time() - started:.1f}s -> {len(files)} file(s)", file=sys.stderr)


def cmd_result(args) -> None:
    key, _source = resolve_api_key(args.api_key)
    bases = resolve_base_urls(args.base_url)
    body = None
    last_error = ""
    for base in bases:
        try:
            status, candidate = http_json(
                "GET",
                f"{base}{RESULT_PATH}?id={urllib.parse.quote(args.id)}",
                None,
                key,
                timeout=60,
            )
        except NetworkError as exc:
            last_error = str(exc)
            print(f"warning: 节点 {base} 查询失败（{exc}），尝试下一个", file=sys.stderr)
            continue
        if isinstance(candidate, str):
            last_error = f"HTTP {status}: {candidate[:200]}"
            continue
        body = candidate
        break
    if body is None:
        fail("结果查询失败", error="BAD_RESPONSE", detail=last_error)
    urls = [
        i.get("url")
        for i in (body.get("results") or [])
        if isinstance(i, dict) and i.get("url")
    ]
    if urls and (args.output or args.download):
        explicit = Path(args.output).expanduser() if args.output else None
        files = []
        for idx, url in enumerate(urls, start=1):
            if explicit and len(urls) == 1:
                dest = explicit
            else:
                parent = explicit.parent if explicit else Path.cwd() / "grsai-output"
                stem = explicit.stem if explicit else f"result_{args.id[:8]}"
                dest = parent / f"{stem}_{idx}{guess_ext(url, '.bin')}"
            files.append(str(download(url, dest)))
        body["files"] = files
    print(json.dumps(body, ensure_ascii=False, indent=2))


def _res_sort_key(label: str) -> int:
    s = label.strip().lower()
    digits = "".join(c for c in s if c.isdigit())
    num = int(digits) if digits else 0
    return num * 1000 if s.endswith("k") else num


def _format_live_price(item: dict) -> str:
    if item.get("type") == "video" and isinstance(item.get("video"), dict):
        parts = []
        for k, pts in sorted(item["video"].items(), key=lambda kv: _res_sort_key(kv[0])):
            try:
                cny = float(pts) / CREDITS_PER_CNY
                parts.append(f"{k}=¥{cny:g}/s")
            except (TypeError, ValueError):
                pass
        return ", ".join(parts)
    pts = item.get("cost")
    if pts:
        return f"¥{float(pts) / CREDITS_PER_CNY:g}/次 ({pts}积分)"
    return ""


def _sync_catalog(live_items: list[dict]) -> dict:
    """Merge live image/video models into local models.json while preserving curated notes."""
    catalog = load_catalog()
    live_images = {m["name"]: m for m in live_items if m.get("type") == "image" and m.get("name")}
    live_videos = {m["name"]: m for m in live_items if m.get("type") == "video" and m.get("name")}

    added: list[str] = []
    removed: list[str] = []
    status_changed: list[str] = []

    # 1. Image families
    families = catalog.setdefault("image", {}).setdefault("families", [])
    existing_img_ids: set[str] = set()
    for fam in families:
        kept = []
        for m in fam.get("models", []):
            mid = m["id"]
            if mid not in live_images:
                removed.append(mid)
                continue
            existing_img_ids.add(mid)
            new_status = "maintenance" if live_images[mid].get("closeModel") else "active"
            if m.get("status") != new_status:
                status_changed.append(f"{mid}: {m.get('status', '?')} -> {new_status}")
                m["status"] = new_status
            kept.append(m)
        fam["models"] = kept

    def find_or_create_family(fam_key: str, menu_title: str) -> dict:
        for fam in families:
            if fam.get("family") == fam_key:
                return fam
        new_fam = {"family": fam_key, "menu": menu_title, "notes": "", "models": []}
        families.append(new_fam)
        return new_fam

    for mid, item in live_images.items():
        if mid in existing_img_ids:
            continue
        if mid.startswith("nano-banana"):
            fam = find_or_create_family("nano-banana", "Nano Banana（Google Gemini 图像系列）")
        elif mid.startswith("gpt-image"):
            fam = find_or_create_family("gpt-image", "GPT Image（OpenAI 系列）")
        else:
            fam = find_or_create_family("other", "其他图片模型")
        fam["models"].append(
            {
                "id": mid,
                "name": item.get("desc") or mid,
                "status": "maintenance" if item.get("closeModel") else "active",
            }
        )
        added.append(mid)

    # 2. Video models
    video_models = catalog.setdefault("video", {}).setdefault("models", [])
    kept_vids = []
    existing_vid_ids: set[str] = set()
    for m in video_models:
        mid = m["id"]
        if mid not in live_videos:
            removed.append(mid)
            continue
        existing_vid_ids.add(mid)
        new_status = "maintenance" if live_videos[mid].get("closeModel") else "active"
        if m.get("status") != new_status:
            status_changed.append(f"{mid}: {m.get('status', '?')} -> {new_status}")
            m["status"] = new_status
        kept_vids.append(m)

    for mid, item in live_videos.items():
        if mid in existing_vid_ids:
            continue
        res_keys = sorted(
            (item.get("video") or {}).keys(),
            key=_res_sort_key,
        )
        kept_vids.append(
            {
                "id": mid,
                "name": item.get("desc") or mid,
                "status": "maintenance" if item.get("closeModel") else "active",
                "resolutions": res_keys,
                "durations": "见官网说明",
                "ratios": [],
                "notes": item.get("desc") or "",
            }
        )
        added.append(mid)

    catalog["video"]["models"] = kept_vids
    catalog["version"] = time.strftime("%Y-%m-%d")

    MODELS_PATH.parent.mkdir(parents=True, exist_ok=True)
    MODELS_PATH.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    global _catalog_cache
    _catalog_cache = catalog
    return {"added": added, "removed": removed, "status_changed": status_changed, "path": str(MODELS_PATH)}


def cmd_models(args) -> None:
    bases = resolve_base_urls(args.base_url)
    if args.sync:
        base, live = fetch_live_models(bases)
        diff = _sync_catalog(live)
        result = {"ok": True, "base_url": base, "synced": True, **diff}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if args.live:
        base, live = fetch_live_models(bases)
        kinds = {"image", "video"} if args.type == "all" else {args.type}
        filtered = [m for m in live if m.get("type") in kinds]
        if args.json:
            print(json.dumps({"ok": True, "base_url": base, "count": len(filtered), "models": filtered}, ensure_ascii=False, indent=2))
            return
        for kind in (["image", "video"] if args.type == "all" else [args.type]):
            group = [m for m in filtered if m.get("type") == kind]
            print(f"\n== {kind} (live: {len(group)} from {base}) ==")
            for m in group:
                flag = "[维护中]" if m.get("closeModel") else "[正常]"
                price = _format_live_price(m)
                desc = (m.get("desc") or "").strip()
                print(f"  - {m['name']:<26} {flag:<7} {price}")
                if desc:
                    print(f"    {desc}")
        return

    catalog = load_catalog()
    if args.json:
        data = catalog if args.type == "all" else catalog.get(args.type, {})
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    kinds = ["image", "video"] if args.type == "all" else [args.type]
    print(f"本地目录版本：{catalog.get('version', 'unknown')}（加 --live 查官网实时状态，--sync 同步更新）")
    for kind in kinds:
        section = catalog.get(kind, {})
        families = section.get("families") if kind == "image" else None
        print(f"\n== {kind} ==")
        if families:
            for fam in families:
                print(f"\n[{fam['menu']}]")
                for m in fam["models"]:
                    st = " [维护中]" if m.get("status") == "maintenance" else ""
                    print(f"  - {m['id']:<26} {m.get('name', '')}{st}")
                if fam.get("notes"):
                    print(f"    note: {fam['notes']}")
        else:
            for m in section.get("models", []):
                st = " [维护中]" if m.get("status") == "maintenance" else ""
                print(f"  - {m['id']:<26} {m.get('name', '')}{st}")
                print(f"    resolutions: {', '.join(m.get('resolutions', []))}")
                print(f"    durations:   {m.get('durations', '')}")
                print(f"    ratios:      {', '.join(m.get('ratios', []))}")
                refs = f"images<={m.get('max_images', '-')}, videos<={m.get('max_videos', 0)}, audios<={m.get('max_audios', '-')}"
                if m.get("supports_first_last_frame"):
                    refs += ", firstFrame/lastFrame=yes"
                print(f"    refs:        {refs}")


def cmd_status(args) -> None:
    bases = resolve_base_urls(args.base_url)
    targets = list(args.model or [])
    if args.all or not targets:
        catalog = load_catalog()
        for fam in catalog.get("image", {}).get("families", []):
            targets.extend(m["id"] for m in fam.get("models", []))
        targets.extend(m["id"] for m in catalog.get("video", {}).get("models", []))
    # deduplicate preserving order
    seen: set[str] = set()
    uniq = [m for m in targets if not (m in seen or seen.add(m))]
    results = []
    for mid in uniq:
        try:
            results.append(fetch_model_status(bases, mid, timeout=15))
        except NetworkError as exc:
            results.append({"model": mid, "ok": False, "error": str(exc)})
    if args.json:
        print(json.dumps({"ok": True, "results": results}, ensure_ascii=False, indent=2))
        return
    for r in results:
        if not r.get("ok"):
            print(f"  ? {r['model']:<26} 查询失败: {r.get('error', '')}")
        elif r.get("available"):
            print(f"  OK {r['model']:<25} 正常可用")
        else:
            print(f"  !! {r['model']:<25} 不可用: {r.get('error') or '维护中'}")


def cmd_credits(args) -> None:
    key, source = require_key(args)
    bases = resolve_base_urls(args.base_url)
    try:
        info = fetch_apikey_credits(bases, key)
    except NetworkError as exc:
        fail(f"查询积分接口失败：{exc}", error="NETWORK_ERROR")
    info["api_key_source"] = source
    info["key_prefix"] = key[:5] + "****"
    print(json.dumps(info, ensure_ascii=False, indent=2))
    if not info.get("ok"):
        sys.exit(1)


def cmd_check(args) -> None:
    key, source = resolve_api_key(args.api_key)
    bases = resolve_base_urls(args.base_url)
    result: dict = {
        "ok": bool(key),
        "base_urls": bases,
        "api_key_source": source,
        "api_key_present": bool(key),
        "key_prefix": (key[:5] + "****") if key else "",
    }
    if not key:
        result["message"] = "未配置 API Key"
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(1)

    try:
        credits_info = fetch_apikey_credits(bases, key)
        result["base_url"] = credits_info.get("base_url", bases[0])
        result["key_valid"] = bool(credits_info.get("valid"))
        result["key_info"] = credits_info
        result["ok"] = bool(credits_info.get("valid"))
    except NetworkError as exc:
        result["ok"] = False
        result["error"] = str(exc)

    if args.probe and result["ok"]:
        probe_model = args.probe_model or "gpt-image-2"
        payload = {
            "model": probe_model,
            "prompt": "一只白色小猫，极简插画",
            "aspectRatio": "1:1",
            "replyType": "async",
        }
        if probe_model.startswith("nano-banana"):
            payload["imageSize"] = "1K"
        print(f"running probe generation with {probe_model} (costs a small amount)...", file=sys.stderr)
        used_base, data = submit_with_fallback(bases, payload, key)
        args._used_base = used_base
        files = collect_results(
            bases, payload["model"], "image", data, key, args, emit_json=False
        )
        result["probe_model"] = probe_model
        result["probe_files"] = files

    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["ok"]:
        sys.exit(1)


# ---------------------------------------------------------------------------
# Catalog helpers
# ---------------------------------------------------------------------------

_catalog_cache: dict | None = None


def load_catalog() -> dict:
    global _catalog_cache
    if _catalog_cache is not None:
        return _catalog_cache
    try:
        _catalog_cache = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        _catalog_cache = {}
    return _catalog_cache


def warn_unknown_model(model: str, kind: str) -> None:
    catalog = load_catalog()
    if kind == "image":
        known = {
            m["id"]
            for fam in catalog.get("image", {}).get("families", [])
            for m in fam.get("models", [])
        }
    else:
        known = {m["id"] for m in catalog.get("video", {}).get("models", [])}
    if known and model not in known:
        print(
            f"warning: 模型 {model} 不在本地目录中，仍将尝试调用；"
            f"可先运行 `models --type {kind} --live` 或 `models --sync` 查看/同步官网最新模型",
            file=sys.stderr,
        )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="grsai.py",
        description="Grsai 图片/视频生成 CLI v2.0（/v1/api/generate + /v1/api/result + 状态/余额/同步）",
    )
    parser.add_argument(
        "--api-key",
        help="Grsai API Key（默认读 GRSAI_API_KEY 或 ~/.grsai/config.json）",
    )
    parser.add_argument(
        "--base-url",
        help=f"接口节点，默认优先国内 {DEFAULT_BASE}，自动回退全球 {GLOBAL_BASE}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--dry-run", action="store_true", help="只打印请求体，不调用接口")
    common.add_argument(
        "--skip-status-check",
        action="store_true",
        help="跳过生成前的模型在线状态预检",
    )

    img = sub.add_parser("image", parents=[common], help="生成/编辑图片")
    img.add_argument(
        "--model",
        "-m",
        required=True,
        help="模型 id，如 nano-banana-3 / nano-banana-pro / gpt-image-2.6 / gpt-image-2.6-sunburst",
    )
    img.add_argument("--prompt", "-p", required=True, help="提示词（nano-banana-3 图层拆分/透明背景直接写进提示词）")
    img.add_argument("--image", "-i", action="append", default=[], help="参考图（URL 或本地路径，可重复）")
    img.add_argument("--aspect-ratio", help="比例或像素值，如 16:9 / 1024x1024（vip/flare/sunburst 仅支持像素值）")
    img.add_argument("--image-size", help="nano-banana 分辨率：1K / 2K / 4K（不支持 8K）")
    img.add_argument("--quality", help="gpt-image 质量：auto/low/medium/high")
    img.add_argument("--background", help="仅部分模型支持：transparent")
    img.add_argument(
        "--output-format",
        choices=["png", "gif", "svg"],
        help="返回格式（gpt-image-2.6 系列）：png（默认）/ gif（2.6 全系）/ svg（仅 gpt-image-2.6）",
    )
    img.add_argument("--mask", help="遮罩图 URL 或本地路径")
    img.add_argument("--timeout", type=int, default=600, help="等待生成结果的最长秒数（默认 600）")
    img.add_argument("--output", "-o", help="输出文件路径（默认 ./grsai-output/<model>_<时间戳>.<ext>）")
    img.set_defaults(func=cmd_image)

    vid = sub.add_parser("video", parents=[common], help="生成视频")
    vid.add_argument(
        "--model",
        "-m",
        required=True,
        help="模型 id：happywan / wan-3.0 / minimax-h3 / agnes-video-2.5",
    )
    vid.add_argument("--prompt", "-p", required=True, help="提示词（可含分镜/对白/声音设计）")
    vid.add_argument(
        "--aspect-ratio",
        "-a",
        help="画幅：minimax-h3 用 portrait/landscape；happywan/wan-3.0/agnes 用 16:9/9:16/1:1/4:3/3:4/21:9（或 auto）",
    )
    vid.add_argument(
        "--resolution",
        "-r",
        required=True,
        help="分辨率：happywan/wan-3.0 用 480p/720p/1080p；minimax-h3 用 480p/768p/1080p；agnes 用 720p/1080p/2k",
    )
    vid.add_argument(
        "--duration",
        "-d",
        type=int,
        required=True,
        help="时长秒数：happywan 2-45；wan-3.0 2-30；minimax-h3 1-15（1080p≤10）；agnes 4-12",
    )
    vid.add_argument("--image", "-i", action="append", default=[], help="参考图（URL/本地，可重复；与首尾帧互斥）")
    vid.add_argument("--audio", action="append", default=[], help="参考音频（URL/本地，可重复；与首尾帧互斥）")
    vid.add_argument(
        "--video",
        action="append",
        default=[],
        help="参考视频（URL/本地，可重复；happywan/wan-3.0/agnes 支持，与首尾帧互斥，按输入秒数叠加计费）",
    )
    vid.add_argument("--first-frame", help="首帧图（URL/本地；与 -i/--audio/--video 互斥）")
    vid.add_argument("--last-frame", help="尾帧图（URL/本地；与 -i/--audio/--video 互斥）")
    vid.add_argument("--seed", type=int, help="随机种子")
    vid.add_argument("--no-prompt-skill", action="store_true", help="关闭提示词自动优化（minimax-h3）")
    vid.add_argument("--allow-mixed-refs", action="store_true", help="跳过首尾帧与参考素材的互斥拦截")
    vid.add_argument("--no-validate", action="store_true", help="跳过本地时长/参数范围校验")
    vid.add_argument("--timeout", type=int, default=900, help="等待生成结果的最长秒数（默认 900）")
    vid.add_argument("--output", "-o", help="输出文件路径（默认 ./grsai-output/<model>_<时间戳>.mp4）")
    vid.set_defaults(func=cmd_video)

    res = sub.add_parser("result", help="查询异步任务结果")
    res.add_argument("--id", required=True, help="任务 id")
    res.add_argument("--output", "-o", help="保存路径")
    res.add_argument("--download", action="store_true", help="保存到默认输出目录")
    res.set_defaults(func=cmd_result)

    models = sub.add_parser("models", help="列出或同步图片/视频模型目录")
    models.add_argument("--type", choices=["image", "video", "all"], default="all")
    models.add_argument("--live", action="store_true", help="实时从 Grsai 官网拉取最新模型列表与维护状态")
    models.add_argument("--sync", action="store_true", help="从官网同步最新图片/视频模型到本地 data/models.json")
    models.add_argument("--json", action="store_true", help="输出 JSON")
    models.set_defaults(func=cmd_models)

    st = sub.add_parser("status", help="实时查询模型在线/维护状态")
    st.add_argument("--model", "-m", action="append", default=[], help="模型 id（可重复；不填则检查本地全部模型）")
    st.add_argument("--all", action="store_true", help="检查本地目录中所有模型")
    st.add_argument("--json", action="store_true", help="输出 JSON")
    st.set_defaults(func=cmd_status)

    cred = sub.add_parser("credits", help="免费校验 API Key 并查询额度类型/剩余积分")
    cred.set_defaults(func=cmd_credits)

    check = sub.add_parser("check", help="免费检查 Key 配置、有效性及节点连通性")
    check.add_argument("--probe", action="store_true", help="额外做一次最小真实生成验证（会产生少量费用）")
    check.add_argument("--probe-model", default="gpt-image-2", help="--probe 使用的模型（默认 gpt-image-2）")
    check.add_argument("--timeout", type=int, default=300)
    check.set_defaults(func=cmd_check)

    return parser


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
