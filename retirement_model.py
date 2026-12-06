"""Data model and projection math for the Retirement Growth Tracker.

Pure Python — no UI dependencies — so the logic can be tested directly.
The Streamlit UI lives in ``retirement_tracker_app.py`` and imports from here.

Storage: the UI keeps the data in the visitor's own browser localStorage
(their cache) under the key ``retirement_growth_data``. Nothing is written
to a shared file on the server, so visitors never see or overwrite each
other's numbers. A new visitor starts with the four standard accounts at
$0 — they type their own balances in once and the browser remembers them.

Projections are deterministic compound-growth illustrations, not
guarantees and not investment advice: each account compounds monthly at
annual_growth_pct / 12, with its monthly contribution added each month.
"""

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date

DEFAULT_GROWTH_PCT = 7.0
DEFAULT_HORIZON_YEARS = 25
DEFAULT_TARGET_CENTS = 100_000_000  # $1,000,000

# The four standard accounts, in display order.
STANDARD_ACCOUNTS = ("HSA", "Roth 401(k)", "401(k)", "Brokerage")


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def cents_to_str(cents: int) -> str:
    """123456 -> '$1,234.56' ; negative values show '-$1,234.56'."""
    sign = "-" if cents < 0 else ""
    return f"{sign}${abs(cents) / 100:,.2f}"


def dollars_to_cents(dollars: float) -> int:
    return int(round(dollars * 100))


def parse_money_to_cents(text: str) -> int:
    """'$1,234.56' / '1234.56' / '85' -> cents. Raises ValueError on junk."""
    cleaned = re.sub(r"[$,\s]", "", (text or "").strip())
    if not cleaned:
        raise ValueError("empty amount")
    return int(round(float(cleaned) * 100))


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class Account:
    id: int
    name: str
    balance_cents: int = 0
    monthly_contrib_cents: int = 0
    annual_growth_pct: float = DEFAULT_GROWTH_PCT


@dataclass
class Settings:
    target_cents: int = DEFAULT_TARGET_CENTS
    horizon_years: int = DEFAULT_HORIZON_YEARS
    start_year: int = 2026  # calendar year of Year 0 (today)
    # Phase 2 boost: an extra monthly amount redirected into one account
    # from a later calendar year (e.g. freed-up loan payments).
    boost_enabled: bool = False
    boost_monthly_cents: int = 150_000  # $1,500/mo
    boost_start_year: int = 2030
    boost_account_id: int = 3  # id of the account the boost goes into


@dataclass
class Snapshot:
    """A dated record of actual balances, for tracking real growth."""
    date: str  # ISO date
    balances: dict = field(default_factory=dict)  # str(account id) -> cents

    def total_cents(self) -> int:
        return sum(self.balances.values())


@dataclass
class TrackerData:
    settings: Settings = field(default_factory=Settings)
    accounts: list = field(default_factory=list)  # list[Account]
    snapshots: list = field(default_factory=list)  # list[Snapshot]


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def to_dict(data: TrackerData) -> dict:
    """TrackerData -> plain JSON-serialisable dict (for browser storage)."""
    return {
        "settings": asdict(data.settings),
        "accounts": [asdict(a) for a in data.accounts],
        "snapshots": [asdict(s) for s in data.snapshots],
    }


def from_dict(payload: dict) -> TrackerData:
    """Plain dict (from JSON / browser storage) -> TrackerData.

    Numeric fields are coerced to their expected types: a browser
    localStorage round-trip goes through JavaScript numbers, which have
    no int/float distinction — a stored 7.0 comes back as 7 (int).
    Without this, a float field like annual_growth_pct arrives as an
    int and Streamlit's number_input raises StreamlitMixedNumericTypesError
    (int value with float min/max/step).
    """
    if not isinstance(payload, dict):
        raise ValueError("tracker payload must be a dict")
    settings_raw = payload.get("settings", {})
    settings = Settings(**{
        **settings_raw,
        "target_cents": int(settings_raw.get("target_cents", DEFAULT_TARGET_CENTS)),
        "horizon_years": int(settings_raw.get("horizon_years", DEFAULT_HORIZON_YEARS)),
        "start_year": int(settings_raw.get("start_year", 2026)),
        "boost_monthly_cents": int(settings_raw.get("boost_monthly_cents", 150_000)),
        "boost_start_year": int(settings_raw.get("boost_start_year", 2030)),
        "boost_account_id": int(settings_raw.get("boost_account_id", 3)),
        "boost_enabled": bool(settings_raw.get("boost_enabled", False)),
    })
    accounts = []
    for a in payload.get("accounts", []):
        accounts.append(Account(
            id=int(a["id"]),
            name=a["name"],
            balance_cents=int(a.get("balance_cents", 0)),
            monthly_contrib_cents=int(a.get("monthly_contrib_cents", 0)),
            annual_growth_pct=float(a.get("annual_growth_pct", DEFAULT_GROWTH_PCT)),
        ))
    snapshots = [Snapshot(**s) for s in payload.get("snapshots", [])]
    return TrackerData(settings=settings, accounts=accounts,
                       snapshots=snapshots)


