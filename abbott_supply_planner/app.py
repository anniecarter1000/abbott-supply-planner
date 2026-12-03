"""Abbott Supply Planner Exception Agent: Streamlit dashboard.
Run locally:  streamlit run app.py
All data is synthetic (ITP 4410 class project)."""
import io
import json
import os
import sys
from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
from pipeline import RULES, load_local, run_week, weekly_projection  # noqa: E402

st.set_page_config(page_title="Supply Planner Exception Agent", page_icon="📦", layout="wide")

BASE = os.path.dirname(__file__)
WEEKS = {"week_01": "2026-11-30", "week_02": "2026-12-07", "week_03": "2026-12-14"}
COLORS = {"Critical": "#b42318", "High": "#c4320a", "Data issue": "#667085", "Medium": "#b54708",
          "Monitor": "#475467", "OK": "#027a48"}
BG = {"Critical": "#fee4e2", "High": "#fef0c7", "Data issue": "#eaecf0", "Medium": "#fef7c3",
      "Monitor": "#f2f4f7", "OK": "#ecfdf3"}


# ---------------- data loading ----------------
def load_sheets(cfg_week):
    """Live mode: read the Google Sheets (shared 'anyone with link can view') as Excel exports."""
    def rd(fid):
        url = f"https://docs.google.com/spreadsheets/d/{fid}/export?format=xlsx"
        return {k: v.fillna("") for k, v in pd.read_excel(url, sheet_name=None, dtype=str).items()}
    return rd(cfg_week["erp"]), rd(cfg_week["forecast"]), rd(cfg_week["mfg"])


@st.cache_data(ttl=60, show_spinner=False)
def run(week, live):
    cfg = json.load(open(os.path.join(BASE, "sheets_config.json"))) if live else {}
    if week in cfg:
        erp, fc, mfg = load_sheets(cfg[week])
        source = "Google Sheets (live)"
    else:
        erp, fc, mfg = load_local(os.path.join(BASE, "data", "incoming", week))
        source = f"data/incoming/{week}"
    hub, issues, res = run_week(erp, fc, mfg, WEEKS[week])
    return hub, issues, res, source, datetime.now().strftime("%b %d %I:%M %p")


def fmt_date(x):
    return "" if pd.isna(x) else pd.Timestamp(x).strftime("%b %d")


# ---------------- email drafts (template; the ChatGPT plugin writes the polished version) ----------------
def supplier_email(r):
    need = fmt_date(r.stockout_date) or "the earliest possible date"
    return (f"Subject: Expedite request - {r.sku}, PO {r.po_number}\n\n"
            f"Hello [Supplier contact, {r.supplier_id}],\n\n"
            f"We are reviewing supply for {r.sku} ({r.description}). Our projection shows a potential shortage "
            f"around {need}, before the currently confirmed receipt date of {fmt_date(r.receipt_date)}.\n\n"
            f"Could you confirm whether {int(r.po_qty)} units on PO {r.po_number} (or a partial quantity) can be "
            f"delivered by {need}? If not, please share the earliest available delivery date.\n\n"
            f"Thank you,\n[Planner Name]\nProduction Planner II, Abbott\n\nDRAFT - planner review required. Not sent.")


def short_action(r):
    first = str(r.recommendation).split(";")[0].split(".")[0].strip()
    qty = f" (suggested qty {int(r.suggested_qty)})" if pd.notna(r.suggested_qty) and r.suggested_qty else ""
    return first + qty


def internal_email(r):
    return (f"Subject: Supply risk - {r.sku} ({r.priority}) - decision needed\n\n"
            f"Hi team,\n\n{r.sku} ({r.description}) is flagged: {r.exceptions}.\n"
            f"Evidence: {r.evidence}.\n\n"
            f"Requested decision: can we prioritize the build or approve an internal transfer to cover demand "
            f"before {fmt_date(r.stockout_date) or 'the next receipt'}? Suggested action: {short_action(r)}.\n\n"
            f"Thanks,\n[Planner Name]\n\nDRAFT - planner review required. Not sent.")


