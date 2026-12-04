"""12-month cost per arm at pessimistic / base / optimistic volumes, and the break-even volume (projections).

    .venv\\Scripts\\python.exe scripts\\cost_model.py --scenarios --api-per-request 0.0001 \\
        --self-hosted D:0.192:5000 --training-usd 3.10

Measured inputs come from saved runs and are passed as flags, never hard-coded: the API arm's cost per request
(tokens x list price), each self-hosted arm's hourly price and measured requests per hour on its hardware, and the
GPU cost of training. Everything else is an assumption from `s15.costs.ASSUMPTIONS`, printed with every table.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s15 import costs  # noqa: E402


@dataclass(frozen=True)
class SelfHosted:
    name: str
    price_per_hour: float
    requests_per_hour: float


def parse_self_hosted(value: str) -> SelfHosted:
    """NAME:PRICE_PER_HOUR:REQUESTS_PER_HOUR, e.g. D:0.192:5000."""
    try:
        name, price, rph = value.split(":")
        out = SelfHosted(name, float(price), float(rph))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use NAME:PRICE_PER_HOUR:REQUESTS_PER_HOUR") from exc
    if out.price_per_hour <= 0 or out.requests_per_hour <= 0:
        raise argparse.ArgumentTypeError("price and requests per hour must be positive")
    return out


def scenario_table(api_per_request: float, hosted: list[SelfHosted], training_usd: float) -> str:
    lines = ["# 12-month cost (projection)", "", "Assumptions:"]
    lines += [f"- {k}: {v}" for k, v in costs.ASSUMPTIONS.items()]
    lines += ["", f"Measured inputs: API ${api_per_request:.6f} per request; training ${training_usd:.2f} (GPU)."]
    lines += [f"- {h.name}: ${h.price_per_hour:.4f}/h, {h.requests_per_hour:,.0f} requests per hour (measured)"
              for h in hosted]  # fmt: skip
    head = "| Properties | Scenario | Messages / month | API (A) 12 months |"
    sep = "|---|---|---|---|"
    for h in hosted:
        head += f" {h.name} 12 months (servers) |"
        sep += "---|"
    lines += ["", head, sep]
    for fleet in costs.FLEETS:
        for scenario, per_day in costs.VOLUMES.items():
            monthly = costs.monthly_requests(per_day, fleet)
            api = costs.twelve_month_total(0.0, costs.api_monthly(per_day, fleet, api_per_request))
            row = f"| {fleet} | {scenario} | {monthly:,.0f} | ${api:,.2f} |"
            for h in hosted:
                servers = costs.servers_needed(costs.busiest_hour(per_day, fleet), h.requests_per_hour)
                total = costs.twelve_month_total(
                    training_usd, costs.self_hosted_monthly(per_day, fleet, h.price_per_hour, h.requests_per_hour)
                )
                row += f" ${total:,.2f} ({servers}) |"
            lines.append(row)
    lines += ["", "| Arm | Break-even messages per month (one always-on server vs the API) |", "|---|---|"]
    for h in hosted:
        be = costs.break_even_monthly_requests(h.price_per_hour, api_per_request)
        lines.append(f"| {h.name} | {be:,.0f} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--scenarios", action="store_true", help="print every fleet x volume scenario")
    p.add_argument("--api-per-request", type=float, required=True)
    p.add_argument("--self-hosted", type=parse_self_hosted, action="append", default=[])
    p.add_argument("--training-usd", type=float, required=True)
    p.add_argument("--out", type=Path)
    args = p.parse_args(argv)
    if not args.scenarios:
        p.error("--scenarios is the only mode")
    if args.api_per_request <= 0 or args.training_usd < 0:
        p.error("API cost per request must be positive and training cost not negative")
    text = scenario_table(args.api_per_request, args.self_hosted, args.training_usd)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
