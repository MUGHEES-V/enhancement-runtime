"""The command line shape: enhance photo.jpg --enhancement contrast --out out.jpg"""

from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

from .config import Settings
from .registry import default_registry
from .service import Service


def _parse_params(items: list[str]) -> dict:
    params = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep or not key:
            raise SystemExit(f"enhance: --param needs key=value, got {item!r}")
        try:
            params[key] = json.loads(value)
        except ValueError:
            params[key] = value
    return params


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="enhance", description="Run one enhancement on one photo.")
    parser.add_argument("photo", nargs="?", help="path to the input image")
    parser.add_argument("--enhancement", "-e", help="name of the enhancement")
    parser.add_argument("--out", "-o", help="where to write the result (.jpg or .png)")
    parser.add_argument("--plan-only", action="store_true", help="print the plan and render nothing")
    parser.add_argument("--param", "-p", action="append", default=[], metavar="KEY=VALUE", help="enhancement parameter, JSON value")
    parser.add_argument("--list", action="store_true", help="list the registered enhancements and exit")
    args = parser.parse_args(argv)

    if args.list:
        for item in default_registry.describe():
            print(f"{item['name']}: {item['description']}")
        return 0
    if not args.photo or not args.enhancement:
        parser.error("a photo and --enhancement are required")
    if not args.plan_only and not args.out:
        parser.error("--out is required unless --plan-only is given")

    out_format = "jpeg" if args.out and Path(args.out).suffix.lower() in (".jpg", ".jpeg") else "png"
    payload = {
        "enhancement": args.enhancement,
        "image_path": args.photo,
        "params": _parse_params(args.param),
        "plan_only": args.plan_only,
        "output_format": out_format,
    }
    service = Service(Settings.from_env(), allow_paths=True)
    reply = service.enhance(payload)
    if reply.status != 200:
        print(json.dumps(reply.body), file=sys.stderr)
        return 1

    body = reply.body
    if body["image_base64"] is not None:
        Path(args.out).write_bytes(base64.b64decode(body["image_base64"]))
        body["written_to"] = args.out
    body.pop("image_base64")
    print(json.dumps(body, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
