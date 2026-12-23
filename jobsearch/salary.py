"""salary: the figure to write in a form, from <home>/salary.json.

  {"currency": "EUR", "ask": {"map": {"Lisbon": 44000}, "default": 39000},
   "floor": 34000, "contractor_factor": 1.25}

All figures are per year, before tax. Your figure for the city comes first. When the posting states a band, the
answer stays inside it: your figure if it fits, the middle if you would ask
for less than the band starts at, the top if you would ask for more. A top
below your floor returns no figure: that one is for you to decide.
"""

import json
import re

from . import home
from .posting import InputError, plain
from .posting import currency as currency_codes


def load_salary():
    p = home() / "salary.json"
    if not p.exists():
        raise InputError(f"no salary figures yet at {p}: see `python3 -m jobsearch guide onboard`, step 5")
    cfg = json.loads(p.read_text(encoding="utf-8"))
    ask = cfg.get("ask") if isinstance(cfg, dict) else None
    table = ask.get("map", {}) if isinstance(ask, dict) else None
    if not isinstance(table, dict):
        raise InputError(f'{p}: expected {{"currency": "EUR", "ask": {{"map": {{}}, "default": 39000}}, "floor": 34000}}')
    numbers = [ask.get("default"), cfg.get("floor"), cfg.get("contractor_factor", 1), *table.values()]
    if not all(isinstance(n, (int, float)) and not isinstance(n, bool) and n > 0 for n in numbers) \
            or not re.fullmatch(r"[A-Za-z]{3}", str(cfg.get("currency"))):
        raise InputError(f"{p}: needs a currency code, and numbers above zero for floor, ask.default, ask.map "
                         "and contractor_factor")
    if min([ask["default"], *table.values()]) < cfg["floor"]:
        raise InputError(f"{p}: one of the figures to ask is below the floor of {cfg['floor']:,}")
    return cfg


def salary_ask(cfg, city=None, band_min=None, band_max=None, currency=None, contractor=False):
    cur = cfg["currency"]
    if currency and cur.upper() not in (currency_codes(currency) or (currency.upper(),)):
        return {"ask": None, "currency": currency.upper(), "rule": f"you decide: your figures are in {cur}"}
    if band_min is not None and band_max is None:
        raise InputError("a band needs its maximum")
    if band_max is not None and (band_min or 0) > band_max:
        raise InputError("the band's minimum is above its maximum")
    table = {plain(k): v for k, v in cfg["ask"].get("map", {}).items()}
    known = city is not None and plain(city) in table
    amount = table[plain(city)] if known else cfg["ask"]["default"]
    rule = f"your figure for {city}" if known else "your default figure"
    floor = cfg["floor"]
    if contractor:
        factor = cfg.get("contractor_factor", 1.0)
        amount, floor = round(amount * factor), round(floor * factor)
        rule += f", times {factor:g} as a contractor"
    if band_max is not None:
        if band_max < floor:
            return {"ask": None, "currency": cur, "rule": f"you decide: the band ends at {band_max:,.0f}, "
                                                          f"below your floor of {floor:,.0f}"}
        if amount > band_max:
            amount, rule = band_max, "top of the posted band: your figure is above it"
        elif amount < (band_min or 0):
            amount, rule = (band_min + band_max) / 2, "middle of the posted band: your figure is below it"
        else:
            rule += ", inside the posted band"
    return {"ask": int(round(amount)), "currency": cur, "rule": rule}
