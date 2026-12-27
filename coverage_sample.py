import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from market_v3 import MarketFeed
from sources import FROZEN, ONLINE, VN
from store import Store

HASHES = {
    "VIC": "3a259a38862502cb71a76440af987aacd22bdf94146f193fe203b6dc40da9521",
    "MSN": "c2ce41fcbafeb257737463584529b6f913ec2148e46baf1cf653131209779b7f",
    "VJC": "287cdfd9e20b535d756a86018b1e62e40ef319f922fde6a2a1a0027f7723d73b",
    "DHG": "fbaf2e6c6ae8a4c95907452dd55abc6167c381c749427808f223ac8811e37e30",
    "VHC": "4955b00f82d2575d5df9a7b38551684e830e05484e5a2c45a1718dc70be51a5c",
    "MBB": "3b6ec702c7e6348f0404770ae227df5dafce877efac1414b389cef7202b720f9",
}


def sample_data(s: str) -> dict[str, Any]:
    data = (
        Path(__file__).with_name("fixtures").joinpath("v3", "coverage_" + s + ".json").read_bytes()
    )
    if hashlib.sha256(data).hexdigest() != HASHES[s]:
        raise ValueError("Fixture checksum")
    return dict(json.loads(data))


def clock() -> datetime:
    return datetime.fromisoformat(sample_data("VIC")["observed"]).replace(hour=17, tzinfo=VN)


class Replay(MarketFeed):
    def __init__(self, store: Store, mode: str, force: bool = False) -> None:
        super().__init__(store, ONLINE, force, self.transport)
        self.limit = clock().date()
        self.payload: dict[str, Any] = {}

    def catalog(self) -> dict[str, Any]:
        return MarketFeed(self.store, FROZEN).catalog()

    def source(self, s: str, k: str) -> Any:
        self.payload = sample_data(s)
        if k not in self.payload:
            raise ValueError("Offline")
        return self.payload[k]

    def transport(self, url: str) -> bytes:
        if "simplize.vn" in url:
            key = "sim"
        elif "vietcap.com.vn" in url:
            key = "vc"
        else:
            key = url.split("/")[-1].split(".")[0]
        if key not in self.payload:
            raise OSError("Offline")
        return json.dumps(self.payload[key]).encode()
