import re

_THINK_RE = re.compile(r"<think>(.*?)</think>", re.DOTALL | re.IGNORECASE)


def split_thinking(raw: str) -> tuple[str | None, str]:
    """Extract <think>...</think> blocks into (reasoning, visible_text)."""
    thoughts = [match.strip() for match in _THINK_RE.findall(raw) if match.strip()]
    visible = _THINK_RE.sub("", raw).strip()
    reasoning = "\n\n".join(thoughts) if thoughts else None
    return reasoning, visible


def extract_json_payload(raw: str) -> str:
    """Strip <think> blocks and markdown code fences to isolate a JSON object."""
    _, text = split_thinking(raw)
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text
