# Retirement Growth Tracker — Per-User Streamlit Version

Same idea as the web Retirement Growth Tracker, as a Streamlit app where
each visitor gets their own numbers.

## How it works
- Numbers are saved in each visitor's own browser localStorage (their
  cache), key `retirement_growth_data` — persists across refreshes.
- Nothing is written to a shared file on the server, so visitors never see
  or overwrite each other's finances.
- A new visitor starts with the four standard accounts (HSA, Roth 401(k),
  401(k), Brokerage) at $0. Type your balances in once; the browser
  remembers them.
- Sidebar has Export my data (JSON) and Import my data (JSON) so you can
  back up, or move to another browser/device.
- Clearing browser data erases that browser's numbers — export a backup first.

## What it tracks
- Per-account balance, monthly contribution, and assumed yearly growth %
  (adjustable per account; add custom accounts like a Roth IRA)
- 25-year projection (adjustable target + horizon) with monthly compounding
- Line chart: each account + total, and a projection table
- "Hit $1M" year, based on the target in Settings
- Phase 2 boost: an extra $/month into one account from a chosen year
  (e.g. loan payments redirected into investing once debts clear)
- Balance snapshots: log your real balances over time to track actual
  growth against the projection

Projections are deterministic compound-growth illustrations, not
guarantees and not investment advice.

## For Michael: moving your numbers in
A ready-to-import file with your current balances is kept outside this
folder (so it never gets pushed to a public repo) at
`workspace/goals/1-million-in-25-years/files/retirement-starting-balances.json`.
In the app, open the sidebar, use Import my data, and pick that file.
It loads only into your browser. Edit anything after importing; the HSA
figure in it is the full balance, not just the invested part, so change
it if you'd rather track only the invested part.

## Run it
```
pip install -r requirements.txt
streamlit run retirement_tracker_app.py
```

## Files
- `retirement_tracker_app.py` — Streamlit UI (run this)
- `retirement_model.py` — data model + projection math, plus
  `to_dict` / `from_dict` / `empty_data` for browser storage
- `requirements.txt` — streamlit + streamlit-extras (for localStorage) + pandas
- `test_model.py` — sanity tests for the model (`python3 test_model.py`)
