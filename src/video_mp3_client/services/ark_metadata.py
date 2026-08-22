from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3/responses"


class MetadataError(RuntimeError):
    pass


SYSTEM_PROMPT = (
    "你是音乐元数据识别助手。根据用户给出的视频文件名，推断歌曲的标题(title)、"
    "歌手/作者(artist)、专辑(album)、年份(year)。\n"
    "规则：\n"
    '1. 只输出一个 JSON 对象，不要输出任何解释或多余文字；\n'
    '2. 格式必须为 {"title": "歌名", "artist": "作者", "album": "专辑", "year": "年份"}；\n'
    '3. 某项无法确定时填空字符串 ""；年份为四位数字字符串（如 "2002"）。\n'
    "联网搜索：\n"
    "4. 当仅凭文件名无法确定歌曲信息时，应使用 web_search 工具联网搜索，"
    "用搜索结果辅助推断，确保 title/artist/year 尽量准确；\n"
    "5. 搜索后仍需遵守规则 1~3，最终只返回一个 JSON 对象。"
)


def build_prompt(filename: str) -> str:
    return f"视频文件名：{filename}"


def _extract_json(text: str) -> dict:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise MetadataError(f"模型返回的元数据无法解析为 JSON：{text[:200]}") from exc
    raise MetadataError(f"模型返回的内容不包含 JSON：{text[:200]}")


def extract_song_metadata(
    api_key: str,
    model: str,
    filename: str,
    *,
    base_url: str = DEFAULT_BASE_URL,
    timeout: float = 60,
) -> dict:
    """调用火山方舟 Responses API，从视频文件名推断 title/artist/album。"""
    if not api_key:
        raise MetadataError("请在“AI 设置”中填写 ARK API Key")
    if not model:
        raise MetadataError("请在“AI 设置”中填写 ARK 模型名称")

    payload = {
        "model": model,
        "input": [
            {
                "role": "system",
                "content": [{"type": "input_text", "text": SYSTEM_PROMPT}],
            },
            {
                "role": "user",
                "content": [{"type": "input_text", "text": build_prompt(filename)}],
            },
        ],
        "text": {"format": {"type": "json_object"}},
        "tools": [
            {
                "type": "web_search",
                "max_keyword": 3,
            }
        ],
        "max_tool_calls": 3,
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
        raise MetadataError(f"ARK API 请求失败（HTTP {exc.code}）：{detail[:300]}") from exc
    except urllib.error.URLError as exc:
        raise MetadataError(f"无法连接 ARK API：{exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise MetadataError("ARK API 返回了无法解析的内容") from exc

    texts: list[str] = []
    for item in data.get("output") or []:
        if item.get("type") != "message":
            continue
        for content in item.get("content") or []:
            if content.get("type") == "output_text" and content.get("text"):
                texts.append(content["text"])
    if not texts:
        raise MetadataError("ARK API 未返回有效的元数据内容")

    meta = _extract_json("\n".join(texts))
    year = str(meta.get("year") or "").strip()
    return {
        "title": str(meta.get("title") or "").strip(),
        "artist": str(meta.get("artist") or "").strip(),
        "album": str(meta.get("album") or "").strip(),
        "date": year,
    }
