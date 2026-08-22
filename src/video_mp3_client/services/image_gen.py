from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

RESPONSES_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3/responses"
IMAGES_GENERATIONS_URL = "https://ark.cn-beijing.volces.com/api/v3/images/generations"


class ImageGenError(RuntimeError):
    pass


COVER_PROMPT_SYSTEM = (
    "You are an expert album-cover art director and prompt designer.\n"
    "Given a song title, write ONE image-generation prompt for a 1:1 square, 1k album cover.\n"
    "Rules:\n"
    "1. Output ONLY the English prompt text. No explanation, no quotes, no code fences.\n"
    "2. Style reference: a sophisticated, artful and emotional album cover — painterly "
    "watercolor or oil-textured illustration, soft cinematic lighting, gentle atmosphere, "
    "romantic and melancholic mood, refined color palette (e.g. muted mint, cream, coral, "
    "dusty blue), subtle film grain, high artistic quality.\n"
    "3. Weave the song title into the scene naturally and elegantly as refined typography "
    "integrated into the artwork, never as cartoon bubble letters. Make the song-title "
    "typography LARGE and prominent — it should be a strong focal element spanning a "
    "substantial portion of the cover, clearly readable at thumbnail size.\n"
    "4. Strictly avoid: cartoon, chibi, kawaii, flat vector illustration, exaggerated "
    "childlike drawing, bright saturated comic colors.\n"
    "5. End the prompt with: \"1:1 square, high detail, 1k\".\n"
    "6. Keep the whole prompt between 1 and 3 sentences.\n"
)


def build_cover_prompt(title: str) -> str:
    return f'Song title: "{title}". Write the album cover illustration prompt.'


def generate_cover_prompt(
    api_key: str,
    model: str,
    title: str,
    *,
    base_url: str = RESPONSES_BASE_URL,
    timeout: float = 60,
) -> str:
    """用 Responses API（不调用工具）根据歌名生成 1:1 专辑封面生图提示词。"""
    if not api_key:
        raise ImageGenError("请在“AI 设置”中填写 ARK API Key")
    if not model:
        raise ImageGenError("请在“AI 设置”中填写 ARK 模型名称")

    payload = {
        "model": model,
        "input": [
            {
                "role": "system",
                "content": [{"type": "input_text", "text": COVER_PROMPT_SYSTEM}],
            },
            {
                "role": "user",
                "content": [{"type": "input_text", "text": build_cover_prompt(title)}],
            },
        ],
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        base_url,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise ImageGenError(f"生图提示词生成请求失败（HTTP {exc.code}）：{detail[:300]}") from exc
    except urllib.error.URLError as exc:
        raise ImageGenError(f"无法连接 ARK API：{exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise ImageGenError("ARK API 返回了无法解析的内容") from exc

    texts: list[str] = []
    for item in data.get("output") or []:
        if item.get("type") != "message":
            continue
        for content in item.get("content") or []:
            if content.get("type") == "output_text" and content.get("text"):
                texts.append(content["text"])
    if not texts:
        raise ImageGenError("ARK API 未返回有效的提示词内容")

    prompt = "\n".join(texts).strip()
    if not prompt:
        raise ImageGenError("生图提示词为空")
    return prompt


def submit_image_generation(
    api_key: str,
    model: str,
    prompt: str,
    *,
    base_url: str = IMAGES_GENERATIONS_URL,
    timeout: float = 60,
) -> str:
    """调用 Seedream 文生图 API，返回图片下载 URL。"""
    if not api_key:
        raise ImageGenError("请在“AI 设置”中填写 ARK API Key")
    if not model:
        raise ImageGenError("请在“AI 设置”中填写生图模型")
    if not prompt:
        raise ImageGenError("生图提示词为空")

    payload = {
        "model": model,
        "prompt": prompt,
        "size": "1K",
        "output_format": "png",
        "response_format": "url",
        "watermark": False,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        base_url,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise ImageGenError(f"生图请求失败（HTTP {exc.code}）：{detail[:300]}") from exc
    except urllib.error.URLError as exc:
        raise ImageGenError(f"无法连接生图 API：{exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise ImageGenError("生图 API 返回了无法解析的内容") from exc

    items = data.get("data") or []
    url = items[0].get("url") if items else None
    if not url:
        raise ImageGenError("生图 API 未返回图片 URL")
    return str(url)


def download_image_with_retry(
    url: str,
    *,
    timeout_seconds: float = 180,
    request_timeout: float = 30,
) -> bytes:
    """轮询下载图片。图片生成期间 URL 可能暂时不可用，超时默认 3 分钟。"""
    start = time.monotonic()
    last_error = "图片内容为空"
    while time.monotonic() - start < timeout_seconds:
        try:
            with urllib.request.urlopen(url, timeout=request_timeout) as response:
                data = response.read()
                if data:
                    return data
                last_error = "图片内容为空"
        except urllib.error.HTTPError as exc:
            last_error = f"HTTP {exc.code}"
            logger.debug("图片尚未就绪（%s），继续等待", last_error)
        except urllib.error.URLError as exc:
            last_error = str(exc.reason)
            logger.debug("图片尚未就绪（%s），继续等待", last_error)
        time.sleep(5)
    raise ImageGenError(f"等待图片生成超时（{int(timeout_seconds)} 秒），最后状态：{last_error}")
