# -*- coding: utf-8 -*-
"""Shared, Odoo-free helpers for the ePromo procurement plugins:
money (minor units), delivery timestamps, and error/JSON formatting."""
import json
import math

from dateutil import parser as date_parser


def whole_step(increment):
    """ePromo's ordering step as a whole number. UCP quantities are whole, so a fractional
    step (a 2.5 kg bag) is ordered in its smallest whole multiple (5 kg), as ePromo applies it."""
    if not increment or increment <= 0:
        return 1
    for k in range(1, 1001):
        multiple = round(increment * k, 6)
        if multiple == int(multiple):
            return int(multiple)
    return math.ceil(increment)


def step_offset(minimum, increment):
    """Where ePromo's steps start. A piece product whose whole minimum is above its whole
    step and off it is sold from the minimum up (3 by 2: 3, 5, 7; 4 is refused), so the steps count
    from `minimum % step`. Every other product uses plain multiples of the step (0)."""
    if not minimum or not increment or minimum != int(minimum) or increment != int(increment):
        return 0
    minimum, step = int(minimum), int(increment)
    return minimum % step if minimum > step else 0


def round_up(qty, step, offset=0):
    """`qty` raised to the next quantity on the whole `step`, counted from `offset`."""
    return int(math.ceil(round(((qty or 0) - offset) / step, 6)) * step) + offset


def cents_to_float(cents):
    return (cents or 0) / 100.0


def vat_rate(obj):
    """VAT rate in percent from a line item (`<vendor>.vat_rate`) or a catalog variant
    (`metadata.vat_rate`); None when the merchant sent none."""
    obj = obj or {}
    for key, value in obj.items():
        if key.endswith(".vat_rate") and value is not None:
            return float(value)
    value = (obj.get("metadata") or {}).get("vat_rate")
    return float(value) if value is not None else None


def find_total(totals, type_="total"):
    """Return the amount (minor units) of the first total of `type_`."""
    for t in (totals or []):
        if t.get("type") == type_:
            return t.get("amount") or 0
    return 0


def parse_dt(value):
    """ISO-8601 (with tz) -> naive UTC datetime for Odoo storage; False if empty/bad."""
    if not value:
        return False
    try:
        dt = date_parser.isoparse(value)
    except (ValueError, TypeError):
        return False
    if dt.tzinfo is not None:
        dt = dt.astimezone(tz=None).replace(tzinfo=None)
    return dt


def dump_json(data):
    try:
        return json.dumps(data, indent=2, ensure_ascii=False)
    except (TypeError, ValueError):
        return ""


def fmt_error(exc):
    """One human string for a UcpError: ePromo's own messages when it sent any (not the raw
    HTTP body they came in), else the transport error."""
    contents = []
    for m in getattr(exc, "messages", []) or []:
        c = m.get("content") if isinstance(m, dict) else None
        if c and c not in contents:
            contents.append(c)
    return " · ".join(contents) if contents else str(exc)
