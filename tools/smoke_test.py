"""Smoke test for a running server, using only the standard library.

    python tools/smoke_test.py http://localhost:8080

It waits for /health, sends one real POST /enhance with a tiny picture made
on the fly, and exits 1 with a reason if the answer is wrong.
"""

from __future__ import annotations

import base64
import json
import struct
import sys
import time
import urllib.error
import urllib.request
import zlib


def make_png(width: int, height: int, pixel) -> bytes:
    """A PNG written by hand: 8-bit RGB, pixel(x, y) -> (r, g, b)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    rows = b"".join(b"\x00" + bytes(c for x in range(width) for c in pixel(x, y)) for y in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def low_contrast_png() -> bytes:
    """A 16 x 16 horizontal ramp that only uses brightness 100 to 150."""
    return make_png(16, 16, lambda x, y: (100 + x * 3,) * 3)


def check(answer: dict) -> list[str]:
    """Return the reasons the answer is wrong. An empty list means it is right."""
    problems = []
    if answer.get("enhancement") != "contrast":
        problems.append(f"enhancement is {answer.get('enhancement')!r}, expected 'contrast'")
    if answer.get("changed") is not True:
        problems.append("a low-contrast picture should have been changed")
    if answer.get("plan", {}).get("unchanged") is not False:
        problems.append("plan.unchanged should be false")
    raw = base64.b64decode(answer.get("image_base64") or "")
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        problems.append("image_base64 is not a PNG")
    if (answer.get("width"), answer.get("height")) != (16, 16):
        problems.append("output size is not 16 x 16")
    return problems


def wait_for_health(base: str, seconds: float = 30) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base + "/health", timeout=2) as r:
                if r.status == 200 and json.load(r).get("status") == "ok":
                    return
        except (urllib.error.URLError, OSError, ValueError):
            pass
        time.sleep(1)
    raise SystemExit(f"smoke test failed: {base}/health did not answer in {seconds:g} seconds")


def main(argv: list[str]) -> int:
    base = (argv[1] if len(argv) > 1 else "http://localhost:8080").rstrip("/")
    wait_for_health(base)
    payload = {"enhancement": "contrast", "image_base64": base64.b64encode(low_contrast_png()).decode()}
    request = urllib.request.Request(
        base + "/enhance", data=json.dumps(payload).encode(), headers={"content-type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            status, answer = r.status, json.load(r)
    except urllib.error.HTTPError as exc:
        print(f"smoke test failed: HTTP {exc.code}: {exc.read().decode()[:300]}")
        return 1
    problems = ([f"HTTP status {status}"] if status != 200 else []) + check(answer)
    if problems:
        print("smoke test failed: " + "; ".join(problems))
        return 1
    print(f"smoke test passed: changed={answer['changed']} plan={answer['plan']['reason']!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
