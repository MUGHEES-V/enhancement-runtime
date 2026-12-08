"""Draw a small test picture, run each enhancement through the runner, and show the result.

    python tools/demo.py                 # writes media/demo.png and prints the plans and timings
    python tools/demo.py --update-readme # also puts the printed text into README.md

The README block is written by this script, not typed. Timings depend on the machine.
"""

from __future__ import annotations

import argparse
import base64
import io
import platform
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from enhancement_runtime import Service, Settings

ROOT = Path(__file__).resolve().parents[1]
W, H = 240, 160
START, END = "<!-- demo-output:start -->", "<!-- demo-output:end -->"


def draw_scene() -> Image.Image:
    """A grey street scene: strong horizontal lines, full brightness range, no colour cast."""
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(70):  # sky, light to mid grey
        v = 215 - y
        d.line([0, y, W, y], fill=(v, v, v))
    d.rectangle([0, 70, W, 118], fill=(95, 95, 95))  # far wall
    for row in range(3):  # a row of windows on each floor
        for col in range(10):
            x, y = 12 + col * 22, 78 + row * 14
            d.rectangle([x, y, x + 12, y + 8], fill=(210, 210, 210))
    d.rectangle([0, 118, W, H], fill=(30, 30, 30))  # road
    d.rectangle([0, 118, W, 121], fill=(150, 150, 150))  # kerb
    for x in range(8, W, 40):  # white road markings
        d.rectangle([x, 138, x + 22, 143], fill=(255, 255, 255))
    d.rectangle([100, 96, 118, 118], fill=(0, 0, 0))  # a dark doorway
    d.rectangle([0, 0, 18, 8], fill=(255, 255, 255))
    return img


def make_cases(clean: Image.Image) -> dict[str, tuple[Image.Image, dict]]:
    flat = np.asarray(clean, dtype=np.float32) * (60 / 255) + 100
    tint = np.asarray(clean, dtype=np.float32) * np.array([1.35, 1.0, 0.7], dtype=np.float32)
    return {
        "contrast": (Image.fromarray(flat.astype(np.uint8), "RGB"), {}),
        "white_balance": (Image.fromarray(np.clip(tint, 0, 255).astype(np.uint8), "RGB"), {}),
        "straighten": (clean.rotate(4.0, resample=Image.BICUBIC, fillcolor=(128, 128, 128)), {}),
    }


def to_b64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def from_b64(data: str) -> Image.Image:
    return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")


def run(service: Service, name: str, img: Image.Image, params: dict) -> dict:
    reply = service.enhance({"enhancement": name, "image_base64": to_b64(img), "params": params})
    assert reply.status == 200, reply.body
    return reply.body


def fmt_details(details: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in details.items() if k != "fill")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--update-readme", action="store_true")
    args = parser.parse_args()

    service = Service(Settings())
    clean = draw_scene()
    cases = make_cases(clean)

    lines = []
    panels = []
    for name, (degraded, params) in cases.items():
        hurt = run(service, name, degraded, params)
        fine = run(service, name, clean, params)
        panels.append((name, degraded, from_b64(hurt["image_base64"])))
        for label, body in (("degraded photo", hurt), ("clean photo", fine)):
            t = body["timings_ms"]
            apply_ms = "not called" if t["apply"] is None else f"{t['apply']} ms"
            lines.append(f"{name} / {label}: changed={body['changed']}")
            lines.append(f"  plan: {body['plan']['reason']} ({fmt_details(body['plan']['details'])})")
            lines.append(f"  compute {t['compute']} ms, apply {apply_ms}, total {t['total']} ms")

    cap = 18
    strip = Image.new("RGB", (W * 6 + 5 * 4, H + cap), (255, 255, 255))
    d = ImageDraw.Draw(strip)
    x = 0
    for name, before, after in panels:
        strip.paste(before, (x, cap))
        d.text((x + 2, 3), f"{name}: before", fill=(0, 0, 0))
        x += W + 4
        strip.paste(after, (x, cap))
        d.text((x + 2, 3), f"{name}: after", fill=(0, 0, 0))
        x += W + 4
    (ROOT / "media").mkdir(exist_ok=True)
    strip.save(ROOT / "media" / "demo.png")

    text = "\n".join(lines)
    header = (
        f"Python {platform.python_version()} on {platform.system()} {platform.release()}. "
        "Timings are from one run on this machine and are not a benchmark."
    )
    print(header)
    print(text)
    print("wrote media/demo.png")

    if args.update_readme:
        readme = ROOT / "README.md"
        block = f"{START}\n```\n{header}\n{text}\n```\n{END}"
        content = readme.read_text(encoding="utf-8")
        pattern = re.compile(re.escape(START) + ".*?" + re.escape(END), re.S)
        if not pattern.search(content):
            raise SystemExit("README.md has no demo-output markers")
        readme.write_text(pattern.sub(lambda _m: block, content), encoding="utf-8")
        print("updated README.md")


if __name__ == "__main__":
    main()