# ---------------- sidebar ----------------
st.sidebar.title("📦 Planning cycle")
week = st.sidebar.selectbox("Planning week", list(WEEKS), index=1, format_func=lambda w: f"{w.replace('_', ' ').title()} (as of {WEEKS[w]})")
live_ok = os.path.exists(os.path.join(BASE, "sheets_config.json"))
live = st.sidebar.toggle("Read live Google Sheets", value=False, disabled=not live_ok,
                         help="Reads the shared Google Sheets directly, so edits show up after you refresh.")
if st.sidebar.button("▶ Run planning cycle", type="primary", width="stretch"):
    run.clear()
page = st.sidebar.radio("Page", ["1 · Weekly exception overview", "2 · SKU validation detail", "3 · Emails & decision log"])
st.sidebar.markdown("---")
st.sidebar.markdown("**Color key**")
for k, c in COLORS.items():
    st.sidebar.markdown(f"<span style='background:{BG[k]};color:{c};padding:2px 8px;border-radius:6px;font-weight:600'>{k}</span>", unsafe_allow_html=True)
st.sidebar.caption("Code does all math. AI only explains and drafts. Nothing is ordered or sent automatically.")

try:
    hub, issues, res, source, ran_at = run(week, live)
except Exception as e:  # live sheets unreachable -> fall back to local files
    st.warning(f"Live Google Sheets unavailable ({e.__class__.__name__}); using local files.")
    hub, issues, res, source, ran_at = run(week, False)

if "decisions" not in st.session_state:
    st.session_state.decisions = []
if "drafts" not in st.session_state:  # survives page switches (widget values do not)
    st.session_state.drafts = {}

weeks = list(WEEKS)
prev_week = weeks[weeks.index(week) - 1] if weeks.index(week) > 0 else None
prev_res = None
if prev_week:
    try:
        prev_res = run(prev_week, live)[2]
    except Exception:
        prev_res = run(prev_week, False)[2]

st.title("Supply Planner Exception Agent")
st.caption(f"Production Planner II · Abbott (synthetic data) · Source: {source} · Last run {ran_at}")

