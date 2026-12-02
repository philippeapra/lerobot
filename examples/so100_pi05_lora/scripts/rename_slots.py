#!/usr/bin/env python3
"""Rename LeRobot v2.1 camera keys onto pi0.5 slots and put them in slot order.

Usage:
  python rename_slots.py <dataset_root> front=base_0_rgb wrist=left_wrist_0_rgb

Bare camera names, without the observation.images. prefix.
From jinnymo/so101-pi05-base docs/07-lora-finetuning.md (adapted).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SLOTS = [
    "observation.images.base_0_rgb",
    "observation.images.left_wrist_0_rgb",
    "observation.images.right_wrist_0_rgb",
]


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2

    root = Path(sys.argv[1])
    pairs = [arg.split("=", 1) for arg in sys.argv[2:]]
    mapping = {f"observation.images.{a}": f"observation.images.{b}" for a, b in pairs}
    mapping.update(
        {f"observation.images.{a}_mask": f"observation.images.{b}_mask" for a, b in pairs}
    )

    def rekey(d: dict) -> dict:
        return {mapping.get(k, k): v for k, v in d.items()}

    info = json.loads((root / "meta/info.json").read_text())
    feats = rekey(info["features"])
    visual = [k for k, v in feats.items() if v.get("dtype") == "video"]
    ordered = [k for k in SLOTS if k in visual] + [k for k in visual if k not in SLOTS]
    info["features"] = {
        **{k: feats[k] for k in feats if k not in visual},
        **{k: feats[k] for k in ordered},
    }
    (root / "meta/info.json").write_text(json.dumps(info, indent=4))
    print("slot order:", " -> ".join(k.split(".")[-1] for k in ordered))

    stats = root / "meta/stats.json"
    if stats.exists():
        stats.write_text(json.dumps(rekey(json.loads(stats.read_text())), indent=4))

    eps = root / "meta/episodes_stats.jsonl"
    if eps.exists():
        out = []
        for line in eps.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                rec["stats"] = rekey(rec["stats"])
                out.append(json.dumps(rec))
        eps.write_text("\n".join(out) + "\n")

    for chunk in sorted((root / "videos").glob("chunk-*")):
        for old, new in mapping.items():
            if (chunk / old).is_dir():
                (chunk / old).rename(chunk / new)

    print("renamed:", ", ".join(f"{k} -> {v}" for k, v in mapping.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
