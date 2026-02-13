from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import yaml  # type: ignore

ROOT = Path(__file__).resolve().parents[1]


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def dump_yaml(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", default="configs/chengdu_se300.yaml")
    parser.add_argument("--out-dir", default="configs/exp_grid")
    parser.add_argument("--se-sizes", default="300,800,1500,3000")
    parser.add_argument("--b-scales", default="0.5,1.0,1.5")
    args = parser.parse_args()

    template_path = ROOT / args.template
    tpl = load_yaml(template_path)
    base_b = float(tpl["budget"]["B"])

    se_sizes = [int(x.strip()) for x in args.se_sizes.split(",") if x.strip()]
    b_scales = [float(x.strip()) for x in args.b_scales.split(",") if x.strip()]

    out_dir = ROOT / args.out_dir
    count = 0
    for se in se_sizes:
        for scale in b_scales:
            cfg = load_yaml(template_path)
            cfg["demand"]["se_size"] = se
            cfg["budget"]["B"] = int(round(base_b * scale))
            scale_tag = str(scale).replace(".", "p")
            cfg["output"]["out_dir"] = f"outputs/run_grid_se{se}_b{scale_tag}/"
            out_name = f"chengdu_se{se}_b{scale_tag}.yaml"
            dump_yaml(out_dir / out_name, cfg)
            count += 1

    print(f"[done] generated {count} configs in {out_dir}")


if __name__ == "__main__":
    main()