def empty_data() -> TrackerData:
    """Fresh tracker for a new visitor: the four standard accounts at $0.

    Deliberately NOT seeded with anyone's real balances — seeding would
    show one person's finances to every visitor. Each visitor types
    their own numbers in once; the browser cache keeps them.
    """
    data = TrackerData()
    data.settings = Settings(start_year=date.today().year)
    data.accounts = [
        Account(id=i + 1, name=name,
                annual_growth_pct=DEFAULT_GROWTH_PCT)
        for i, name in enumerate(STANDARD_ACCOUNTS)
    ]
    return data


# ---------------------------------------------------------------------------
# Totals
# ---------------------------------------------------------------------------

def total_now(data: TrackerData) -> int:
    return sum(a.balance_cents for a in data.accounts)


def monthly_contrib_total(data: TrackerData) -> int:
    return sum(a.monthly_contrib_cents for a in data.accounts)


# ---------------------------------------------------------------------------
# Projection
# ---------------------------------------------------------------------------

def project(data: TrackerData, years: int = None) -> list:
    """Year-by-year projection, Year 0 = today through ``years``.

    Each row: {"year": int, "calendar_year": int,
               "accounts": {name: cents}, "total_cents": int}.
    Monthly compounding inside each year: balance grows by
    annual_growth_pct / 12 each month, then that month's contribution
    (plus the Phase 2 boost, once its start year is reached) is added.
    """
    horizon = data.settings.horizon_years if years is None else years
    balances = {a.id: a.balance_cents for a in data.accounts}
    rows = [{
        "year": 0,
        "calendar_year": data.settings.start_year,
        "accounts": {a.name: a.balance_cents for a in data.accounts},
        "total_cents": total_now(data),
    }]
    boost_acct = next(
        (a for a in data.accounts if a.id == data.settings.boost_account_id),
        None)
    for y in range(1, horizon + 1):
        cal_year = data.settings.start_year + y
        for a in data.accounts:
            monthly_rate = a.annual_growth_pct / 100.0 / 12.0
            contrib = a.monthly_contrib_cents
            if (data.settings.boost_enabled and boost_acct is not None
                    and a.id == boost_acct.id
                    and cal_year >= data.settings.boost_start_year):
                contrib += data.settings.boost_monthly_cents
            bal = balances[a.id]
            for _ in range(12):
                bal = bal * (1.0 + monthly_rate) + contrib
            balances[a.id] = int(round(bal))
        rows.append({
            "year": y,
            "calendar_year": cal_year,
            "accounts": {a.name: balances[a.id] for a in data.accounts},
            "total_cents": sum(balances.values()),
        })
    return rows


def milestone_year(data: TrackerData) -> int | None:
    """First projected year the total reaches the target, or None."""
    for row in project(data):
        if row["total_cents"] >= data.settings.target_cents:
            return row["year"]
    return None


def projected_total_at(data: TrackerData, year: int) -> int:
    rows = project(data)
    year = max(0, min(year, len(rows) - 1))
    return rows[year]["total_cents"]


# ---------------------------------------------------------------------------
# Snapshots (actual balances over time)
# ---------------------------------------------------------------------------

def add_snapshot(data: TrackerData, on: date = None) -> Snapshot:
    """Log today's actual balances. Replaces any snapshot for the same
    date so logging twice in one day doesn't create duplicates."""
    on = on or date.today()
    snap = Snapshot(date=on.isoformat(),
                    balances={str(a.id): a.balance_cents
                              for a in data.accounts})
    data.snapshots = [s for s in data.snapshots if s.date != snap.date]
    data.snapshots.append(snap)
    data.snapshots.sort(key=lambda s: s.date)
    return snap


def delete_snapshot(data: TrackerData, snapshot_date: str) -> None:
    data.snapshots = [s for s in data.snapshots if s.date != snapshot_date]


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

def next_account_id(data: TrackerData) -> int:
    return max((a.id for a in data.accounts), default=0) + 1


def add_account(data: TrackerData, name: str, balance_cents: int = 0,
                monthly_contrib_cents: int = 0,
                annual_growth_pct: float = DEFAULT_GROWTH_PCT) -> Account:
    acct = Account(id=next_account_id(data), name=name.strip(),
                   balance_cents=balance_cents,
                   monthly_contrib_cents=monthly_contrib_cents,
                   annual_growth_pct=annual_growth_pct)
    data.accounts.append(acct)
    return acct


def update_account(data: TrackerData, account_id: int, **changes) -> Account:
    acct = next(a for a in data.accounts if a.id == account_id)
    for k, v in changes.items():
        setattr(acct, k, v)
    return acct


def delete_account(data: TrackerData, account_id: int) -> None:
    data.accounts = [a for a in data.accounts if a.id != account_id]
    if data.settings.boost_account_id == account_id:
        data.settings.boost_account_id = (
            data.accounts[0].id if data.accounts else 0)
    for s in data.snapshots:
        s.balances.pop(str(account_id), None)