# ======================= PAGE 1 =======================
if page.startswith("1"):
    if len(issues):
        st.error(f"⚠ {len(issues)} data-quality issue(s): these SKUs are blocked from recommendations until fixed.")
    else:
        st.success("✔ All source data passed validation.")
    has = lambda f, d=res: int(d.exceptions.str.contains(f, regex=False).sum())
    if prev_res is not None:
        ok_now, ok_prev = int((res.priority == "OK").sum()), int((prev_res.priority == "OK").sum())
        st.markdown(f"<div style='background:{BG['OK']};border-left:6px solid {COLORS['OK']};padding:10px;border-radius:8px;margin-bottom:8px'>"
                    f"<b style='color:{COLORS['OK']}'>{ok_now} of {len(res)} SKUs OK</b> "
                    f"({ok_now - ok_prev:+d} vs {prev_week.replace('_', ' ')})</div>", unsafe_allow_html=True)
    cols = st.columns(7)
    kpis = [("Stockout risks", has("Stockout risk"), "Critical"), ("Late POs", has("Late PO"), "Critical"),
            ("Backorders", has("Current backorder"), "High"), ("Reorder now", has("Reorder point"), "High"),
            ("Safety-stock risks", has("Safety-stock"), "Medium"), ("Forecast spikes", has("Forecast spike"), "Medium"),
            ("Excess items", has("Excess"), "Monitor")]
    flag_of = {"Stockout risks": "Stockout risk", "Late POs": "Late PO", "Backorders": "Current backorder",
               "Reorder now": "Reorder point", "Safety-stock risks": "Safety-stock", "Forecast spikes": "Forecast spike",
               "Excess items": "Excess"}
    for c, (label, v, p) in zip(cols, kpis):
        if v == 0:
            p = "OK"  # zero exceptions shows green
        delta = ""
        if prev_res is not None:
            dv = v - has(flag_of[label], prev_res)
            delta = f"<div style='font-size:12px;color:#344054'>{'▼' if dv < 0 else '▲' if dv > 0 else '='} {abs(dv)} vs last week</div>"
        c.markdown(f"<div style='background:{BG[p]};border-left:6px solid {COLORS[p]};padding:10px;border-radius:8px'>"
                   f"<div style='font-size:13px;color:#344054'>{label}</div><div style='font-size:28px;font-weight:700;color:{COLORS[p]}'>{v}</div>{delta}</div>",
                   unsafe_allow_html=True)
    st.subheader("Exceptions this week")
    f1, f2, f3 = st.columns(3)
    pri = f1.multiselect("Priority", list(COLORS), default=[p for p in COLORS if p != "OK"])
    fam = f2.multiselect("Product family", sorted(res.product_family.dropna().unique()))
    abc = f3.multiselect("ABC class", ["A", "B", "C"])
    view = res[res.priority.isin(pri)]
    if fam:
        view = view[view.product_family.isin(fam)]
    if abc:
        view = view[view.abc_class.isin(abc)]
    table = view[["priority", "sku", "description", "product_family", "abc_class", "site", "exceptions",
                  "stockout_date", "order_by_date", "suggested_qty", "recommendation"]].copy()
    table["stockout_date"] = table.stockout_date.map(fmt_date)
    table["order_by_date"] = table.order_by_date.map(fmt_date)
    st.dataframe(table.style.apply(lambda r: [f"background-color:{BG.get(r.priority, '')}"] * len(r), axis=1),
                 hide_index=True, width="stretch")
    if len(issues):
        st.subheader("Data-quality issues")
        st.dataframe(issues, hide_index=True, width="stretch")
    st.download_button("⬇ Download exception report (CSV) for the ChatGPT plugin", res.to_csv(index=False).encode(),
                       f"exception_report_{week}.csv", "text/csv")

