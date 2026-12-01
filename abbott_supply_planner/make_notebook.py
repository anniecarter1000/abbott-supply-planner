import json

pipeline_code = open("/home/claude/abbott_supply_planner/src/pipeline.py").read()

FILE_IDS = '''FILES = {
    "week_01": {
        "as_of": "2026-11-30",
        "erp": "1neYWPd3_8CveEhAqOFv1nybnwjItFeanlheDEY-StVM",
        "forecast": "1gigiJ9z1tEFXCvBBY473avYZkvBHN_OW-maHdXNaSBY",
        "mfg": "1CC1cYjLWgXKxA8LrdmonNVCNPRhEKxbn0nHdbJwYJpc",
    },
    "week_02": {
        "as_of": "2026-12-07",
        "erp": "1ukOs1ET9pzGhBi5F12vo5XOm6VwZP30HWnsbg6H8LyE",
        "forecast": "1BeaO8tk1GfbySpW1bBrmfnPYsHOs_ZChKl_22rZVfhc",
        "mfg": "1uraETh3TxyC9iSfE6CxHN6yEP4uTT374A7KxRcaW_k0",
    },
}
OUTPUT_FOLDER_ID = "1fYdjv2ZmCzkMIQgHgprm4N2GgVFGGkPa"  # ITP 4410 – Abbott Supply Planner Data'''

cells = []
def md(s): cells.append({"cell_type": "markdown", "metadata": {}, "source": s.strip("\n")})
def code(s): cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n")})

md("""
# Abbott Supply Planner Exception Agent
**ITP 4410 Semester Project** · Izzie Chimenti and Annie Carter

**Production Planner II, Abbott Laboratories** (all data synthetic)\n\n**Flow:** 3 source systems (Google Sheets) → **Standardize** → **Validate** → **Planning Data Hub** → **Exception rules (Python, deterministic)** → **AI agent explains + drafts emails** → **Planner approves / edits / rejects**

> Design choice: the code does all the math, so numbers are consistent and auditable. The AI only explains the calculated facts and drafts emails. It never orders, changes plans, or sends anything.

Run cells top to bottom (Runtime → Run all). Sign in with the Google account that owns the data folder when asked.
""")

md("## 1. Setup: connect to Google Sheets")
code("""
from google.colab import auth
auth.authenticate_user()
import gspread
from google.auth import default
creds, _ = default()
gc = gspread.authorize(creds)

import pandas as pd, numpy as np, json, warnings
import matplotlib.pyplot as plt
warnings.filterwarnings("ignore")
pd.set_option("display.max_colwidth", 200)

""" + FILE_IDS + """

def load_workbook(file_id):
    \"\"\"Reads every tab of a Google Sheet into a dict of DataFrames (all values as text, like a raw export).\"\"\"
    sh = gc.open_by_key(file_id)
    out = {}
    for ws in sh.worksheets():
        vals = ws.get_all_values()
        out[ws.title] = pd.DataFrame(vals[1:], columns=vals[0]) if vals else pd.DataFrame()
    return out
print("Connected ✔")
""")

md("""
## 2. Pipeline code
Steps: **Standardize** (rename each system's fields, fix SKU/site/date formats) → **Validate** (block bad data) → **Merge** into the Planning Data Hub → **Calculate** exceptions.

Search for `COURSE FORMULAS` to find the safety stock / reorder point / order-quantity formulas from 4410.
""")
code(pipeline_code)

md("## 3. Run the weekly planning cycle\nChange `WEEK` to `\"week_01\"` or `\"week_02\"`.")
code("""
WEEK = "week_02"   # <-- select planning week

def run(week):
    f = FILES[week]
    return run_week(load_workbook(f["erp"]), load_workbook(f["forecast"]), load_workbook(f["mfg"]), f["as_of"])

hub, issues, results = run(WEEK)
print(f"Planning week: {WEEK} (as of {FILES[WEEK]['as_of']}) | SKUs: {len(hub)} | data-quality issues: {len(issues)}")
""")

