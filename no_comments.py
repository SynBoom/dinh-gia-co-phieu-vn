import io
import tokenize
from pathlib import Path


def violations(source: bytes) -> list[int]:
    return [
        token.start[0]
        for token in tokenize.tokenize(io.BytesIO(source).readline)
        if token.type == tokenize.COMMENT
    ]


if __name__ == "__main__":
    issues = [
        f"{path}:{line}"
        for path in Path(".").rglob("*.py")
        if not any(p.startswith(".") for p in path.parts)
        for line in violations(path.read_bytes())
    ]
    if issues:
        raise SystemExit("\n".join(issues))
    print("No Python comments")
