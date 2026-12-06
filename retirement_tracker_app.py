"""Retirement Growth Tracker — Streamlit UI (per-user version).

Run with:  streamlit run retirement_tracker_app.py
(Install:  pip install -r requirements.txt)

Per-user storage: each visitor's numbers live ONLY in their own
browser's localStorage (their cache), under the key
"retirement_growth_data". Nothing is written to a shared file on the
server, so visitors never see or overwrite each other's finances.
A new visitor starts with the four standard accounts at $0 — type
your balances in once and this browser remembers them. Use Export /
Import in the sidebar to back up or move your numbers to another
browser.

Projections are deterministic compound-growth illustrations, not
guarantees and not investment advice.
"""

import json
from datetime import date

import pandas as pd
import streamlit as st
from streamlit_extras.local_storage_manager import local_storage_manager

import retirement_model as m

st.set_page_config(page_title="Retirement Growth Tracker", layout="wide")

# Browser localStorage for THIS visitor only. Must be created on
# every run; ready() is False on the very first run while the
# browser syncs, so stop and let Streamlit rerun once it is ready.
_storage = local_storage_manager(key="retirement_growth_storage")
if not _storage.ready():
    st.stop()


# ---------------------------------------------------------------------------
# Data loading / saving
# ---------------------------------------------------------------------------

def load() -> m.TrackerData:
    if "data" not in st.session_state:
        payload = _storage.get("retirement_growth_data")
        if payload:
            try:
                st.session_state.data = m.from_dict(payload)
            except Exception:
                st.session_state.data = m.empty_data()
        else:
            st.session_state.data = m.empty_data()
    return st.session_state.data


def save(data: m.TrackerData) -> None:
    # Writes to this browser's localStorage only — never to the server.
    _storage["retirement_growth_data"] = m.to_dict(data)


def purge_account_widget_state() -> None:
    """Drop persisted account number-input state so fields re-render
    from the data (needed after an import replaces all accounts)."""
    for k in [k for k in st.session_state.keys()
              if k.startswith(("bal_", "contrib_", "growth_"))]:
        del st.session_state[k]


data = load()
settings = data.settings


# ---------------------------------------------------------------------------
# Sidebar: settings + backup
# ---------------------------------------------------------------------------

with st.sidebar:
    st.header("⚙️ Settings")

    target = st.number_input("Target total ($)", min_value=0.0,
                             value=settings.target_cents / 100,
                             step=50000.0, format="%.2f")
    horizon = st.number_input("Projection horizon (years)", min_value=1,
                              max_value=50, value=settings.horizon_years,
                              step=1)
    if st.button("Save settings"):
        settings.target_cents = round(target * 100)
        settings.horizon_years = int(horizon)
        save(data)
        st.success("Settings saved.")
        st.rerun()

    st.divider()
    st.header("🚀 Phase 2 boost")
    st.caption("Extra $/month redirected into one account from a later "
               "year — e.g. loan payments freed up once debts are paid off.")
    boost_on = st.checkbox("Enable extra monthly amount",
                           value=settings.boost_enabled)
    boost_amt = st.number_input("Extra amount ($/mo)", min_value=0.0,
                                value=settings.boost_monthly_cents / 100,
                                step=100.0, format="%.2f")
    boost_year = st.number_input("Starting in year", min_value=2026,
                                 max_value=2075,
                                 value=settings.boost_start_year, step=1)
    boost_acct_names = [a.name for a in data.accounts]
    boost_acct_ids = [a.id for a in data.accounts]
    if boost_acct_ids:
        default_idx = (boost_acct_ids.index(settings.boost_account_id)
                       if settings.boost_account_id in boost_acct_ids else 0)
        boost_acct_name = st.selectbox("Goes into account",
                                       options=boost_acct_names,
                                       index=default_idx)
        boost_acct_id = boost_acct_ids[
            boost_acct_names.index(boost_acct_name)]
    else:
        boost_acct_id = 0
    if st.button("Save boost"):
        settings.boost_enabled = boost_on
        settings.boost_monthly_cents = round(boost_amt * 100)
        settings.boost_start_year = int(boost_year)
        settings.boost_account_id = boost_acct_id
        save(data)
        st.success("Boost saved.")
        st.rerun()

    st.divider()
    st.header("💾 Your data")
    st.caption("Saved in this browser only — other visitors can't see it. "
               "Clearing browser data will erase it, so export a backup.")
    json_text = json.dumps(m.to_dict(data), indent=2)
    st.download_button("Export my data (JSON)", data=json_text,
                       file_name="my-retirement.json",
                       mime="application/json", use_container_width=True)
    uploaded = st.file_uploader("Import my data (JSON)", type=["json"],
                                key="import_retirement")
    if uploaded is not None:
        try:
            imported = m.from_dict(json.load(uploaded))
            st.session_state.data = imported
            save(imported)
            purge_account_widget_state()
            st.success("Imported — these numbers are now saved in this browser.")
            st.rerun()
        except Exception as e:
            st.error(f"Couldn't import that file: {e}")
    if st.button("Erase my data from this browser", use_container_width=True):
        try:
            del _storage["retirement_growth_data"]
        except KeyError:
            pass
        st.session_state.data = m.empty_data()
        purge_account_widget_state()
        st.rerun()


# ---------------------------------------------------------------------------
# Headline numbers
# ---------------------------------------------------------------------------

st.title("📈 Retirement Growth Tracker")
st.caption("Your numbers live in this browser only — each visitor sees "
           "only their own. Projections are illustrations, not guarantees.")