# ======================= PAGE 2 =======================
elif page.startswith("2"):
    opts = res.sku.tolist()
    sku = st.selectbox("Select SKU", opts, format_func=lambda s: f"{s} · {res.set_index('sku').loc[s, 'priority']} · {res.set_index('sku').loc[s, 'description']}")
    r = res[res.sku == sku].iloc[0]
    h = hub[hub.sku == sku].iloc[0]
    st.markdown(f"<div style='background:{BG[r.priority]};border-left:8px solid {COLORS[r.priority]};padding:12px;border-radius:8px'>"
                f"<b style='color:{COLORS[r.priority]}'>{r.priority}</b> · <b>{r.exceptions}</b><br>{r.evidence}</div>", unsafe_allow_html=True)
    if r.priority == "Data issue":
        st.warning("Recommendation blocked: the planner must resolve the data issue first.")
    left, right = st.columns([3, 2])
    with left:
        st.markdown("**Inventory timeline (projected)**")
        d = (h.weekly_forecast_qty or 0) / 7
        days = pd.date_range(h.as_of, periods=63)
        level, pts = h.on_hand_qty - h.backorder_qty, []
        for day in days:
            if pd.notna(h.receipt_date) and day == h.receipt_date:
                level += h.po_qty
            if pd.notna(h.wo_date) and day == h.wo_date:
                level += h.wo_open_qty
            pts.append({"date": day, "units": level})
            level -= d
        df = pd.DataFrame(pts)
        line = alt.Chart(df).mark_line(strokeWidth=3, color="#1f4e79").encode(x="date:T", y=alt.Y("units:Q", title="Units"))
        layers = [line,
                  alt.Chart(pd.DataFrame({"y": [h.safety_stock_qty], "label": ["Safety stock"]})).mark_rule(color="#ca8504", strokeDash=[6, 4]).encode(y="y:Q"),
                  alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#b42318").encode(y="y:Q")]
        marks = []
        if pd.notna(h.receipt_date):
            marks.append({"date": h.receipt_date, "event": f"PO {h.po_number} arrives"})
        if pd.notna(h.erp_receipt_date) and h.erp_receipt_date != h.receipt_date:
            marks.append({"date": h.erp_receipt_date, "event": "Original ERP date (stale)"})
        if pd.notna(h.wo_date):
            marks.append({"date": h.wo_date, "event": "Work order completes"})
        if marks:
            layers.append(alt.Chart(pd.DataFrame(marks)).mark_rule(strokeDash=[2, 2], strokeWidth=2).encode(
                x="date:T", color=alt.Color("event:N", legend=alt.Legend(orient="bottom", title=None))))
        st.altair_chart(alt.layer(*layers).properties(height=320), width="stretch")
        st.caption("Blue = projected inventory · dashed gold = safety stock · red = zero (stockout) · vertical lines = supply events")
        st.markdown("**MPS-style projected on-hand (Week 11 method)**")
        st.dataframe(weekly_projection(h), hide_index=True, width="stretch")
    with right:
        st.markdown("**Source data used**")
        src = {"On hand": h.on_hand_qty, "Safety stock": h.safety_stock_qty, "Weekly forecast": h.weekly_forecast_qty,
               "Prior-week forecast": h.prior_week_forecast_qty, "4-wk moving avg (actuals)": round(h.moving_avg_4wk or 0, 1),
               "Backorders": h.backorder_qty, "Open PO": f"{h.po_number} · {h.po_qty:g} units" if pd.notna(h.po_qty) else "—",
               "Confirmed receipt": fmt_date(h.receipt_date), "Work order": f"{h.wo_open_qty:g} units by {fmt_date(h.wo_date)}" if pd.notna(h.wo_open_qty) else "—",
               "Lead time (days)": h.lead_time_days, "Inventory age (days)": h.inventory_age_days, "Unit cost ($)": h.unit_cost}
        st.dataframe(pd.DataFrame({"Field": src.keys(), "Value": [str(v) for v in src.values()]}), hide_index=True, width="stretch")
        if r.priority != "Data issue":
            st.markdown("**Course formulas**")
            fm = {"ABC class (annual $ usage)": r.abc_class, "EOQ = √(2DS/H)": r.eoq,
                  "Time between orders (days)": r.time_between_orders_days,
                  "Reorder point = d×L + SS": r.reorder_point, "Inventory position": r.inventory_position,
                  "Textbook SS = z·σ·√L (95%)": r.textbook_safety_stock, "Suggested qty (FOQ)": r.suggested_qty,
                  "Order-by date (lead-time offset)": fmt_date(r.order_by_date)}
            st.dataframe(pd.DataFrame({"Formula": fm.keys(), "Result": [str(v) for v in fm.values()]}), hide_index=True, width="stretch")
            if isinstance(r.get("ss_note"), str):
                st.info(r.ss_note)
        st.markdown("**Recommendation** (planner review required)")
        st.write(r.recommendation)
        st.markdown("**Planner decision**")
        with st.form(f"dec_{sku}"):
            dec = st.radio("Decision", ["Approve", "Edit", "Reject", "Needs Investigation"], horizontal=True)
            why = st.text_area("Rationale (required for Edit / Reject)")
            owner = st.text_input("Follow-up owner", value="Annie")
            if st.form_submit_button("Save decision"):
                if dec in ("Edit", "Reject") and not why.strip():
                    st.error("Rationale is required for Edit or Reject.")
                else:
                    st.session_state.decisions.append({"week": week, "sku": sku, "priority": r.priority, "decision": dec,
                                                       "rationale": why, "owner": owner,
                                                       "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M")})
                    st.success("Saved to decision log (page 3).")