md("### KPI summary")
code("""
def has(flag): return results.exceptions.str.contains(flag).sum()
kpis = {
    "Critical stockouts": has("Stockout risk"),
    "Reorder now": has("Reorder point"),
    "Backorders": has("Current backorder"),
    "Late POs": has("Late PO"),
    "Safety-stock risks": has("Safety-stock risk"),
    "Forecast spikes": has("Forecast spike"),
    "Excess items": has("Excess"),
    "Data-quality blocks": (results.priority == "Data issue").sum(),
}
fig, ax = plt.subplots(figsize=(10, 2.6))
colors = ["#b42318", "#c4320a", "#c4320a", "#b54708", "#ca8504", "#6941c6", "#475467", "#667085"]
ax.barh(list(kpis.keys())[::-1], list(kpis.values())[::-1], color=colors[::-1])
for i, v in enumerate(list(kpis.values())[::-1]): ax.text(v + 0.05, i, str(v), va="center")
ax.set_title(f"Exceptions this week ({WEEK})", loc="left"); ax.spines[["top", "right"]].set_visible(False); ax.set_xticks([])
plt.show()
""")

md("### Data-quality issues (these SKUs get NO recommendation)")
code("issues if len(issues) else print('No data-quality issues ✔')")

md("### Exception table (sorted by priority)")
code("""
show = results[results.priority != "OK"][["priority", "sku", "description", "exceptions", "evidence", "recommendation"]]
def color(v):
    return {"Critical": "background-color:#fee4e2", "High": "background-color:#fef0c7",
            "Data issue": "background-color:#eaecf0", "Medium": "background-color:#fef7c3"}.get(v, "")
sty = show.style
(sty.map if hasattr(sty, "map") else sty.applymap)(color, subset=["priority"]).hide(axis="index")
""")

md("## 4. SKU detail: inventory timeline\nPick a SKU to see the evidence the planner validates.")
code("""
SKU = "SH-201"   # <-- pick any SKU

def timeline(sku, horizon_days=60):
    r = hub[hub.sku == sku].iloc[0]; res = results[results.sku == sku].iloc[0]
    d = (r.weekly_forecast_qty or 0) / 7
    days = pd.date_range(r.as_of, periods=horizon_days)
    inv = []
    level = r.on_hand_qty - r.backorder_qty
    for day in days:
        if pd.notna(r.receipt_date) and day == r.receipt_date: level += r.po_qty
        if pd.notna(r.wo_date) and day == r.wo_date: level += r.wo_open_qty
        inv.append(level); level -= d
    fig, ax = plt.subplots(figsize=(10, 3.5))
    ax.plot(days, inv, lw=2, color="#1f4e79", label="Projected inventory")
    ax.axhline(r.safety_stock_qty, color="#ca8504", ls="--", label=f"Safety stock ({r.safety_stock_qty:g})")
    ax.axhline(0, color="#b42318", lw=1)
    if pd.notna(r.receipt_date): ax.axvline(r.receipt_date, color="#027a48", ls=":", label=f"PO {r.po_number} arrives")
    if pd.notna(r.erp_receipt_date) and r.erp_receipt_date != r.receipt_date:
        ax.axvline(r.erp_receipt_date, color="#98a2b3", ls=":", label="Original ERP date (stale)")
    if pd.notna(r.wo_date): ax.axvline(r.wo_date, color="#6941c6", ls=":", label="Work order completes")
    ax.set_title(f"{sku} · {r.description} · {res.priority}", loc="left")
    ax.legend(fontsize=8, loc="upper right"); ax.spines[["top", "right"]].set_visible(False)
    plt.show()
    print("Exceptions:", res.exceptions); print("Evidence:", res.evidence); print("Recommendation:", res.recommendation)
    for c in ["abc_class", "eoq", "reorder_point", "inventory_position", "textbook_safety_stock", "suggested_qty", "order_by_date"]:
        if c in res and pd.notna(res[c]): print(f"{c}: {res[c]}")
    display(weekly_projection(r))  # Week 11 MPS-style projected on-hand

timeline(SKU)
""")