rows = m.project(data)
total = m.total_now(data)
monthly = m.monthly_contrib_total(data)
final_total = rows[-1]["total_cents"]
hit_year = m.milestone_year(data)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total now", m.cents_to_str(total))
c2.metric("Contributing", f"{m.cents_to_str(monthly)}/mo")
c3.metric(f"Projected in {settings.horizon_years} yrs",
          m.cents_to_str(final_total))
if hit_year is None:
    c4.metric(f"Hit {m.cents_to_str(settings.target_cents)}", "Not in horizon")
else:
    c4.metric(f"Hit {m.cents_to_str(settings.target_cents)}",
              f"Year {hit_year} ({settings.start_year + hit_year})")
st.divider()


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------

st.subheader("Accounts")
st.caption("Type your balances in once — they save automatically in "
           "this browser. Growth % is the assumed yearly return for "
           "that account.")

for acct in data.accounts:
    with st.expander(f"{acct.name} — {m.cents_to_str(acct.balance_cents)}",
                     expanded=False):
        def _save_acct(acct_id=acct.id):
            m.update_account(
                data, acct_id,
                balance_cents=round(
                    st.session_state[f"bal_{acct_id}"] * 100),
                monthly_contrib_cents=round(
                    st.session_state[f"contrib_{acct_id}"] * 100),
                annual_growth_pct=float(
                    st.session_state[f"growth_{acct_id}"]))
            save(data)

        st.number_input("Current balance ($)", min_value=0.0,
                        value=acct.balance_cents / 100,
                        step=100.0, format="%.2f",
                        key=f"bal_{acct.id}", on_change=_save_acct)
        st.number_input("Monthly contribution ($)", min_value=0.0,
                        value=acct.monthly_contrib_cents / 100,
                        step=25.0, format="%.2f",
                        key=f"contrib_{acct.id}", on_change=_save_acct)
        st.number_input("Assumed yearly growth (%)", min_value=0.0,
                        max_value=20.0, value=float(acct.annual_growth_pct),
                        step=0.5, format="%.1f",
                        key=f"growth_{acct.id}", on_change=_save_acct)
        if st.button(f"Delete {acct.name}", key=f"del_{acct.id}"):
            m.delete_account(data, acct.id)
            save(data)
            purge_account_widget_state()
            st.rerun()

with st.expander("➕ Add account"):
    with st.form("add_account"):
        name = st.text_input("Account name (e.g. Roth IRA)")
        balance = st.text_input("Starting balance ($)", value="0.00")
        contrib = st.text_input("Monthly contribution ($)", value="0.00")
        growth = st.number_input("Assumed yearly growth (%)", min_value=0.0,
                                 max_value=20.0, value=7.0, step=0.5)
        if st.form_submit_button("Add account"):
            try:
                m.add_account(data, name or "Untitled",
                              balance_cents=m.parse_money_to_cents(balance),
                              monthly_contrib_cents=m.parse_money_to_cents(contrib),
                              annual_growth_pct=float(growth))
                save(data)
                st.success(f"Added {name}.")
                st.rerun()
            except ValueError as e:
                st.error(f"Bad amount: {e}")

st.divider()


# ---------------------------------------------------------------------------
# Projection chart + table
# ---------------------------------------------------------------------------

st.subheader(f"Projection — {settings.horizon_years} years")
chart_rows = []
for r in rows:
    row = {"Year": r["year"], **{k: v / 100 for k, v in r["accounts"].items()},
           "Total": r["total_cents"] / 100}
    chart_rows.append(row)
chart_df = pd.DataFrame(chart_rows).set_index("Year")
st.line_chart(chart_df)
st.caption("Year 0 is today. Each account compounds monthly at its own "
           "growth %; monthly contributions are added each month.")

show_years = sorted({0, 1, 2, 3, 4, 5, 10, 15, 20, 25,
                     settings.horizon_years,
                     hit_year if hit_year is not None else 0})
table_rows = []
for r in rows:
    if r["year"] not in show_years:
        continue
    table_rows.append({
        "Year": r["year"],
        "Calendar": r["calendar_year"],
        **{k: m.cents_to_str(v) for k, v in r["accounts"].items()},
        "Total": m.cents_to_str(r["total_cents"]),
    })
st.dataframe(pd.DataFrame(table_rows), use_container_width=True,
             hide_index=True)
st.divider()


# ---------------------------------------------------------------------------
# Balance snapshots — track actual growth over time
# ---------------------------------------------------------------------------

st.subheader("Balance snapshots")
st.caption("Log your real balances now and then to see actual growth "
           "against the projection. Logging twice in one day replaces "
           "that day's snapshot.")

if st.button("📸 Log today's balances"):
    m.add_snapshot(data, date.today())
    save(data)
    st.success(f"Logged balances for {date.today().isoformat()}.")
    st.rerun()

if data.snapshots:
    snap_rows = []
    for s in data.snapshots:
        row = {"Date": s.date}
        for a in data.accounts:
            row[a.name] = m.cents_to_str(s.balances.get(str(a.id), 0))
        row["Total"] = m.cents_to_str(s.total_cents())
        snap_rows.append(row)
    st.dataframe(pd.DataFrame(snap_rows), use_container_width=True,
                 hide_index=True)
    if st.button("Delete latest snapshot"):
        m.delete_snapshot(data, data.snapshots[-1].date)
        save(data)
        st.rerun()
else:
    st.write("No snapshots yet — log your first one above.")

st.caption("Your numbers auto-save in this browser only — each visitor "
           "sees only their own. Educational tool only, not investment advice.")
