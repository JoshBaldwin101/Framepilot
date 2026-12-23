"""Deliberate paid OpenAI probe. Not part of ordinary tests."""

from __future__ import annotations

import argparse
import asyncio
import sys

from framepilot.credentials import resolve_key
from framepilot.provider.adapter import OpenAIAdapter, normalize_response
from framepilot.provider.request import build_request, initial_items


TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x00\x03\x00\x01\x00\x05\xfe\xd4\xef\x00\x00\x00\x00IEND\xaeB`\x82"
)


async def probe(model: str) -> None:
    adapter = OpenAIAdapter()
    items = initial_items("", "Reply with the single word ready. Do not call tools.", TINY_PNG)
    request = build_request(model=model, effort="low", fast=False, items=items)
    first = normalize_response(await adapter.create(request))
    print(model, "first", first["id"], "tier", first["service_tier"], "usage", first.get("usage"))
    second = normalize_response(await adapter.create(request))
    print(model, "second cached", (second.get("usage") or {}).get("input_tokens_details"))
    print(model, "transformations", second.get("input_transformations"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--i-understand-this-costs-money", action="store_true")
    parser.add_argument("--model", default="gpt-6.1-terra")
    args = parser.parse_args()
    if not args.i_understand_this_costs_money:
        raise SystemExit("Refusing to run. Pass --i-understand-this-costs-money")
    key, source = resolve_key()
    if not key:
        raise SystemExit("No API key configured")
    print("Using key source:", source)
    asyncio.run(probe(args.model))


if __name__ == "__main__":
    sys.exit(main())