md("## 5. Week-over-week: what changed?")
code("""
_, _, r1 = run("week_01"); _, _, r2 = run("week_02")
cmp = r1[["sku", "priority", "exceptions"]].merge(r2[["sku", "priority", "exceptions"]], on="sku", suffixes=(" wk1", " wk2"))
cmp["change"] = np.where(cmp["priority wk1"] == cmp["priority wk2"], "", "⚠ changed")
cmp.sort_values("change", ascending=False).style.hide(axis="index")
""")

md("""
## 6. AI agent: explain + draft emails
The agent receives **only the calculated facts** (no raw data, no math to do).

**Option A: Custom GPT (no API key needed).** Run the next cell. It saves this week's exceptions as a Google Sheet in your project folder. Upload or paste it into your Custom GPT (instructions in section 8).

**Option B: OpenAI API** (only if you have a key). Use the cell after.
""")
code("""
agent_input = results[results.priority != "OK"].copy()
for c in agent_input.select_dtypes(include=["datetime64[ns]"]).columns:
    agent_input[c] = agent_input[c].dt.strftime("%Y-%m-%d")
agent_input = agent_input.fillna("").astype(str)

title = f"exception_report_{WEEK}"
sh = gc.create(title, folder_id=OUTPUT_FOLDER_ID)
sh.sheet1.update([agent_input.columns.tolist()] + agent_input.values.tolist())
print("Saved for the agent:", sh.url)
""")
code("""
# OPTION B: only run if you have an OpenAI API key (Colab: key icon on the left → add secret OPENAI_API_KEY)
USE_API = False
if USE_API:
    from google.colab import userdata
    from openai import OpenAI
    client = OpenAI(api_key=userdata.get("OPENAI_API_KEY"))
    AGENT_INSTRUCTIONS = \"\"\"(paste the instructions from the Custom GPT Setup doc here)\"\"\"
    facts = agent_input[["priority","sku","description","exceptions","evidence","recommendation","po_number","receipt_date","suggested_qty"]].to_dict("records")
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "system", "content": AGENT_INSTRUCTIONS},
                  {"role": "user", "content": "Validated exceptions this week:\\n" + json.dumps(facts, indent=1)}])
    print(resp.choices[0].message.content)
""")

md("## 7. Planner decision log (human in the loop)\nRecord a decision for each exception: **Approve / Edit / Reject / Needs Investigation**. Reject or Edit requires a rationale.")
code("""
DECISIONS = {
    # "SKU": ("Decision", "Rationale", "Follow-up owner")
    "SH-201": ("Approve", "Send expedite request to supplier", "Annie"),
    "SH-401": ("Needs Investigation", "Supplier date is 'TBD'; call supplier", "Izzie"),
}
log = []
for sku, (dec, why, owner) in DECISIONS.items():
    assert dec in ("Approve", "Edit", "Reject", "Needs Investigation"), f"bad decision for {sku}"
    assert dec not in ("Reject", "Edit") or why.strip(), f"{sku}: rationale required"
    log.append({"week": WEEK, "sku": sku, "decision": dec, "rationale": why, "owner": owner,
                "timestamp": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M")})
decision_log = pd.DataFrame(log); decision_log
""")

md("""
## 8. Custom GPT\nSetup steps, the full instructions and the knowledge file are in the **Deliverables** folder: *Custom GPT Setup* and *Planning Rules and Formulas*.
""")

nb = {"cells": cells, "metadata": {"colab": {"provenance": []}, "kernelspec": {"display_name": "Python 3", "name": "python3"},
      "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 0}
json.dump(nb, open("/home/claude/abbott_supply_planner/Abbott_Supply_Planner_Agent.ipynb", "w"), indent=1)
print("notebook written")
