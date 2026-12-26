import re
from typing import Any


def figures(event: dict[str, Any]) -> dict[str, str]:
    text = event["summary"]
    if not re.search(
        r"doanh thu|lợi nhuận|KQKD|kinh doanh|lãi|sản lượng|kế hoạch|tín dụng|dự phòng|doanh số|bàn giao|LNST|LNTT",
        text,
        re.I,
    ):
        return {}
    hits = re.findall(
        r"(?<![\w.,])[+−-]?\d+(?:[.,]\d+)*\s*(?:%|(?:nghìn\s+)?(?:tỷ|tỉ|triệu)(?:\s+(?:đồng|USD|VND))?\b|tấn\b|căn\b)",
        text,
        re.I,
    )
    return {f"N{i}": x for i, x in enumerate(dict.fromkeys(hits), 1)}


def priority(e: dict[str, Any]) -> tuple[bool, str, str]:
    return bool(figures(e)), e["published"], e["id"]


def selected(answer: dict[str, Any], event: dict[str, Any]) -> dict[str, Any]:
    from normalizer import check

    candidates = figures(event)
    code = answer.get("figure")
    label = answer.get("category")
    check(
        isinstance(code, str)
        and code in candidates
        and label in ("Thực hiện", "Ước tính", "Kế hoạch", "Chưa rõ"),
        "FIGURE_REF",
    )
    return dict(
        value=candidates[str(code)],
        category=label,
        published=event["published"],
        url=event["url"],
        quote=event["summary"],
    )
