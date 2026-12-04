"""Cost per 1,000 requests, 12-month total cost and break-even volume (preregistration §6). Projections.

Measured inputs: arm A's tokens per request; each self-hosted arm's requests per hour on its hardware; GPU time spent
training. Everything else is an assumption, listed in `ASSUMPTIONS` and printed with every table. Serving for
self-hosted arms is sized for the busiest hour and always on (Stage 11's lesson: interactive traffic never lets a
GPU sit busy around the clock).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

HOURS_PER_MONTH = 730
DAYS_PER_MONTH = 30
VOLUMES = {"pessimistic": 100, "base": 300, "optimistic": 1000}  # guest messages per property per day
FLEETS = (2, 20, 100)
PEAK_DAY_FACTOR = 2.0  # busiest day = 2 x an average day
BUSIEST_HOUR_SHARE = 0.20  # busiest hour = 20% of the busiest day (Stage 11)

ASSUMPTIONS = {
    "volume": "100 / 300 / 1,000 guest messages per property per day (pessimistic / base / optimistic); no "
    "measurement behind them",
    "busiest hour": "20% of the busiest day; busiest day = 2 x an average day",
    "self-hosted serving": "always on, 730 h a month, sized for the busiest hour; list price, no discount",
    "API": "measured tokens per request x list price; no batch or cache discount",
    "training": "every GPU session of the training milestone, failed ones included, at list price",
    "excluded": "engineering and on-call time, storage, egress, monitoring; retraining after month 0",
}


@dataclass(frozen=True)
class ApiPrice:
    input_per_mtok: float
    output_per_mtok: float


def api_cost(input_tokens: int, output_tokens: int, price: ApiPrice) -> float:
    return (input_tokens * price.input_per_mtok + output_tokens * price.output_per_mtok) / 1_000_000


def per_thousand(total_cost: float, requests: int) -> float:
    if requests <= 0:
        raise ValueError("no requests")
    return total_cost / requests * 1000


def self_hosted_per_thousand(price_per_hour: float, requests_per_hour: float) -> float:
    """Cost per 1,000 when the hardware is kept busy (a floor: real traffic is not)."""
    if requests_per_hour <= 0:
        raise ValueError("capacity must be positive")
    return price_per_hour / requests_per_hour * 1000


def monthly_requests(per_property_day: float, properties: int) -> float:
    return per_property_day * properties * DAYS_PER_MONTH


def busiest_hour(per_property_day: float, properties: int) -> float:
    return per_property_day * properties * PEAK_DAY_FACTOR * BUSIEST_HOUR_SHARE


def servers_needed(busiest: float, requests_per_hour: float) -> int:
    if requests_per_hour <= 0:
        raise ValueError("capacity must be positive")
    return max(1, math.ceil(busiest / requests_per_hour))


def self_hosted_monthly(
    per_property_day: float, properties: int, price_per_hour: float, requests_per_hour: float
) -> float:
    n = servers_needed(busiest_hour(per_property_day, properties), requests_per_hour)
    return n * price_per_hour * HOURS_PER_MONTH


def api_monthly(per_property_day: float, properties: int, api_per_request: float) -> float:
    return monthly_requests(per_property_day, properties) * api_per_request


def twelve_month_total(training_cost: float, monthly: float) -> float:
    return training_cost + 12 * monthly


def break_even_monthly_requests(price_per_hour: float, api_per_request: float) -> float:
    """Monthly volume at which one always-on server costs what the API costs (one server, if it keeps up)."""
    if api_per_request <= 0:
        raise ValueError("API cost per request must be positive")
    return price_per_hour * HOURS_PER_MONTH / api_per_request