# ======================= PAGE 3 =======================
else:
    st.subheader("Draft emails (never sent automatically)")
    st.caption("Workflow: download the CSV on page 1 → ask the ChatGPT plugin to draft the email → paste it here → "
               "edit → record the decision → send it yourself from Outlook. The paste step is the human-in-the-loop check.")
    esc = res[res.exceptions.str.contains("Stockout|Late PO|backorder", regex=True)]
    if esc.empty:
        st.success("✔ No exceptions need an escalation email this week.")
        if prev_res is not None:
            was = prev_res[prev_res.exceptions.str.contains("Stockout|Late PO|backorder", regex=True)]
            if len(was):
                st.markdown(f"**Resolved since {prev_week.replace('_', ' ')}:** " + ", ".join(
                    f"{x.sku} (was {x.priority})" for _, x in was.iterrows()))

    def keep(k):  # copy widget value into persistent storage
        st.session_state.drafts[k] = st.session_state[k]

    for _, r in esc.iterrows():
        logged = any(d["week"] == week and d["sku"] == r.sku and d.get("final_email") for d in st.session_state.decisions)
        with st.expander(f"{'✅ ' if logged else ''}{r.priority} · {r.sku} · {r.exceptions}"):
            kinds = []
            if "Late PO" in r.exceptions and pd.notna(r.po_number):
                kinds.append(("Supplier expedite request", supplier_email(r)))
            kinds.append(("Internal escalation", internal_email(r)))
            title = st.radio("Email type", [k[0] for k in kinds], horizontal=True, key=f"type_{week}_{r.sku}")
            template = dict(kinds)[title]
            base = f"{week}_{r.sku}_{title}"
            left, right = st.columns(2)
            with left:
                st.markdown("**1 · Template draft (from the code)**")
                k = f"tpl_{base}"
                st.text_area("Template", st.session_state.drafts.get(k, template), height=300, key=k,
                             on_change=keep, args=(k,), label_visibility="collapsed")
            with right:
                st.markdown("**2 · Paste the ChatGPT plugin draft**")
                k2 = f"gpt_{base}"
                st.text_area("Plugin draft", st.session_state.drafts.get(k2, ""), height=300, key=k2,
                             on_change=keep, args=(k2,), label_visibility="collapsed",
                             placeholder="Paste the plugin's email here, then edit it.")
            pasted = st.session_state.drafts.get(k2, "").strip()
            final = pasted or st.session_state.drafts.get(k, template)
            st.caption("Final email = the plugin draft if pasted, otherwise the template.")
            if pasted and str(r.sku) not in pasted:
                st.warning(f"Check: the pasted draft does not mention {r.sku}. Make sure it is for the right SKU.")
            c1, c2, c3 = st.columns([2, 2, 1])
            dec = c1.selectbox("Decision", ["Approve & send manually", "Edit", "Reject", "Needs Investigation"], key=f"dec3_{base}")
            owner = c2.text_input("Follow-up owner", value="Annie", key=f"own3_{base}")
            why = st.text_input("Rationale (required for Edit / Reject)", key=f"why3_{base}")
            if c3.button("Log", key=f"log3_{base}", type="primary"):
                if dec in ("Edit", "Reject") and not why.strip():
                    st.error("Rationale is required for Edit or Reject.")
                else:
                    st.session_state.decisions.append({"week": week, "sku": r.sku, "priority": r.priority, "decision": dec,
                                                       "rationale": why, "owner": owner, "email_type": title,
                                                       "email_source": "ChatGPT plugin" if pasted else "Template",
                                                       "final_email": final,
                                                       "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M")})
                    st.success("Logged. Send it yourself from Outlook. Nothing is sent from this app.")
                    st.rerun()

    st.subheader("Decision log")
    log = pd.DataFrame(st.session_state.decisions)
    if log.empty:
        st.caption("No decisions yet. Record them here or on page 2.")
    else:
        st.dataframe(log, hide_index=True, width="stretch",
                     column_config={"final_email": st.column_config.TextColumn("final_email", width="medium")})
        st.download_button("⬇ Download decision log (CSV)", log.to_csv(index=False).encode(), f"decision_log_{week}.csv", "text/csv")
