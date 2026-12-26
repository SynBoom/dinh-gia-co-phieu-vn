import json
from dataclasses import asdict
from datetime import date
from functools import lru_cache

from cafef_v3 import IssuerProof
from engines.v3_common import Case, Plan
from engines.v3_registry import evaluate
from v3_data import replay, reports, votes

DAY = date(2026, 12, 26)
END = date(2026, 9, 30)
SAMPLES = "SSI BVH REE GMD FPT CTD".split()
PLAN = Plan(0.12, 0.03, 0.10, 0.05, 0.20, 600e9)
PROOF = IssuerProof("SSI", DAY, 3000500833, "https://www.ssi.com.vn/quan-he-nha-dau-tu")
RAW = lru_cache(maxsize=1)(replay)


def sample(s: str) -> Case:
    raw = RAW()
    return Case(
        reports(raw, s, DAY), END, votes(raw, s, DAY, PROOF if s == "SSI" else None)[0], PLAN
    )


if __name__ == "__main__":
    print(
        json.dumps(
            dict(
                mode="OFFLINE_TEST_ONLY",
                assumptions=asdict(PLAN),
                results=[asdict(evaluate(sample(s))) for s in SAMPLES],
            ),
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
    )
