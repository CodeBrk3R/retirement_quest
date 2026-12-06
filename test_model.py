"""Tests for retirement_model.py — run with: python3 test_model.py"""
import json
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retirement_model as m


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print(f"  ok: {msg}")


print("== empty data ==")
d = m.empty_data()
check([a.name for a in d.accounts] == ["HSA", "Roth 401(k)", "401(k)", "Brokerage"],
      "four standard accounts, in order")
check(m.total_now(d) == 0, "starts at $0 total")
check(d.settings.target_cents == 100_000_000, "target defaults to $1,000,000")
check(d.settings.horizon_years == 25, "horizon defaults to 25 years")
check(not d.settings.boost_enabled, "Phase 2 boost off by default")

print("== contributions only, no growth ==")
d.accounts[2].balance_cents = 0
d.accounts[2].monthly_contrib_cents = 100_00  # $100/mo into 401(k)
d.accounts[2].annual_growth_pct = 0.0
rows = m.project(d, years=1)
check(rows[0]["total_cents"] == 0, "year 0 is today's total")
check(rows[1]["total_cents"] == 1200_00, "12 x $100 = $1,200 after 1 year at 0%")

print("== compounding math ==")
d2 = m.empty_data()
d2.accounts[2].balance_cents = 12000_00  # $12,000
d2.accounts[2].annual_growth_pct = 12.0  # 1% per month, no contributions
rows2 = m.project(d2, years=1)
# 12000 * (1.01 ** 12) = 13521.90...
expected = 12000 * (1.01 ** 12)
got = rows2[1]["accounts"]["401(k)"] / 100
check(abs(got - expected) < 1.0, f"12% compounded monthly: ${got:,.2f} ~ ${expected:,.2f}")

print("== milestone ==")
d3 = m.empty_data()
d3.accounts[2].balance_cents = 60000_00
d3.accounts[2].monthly_contrib_cents = 1000_00
d3.accounts[2].annual_growth_pct = 7.0
hit = m.milestone_year(d3)
check(hit is not None and 0 < hit <= 25, f"401(k) alone hits $1M in year {hit}")
check(m.projected_total_at(d3, 25) > 1_000_000_00, "projected past $1M by year 25")

print("== Phase 2 boost ==")
d4 = m.empty_data()
d4.accounts[2].monthly_contrib_cents = 0
d4.accounts[2].annual_growth_pct = 0.0
d4.settings.boost_enabled = True
d4.settings.boost_monthly_cents = 1500_00
d4.settings.boost_start_year = d4.settings.start_year + 2
d4.settings.boost_account_id = 3
rows4 = m.project(d4, years=3)
check(rows4[1]["total_cents"] == 0, "no boost in year 1")
check(rows4[2]["total_cents"] == 18000_00,
      "boost starts in year 2: 12 x $1,500 = $18,000")
check(rows4[3]["total_cents"] == 36000_00,
      "boost adds another $18,000 in year 3")

print("== snapshots ==")
d5 = m.empty_data()
d5.accounts[0].balance_cents = 10000_00
s = m.add_snapshot(d5, date(2026, 12, 5))
check(s.total_cents() == 10000_00, "snapshot total $10,000")
m.add_snapshot(d5, date(2026, 12, 5))  # same day replaces
check(len(d5.snapshots) == 1, "same-day snapshot replaces, no duplicate")
m.delete_snapshot(d5, "2026-12-05")
check(len(d5.snapshots) == 0, "snapshot deleted")

print("== browser round-trip (JS numbers have no int/float split) ==")
d7 = m.empty_data()
d7.accounts[0].annual_growth_pct = 7.0
# Simulate a localStorage round-trip through JavaScript: 7.0 is stored
# as "7" and comes back as int 7. This used to crash the growth
# number_input with StreamlitMixedNumericTypesError (int value, float
# min/max/step) on the next load.
payload7 = m.to_dict(d7)
payload7["accounts"][0]["annual_growth_pct"] = 7  # int, as JS would return
d7b = m.from_dict(payload7)
check(isinstance(d7b.accounts[0].annual_growth_pct, float),
      "growth % coerced back to float after browser round-trip")
check(d7b.accounts[0].annual_growth_pct == 7.0, "growth % still 7.0")

print("== CRUD + roundtrip ==")
d6 = m.empty_data()
acct = m.add_account(d6, "Roth IRA", balance_cents=481_00,
                     monthly_contrib_cents=100_00)
check(acct.id == 5, "new account gets next id")
m.update_account(d6, acct.id, balance_cents=500_00)
check(next(a for a in d6.accounts if a.id == 5).balance_cents == 500_00,
      "update sticks")
m.delete_account(d6, acct.id)
check(all(a.id != 5 for a in d6.accounts), "account deleted")
payload = m.to_dict(d6)
d6b = m.from_dict(json.loads(json.dumps(payload)))
check([a.name for a in d6b.accounts] == [a.name for a in d6.accounts],
      "JSON roundtrip keeps accounts")
check(d6b.settings.target_cents == d6.settings.target_cents,
      "JSON roundtrip keeps settings")

print("\nAll retirement model tests passed.")
