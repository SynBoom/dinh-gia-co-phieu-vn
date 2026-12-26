"""Private ephemeral FreeLLMAPI container, anonymous OVH only. No provider API keys."""

import http.client
import json
import os
import secrets
import subprocess
import time
from pathlib import Path
from typing import Any

LOCAL_MODEL = "gemma-4-26b-a4b"
IMAGE = "ghcr.io/tashfeenahmed/freellmapi@sha256:4977657e95c6c11d03e638ab87d6ec160affbd007cefe5ceaf46b33cbc0bb324"


def api(
    path: str,
    body: dict[str, Any] | None = None,
    token: str | None = None,
    method: str | None = None,
) -> Any:
    conn = http.client.HTTPConnection("127.0.0.1", 3001, timeout=60)
    try:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        conn.request(
            method or ("POST" if body else "GET"), path, json.dumps(body) if body else None, headers
        )
        r = conn.getresponse()
        raw = r.read(2000000)
        if r.status not in (200, 201):
            raise RuntimeError(path + " " + str(r.status))
        return json.loads(raw)
    finally:
        conn.close()


def start() -> str:
    admin = dict(email="runner@example.com", password=secrets.token_hex(20) + "!X5")
    env = dict(
        os.environ,
        ENCRYPTION_KEY=secrets.token_hex(32),
        FREEAPI_CONFIG_JSON=json.dumps({"admin": admin}),
    )
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            "hose-free",
            "--security-opt=no-new-privileges",
            "--memory=2g",
            "-p",
            "127.0.0.1:3001:3001",
            "-e",
            "ENCRYPTION_KEY",
            "-e",
            "FREEAPI_CONFIG_JSON",
            IMAGE,
        ],
        env=env,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    for _ in range(60):
        try:
            api("/api/auth/status")
            break
        except OSError:
            time.sleep(1)
    else:
        raise RuntimeError("Gateway unavailable")
    token = api("/api/auth/login", admin)["token"]
    print("local login ok")
    api("/api/keys", {"platform": "ovh", "key": ""}, token)
    print("anonymous OVH enabled")
    api("/api/settings/unify", {"enabled": False}, token, "PUT")
    keys = api("/api/keys", token=token)
    print("public platforms", [(x["platform"], x["enabled"], x.get("keyless")) for x in keys])
    if (
        len(keys) != 1
        or keys[0]["platform"] != "ovh"
        or not keys[0]["keyless"]
        or not keys[0]["enabled"]
    ):
        raise RuntimeError("Only anonymous OVH is allowed")
    m = LOCAL_MODEL
    rows = api("/api/models", token=token)
    print(
        "ovh models",
        [(x.get("modelId"), x.get("enabled")) for x in rows if x.get("platform") == "ovh"][:30],
    )
    if not any(x.get("platform") == "ovh" and x.get("modelId") == m for x in rows):
        api("/api/models", dict(platform="ovh", modelId=m, contextWindow=65536, rpmLimit=2), token)
    api("/api/settings/unify", {"enabled": True}, token, "PUT")
    api("/api/settings/output-limit", {"mode": "off"}, token, "PUT")
    key = api("/api/settings/api-key", token=token)["apiKey"]
    if not any(
        x["platform"] == "ovh" and x["modelId"] == m and x["enabled"]
        for x in api("/api/models", token=token)
    ):
        raise RuntimeError("missing active model")
    if not isinstance(key, str) or not key.strip():
        raise RuntimeError("No local token")
    return key


def main() -> None:
    from dotenv import dotenv_values, set_key

    path = Path(__file__).resolve().with_name(".env")
    if os.getenv("LLMAPI_KEY") or dotenv_values(path, interpolate=False).get("LLMAPI_KEY"):
        raise SystemExit(
            "LLMAPI_KEY exists. Clear only an expired local token before provisioning."
        )
    session = start()
    set_key(str(path), "LLMAPI_KEY", session)
    print("LLMAPI_KEY saved in .env. Stop with docker stop hose-free.")


if __name__ == "__main__":
    main()
