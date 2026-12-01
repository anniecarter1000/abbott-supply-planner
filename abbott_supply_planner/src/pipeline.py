# ============================================================
# Abbott Supply Planner Exception Agent — data pipeline
# Steps: Ingest -> Standardize -> Validate -> Merge -> Calculate
# The code does ALL the math (auditable, repeatable).
# The AI agent only explains these results and drafts emails.
# ============================================================
import math
import re
from datetime import timedelta

import numpy as np
import pandas as pd

# ---------- Planning rules (mirrors data/reference/planning_rules.json) ----------
RULES = {
    "excess_coverage_days": 180,     # excess if more than ~6 months of supply
    "aging_threshold_days": 365,     # slow-moving if older than 1 year
    "forecast_spike_pct": 0.25,      # forecast jump > 25% vs prior week
    "service_level": 0.95,           # 95% cycle service level
    "z": 1.65,                       # z-value for 95% (standard normal table)
    "ordering_cost_per_po": 150.0,   # S in EOQ ($ per order, fictional)
    "holding_cost_pct": 0.20,        # H = 20% of unit cost per year (Week 8, Yellow Press example)
    "working_days_per_year": 250,
}
SITE_MAP = {  # every system names sites differently
    "1010": "MENLO PARK", "MENLO PARK, CA": "MENLO PARK", "MP-01": "MENLO PARK",
    "1020": "PLYMOUTH", "PLYMOUTH, MN": "PLYMOUTH", "PLY-02": "PLYMOUTH",
}
SUBASSEMBLIES = {"SH-701", "SH-702"}  # dependent-demand (intermediate) items
PRIORITY_RANK = {"Critical": 0, "High": 1, "Medium": 2, "Monitor": 3, "OK": 4}
SORT_ORDER = {"Critical": 0, "High": 1, "Data issue": 2, "Medium": 3, "Monitor": 4, "OK": 5}


# ======================= 1. STANDARDIZE helpers =======================
def clean_sku(x):
    """'sh-102', 'SH102', 'SH-102 ' -> 'SH-102'"""
    s = re.sub(r"[\s\-]", "", str(x).upper())
    m = re.match(r"^([A-Z]+)(\d+)$", s)
    return f"{m.group(1)}-{m.group(2)}" if m else s


def clean_site(x):
    return SITE_MAP.get(str(x).strip().upper(), str(x).strip().upper())


def parse_date(x):
    """Handles 20261221, '12/21/2026', '21-Dec-2026', '2026/12/21', real dates. Bad/text -> NaT."""
    if x is None or (isinstance(x, float) and math.isnan(x)) or str(x).strip() in ("", "nan", "NaT", "None"):
        return pd.NaT
    s = str(x).strip()
    if re.fullmatch(r"\d{8}(\.0)?", s):
        return pd.to_datetime(s[:8], format="%Y%m%d", errors="coerce")
    for fmt in ("%m/%d/%Y", "%d-%b-%Y", "%Y/%m/%d", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M:%S"):
        try:
            return pd.to_datetime(s, format=fmt)
        except (ValueError, TypeError):
            pass
    if not re.search(r"\d", s):  # text like 'TBD' -> invalid
        return pd.NaT
    return pd.to_datetime(s, errors="coerce")


def num(x):
    return pd.to_numeric(x, errors="coerce")


# ======================= 2. INGEST + STANDARDIZE =======================
def standardize(erp, fc, mfg):
    """erp/fc/mfg = dict of sheet name -> DataFrame (raw exports). Returns standardized tables."""
    inv = erp["Inventory Snapshot"].rename(columns={
        "MATNR": "sku", "WERKS": "site", "LABST": "on_hand_qty", "EISBE": "safety_stock_qty",
        "INV_AGE_DAYS": "inventory_age_days"})
    po = erp["Open Purchase Orders"].rename(columns={
        "EBELN": "po_number", "MATNR": "sku", "LIFNR": "supplier_id", "MENGE": "po_qty",
        "EINDT": "erp_receipt_date", "PLIFZ": "lead_time_days"})
    mm = erp["Material Master"].rename(columns={
        "MATNR": "sku", "MAKTX": "description", "PROD_FAMILY": "product_family",
        "BSTMI": "min_order_qty", "BSTRF": "lot_size", "STPRS": "unit_cost",
        "PLIFZ": "master_lead_time_days"})
    f = fc["Weekly Forecast"].rename(columns={
        "SKU Code": "sku", "Location": "site", "Forecast Qty": "weekly_forecast_qty",
        "Prior Week Forecast Qty": "prior_week_forecast_qty"})
    bo = fc["Backorder Report"].rename(columns={
        "SKU Code": "sku", "Location": "site", "Backorder Qty": "backorder_qty",
        "Customer Need Date": "customer_need_date", "Priority": "backorder_priority"})
    hist = fc["Demand History"].rename(columns={
        "SKU Code": "sku", "Location": "site", "Actual Demand Qty": "actual_qty"})
    wo = mfg["Work Order Status"].rename(columns={
        "Item Number": "sku", "Site Code": "site", "Planned Completion Date": "wo_date"})
    conf = mfg["Supplier Confirmations"].rename(columns={
        "Item Number": "sku", "PO Number": "po_number",
        "Latest Confirmed Date": "supplier_date_raw", "Delay Reason": "delay_reason"})

    for t in (inv, po, mm, f, bo, hist, wo, conf):
        if "sku" in t:
            t["sku"] = t["sku"].map(clean_sku)
        if "site" in t:
            t["site"] = t["site"].map(clean_site)
    for t in (po, conf):
        t["po_number"] = t["po_number"].astype(str).str.replace(r"\.0$", "", regex=True)

    po["erp_receipt_date"] = po["erp_receipt_date"].map(parse_date)
    conf["supplier_date"] = conf["supplier_date_raw"].map(parse_date)
    bo["customer_need_date"] = bo["customer_need_date"].map(parse_date)
    bo["backorder_qty"] = num(bo["backorder_qty"])
    wo["wo_date"] = wo["wo_date"].map(parse_date)
    wo["wo_open_qty"] = num(wo["Released Qty"]) - num(wo["Completed Qty"])
    hist["Week Start"] = hist["Week Start"].map(parse_date)
    hist["actual_qty"] = num(hist["actual_qty"])
    for c in ("on_hand_qty", "safety_stock_qty", "inventory_age_days"):
        inv[c] = num(inv[c])
    for c in ("weekly_forecast_qty", "prior_week_forecast_qty"):
        f[c] = num(f[c])
    if "master_lead_time_days" not in mm:
        mm["master_lead_time_days"] = np.nan
    for c in ("min_order_qty", "lot_size", "unit_cost", "master_lead_time_days"):
        mm[c] = num(mm[c])
    po["lead_time_days"] = num(po["lead_time_days"])
    po["po_qty"] = num(po["po_qty"])
    return dict(inv=inv, po=po, mm=mm, fc=f, bo=bo, hist=hist, wo=wo, conf=conf)


# ======================= 3. VALIDATE =======================
def validate(t):
    """Returns a table of data-quality issues. Any SKU listed here gets NO recommendation."""
    issues = []
    inv = t["inv"]
    site_of = lambda sku: inv.loc[inv.sku == sku, "site"].iloc[0] if (inv.sku == sku).any() else ""
    dups = inv[inv.duplicated(["sku", "site"], keep=False)]
    for (s, si), g in dups.groupby(["sku", "site"]):
        issues.append((s, si, "Duplicate record", f"Duplicate inventory records ({len(g)} rows, on-hand {[int(v) for v in g.on_hand_qty]})"))
    for _, r in inv[inv.on_hand_qty < 0].iterrows():
        issues.append((r.sku, r.site, "Negative quantity", f"Negative on-hand quantity ({r.on_hand_qty:g})"))
    for _, r in inv[inv.on_hand_qty.isna()].iterrows():
        issues.append((r.sku, r.site, "Missing value", "Missing on-hand quantity"))
    for _, r in t["po"][t["po"].lead_time_days.isna()].iterrows():
        issues.append((r.sku, site_of(r.sku), "Missing value", f"Missing lead time on PO {r.po_number}"))
    c = t["conf"]
    raw = c.supplier_date_raw.astype(str).str.strip()
    bad = c[c.supplier_date.isna() & ~raw.isin(["", "nan", "None", "NaT"])]
    for _, r in bad.iterrows():
        issues.append((r.sku, site_of(r.sku), "Invalid date", f"Unreadable supplier confirmed date '{r.supplier_date_raw}' on PO {r.po_number}"))
    for s in set(inv.sku) - set(t["fc"].sku):
        issues.append((s, site_of(s), "Missing value", "No forecast found"))
    unmatched = set(t["conf"].po_number) - set(t["po"].po_number)
    for p in unmatched:
        issues.append(("", "", "Unmatched PO", f"Supplier confirmation for PO {p} has no matching ERP PO"))
    return pd.DataFrame(issues, columns=["sku", "site", "issue_type", "issue"])


# ======================= 4. MERGE -> Planning Data Hub =======================
def build_hub(t, asof):
    inv = t["inv"].drop_duplicates(["sku", "site"], keep="first")
    hub = inv.merge(t["mm"][["sku", "description", "product_family", "min_order_qty", "lot_size", "unit_cost",
                             "master_lead_time_days"]], on="sku", how="left")
    hub = hub.merge(t["fc"][["sku", "site", "weekly_forecast_qty", "prior_week_forecast_qty"]], on=["sku", "site"], how="left")
    bo = t["bo"].groupby(["sku", "site"], as_index=False).agg(
        backorder_qty=("backorder_qty", "sum"), customer_need_date=("customer_need_date", "min"))
    hub = hub.merge(bo, on=["sku", "site"], how="left")
    # The supplier's latest confirmed date overrides the (possibly stale) ERP date
    po = t["po"].merge(t["conf"][["po_number", "supplier_date", "delay_reason"]], on="po_number", how="left")
    po["receipt_date"] = po["supplier_date"].fillna(po["erp_receipt_date"])
    po["slip_days"] = (po["supplier_date"] - po["erp_receipt_date"]).dt.days
    po = po.sort_values("receipt_date").drop_duplicates("sku")
    hub = hub.merge(po[["sku", "po_number", "supplier_id", "po_qty", "erp_receipt_date", "receipt_date",
                        "slip_days", "delay_reason", "lead_time_days"]], on="sku", how="left")
    wo = t["wo"][t["wo"].wo_open_qty > 0].sort_values("wo_date").drop_duplicates(["sku", "site"])
    hub = hub.merge(wo[["sku", "site", "Work Order", "wo_open_qty", "wo_date"]], on=["sku", "site"], how="left")
    # Demand history -> average, variability (for safety stock) and a 4-week moving average (Week 3)
    h = t["hist"].sort_values("Week Start")
    stats = h.groupby(["sku", "site"])["actual_qty"].agg(avg_weekly_demand="mean", std_weekly_demand="std").reset_index()
    ma4 = h.groupby(["sku", "site"])["actual_qty"].apply(lambda s: s.tail(4).mean()).rename("moving_avg_4wk").reset_index()
    hub = hub.merge(stats, on=["sku", "site"], how="left").merge(ma4, on=["sku", "site"], how="left")
    hub["backorder_qty"] = hub["backorder_qty"].fillna(0)
    # PO lead time first; otherwise the material-master planned lead time (items with no open PO)
    hub["lead_time_days"] = hub["lead_time_days"].fillna(hub["master_lead_time_days"])
    hub["as_of"] = pd.Timestamp(asof)
    return hub


# ======================= 5. COURSE FORMULAS =======================
def eoq(annual_demand, unit_cost):
    """Week 8: EOQ = sqrt(2DS / H), H = 20% of unit cost per year."""
    H = RULES["holding_cost_pct"] * unit_cost
    if not annual_demand or not H or pd.isna(H):
        return np.nan
    return math.sqrt(2 * annual_demand * RULES["ordering_cost_per_po"] / H)


def abc_classes(hub):
    """Week 8: ABC analysis on annual dollar usage (A ~ top 80% of $, B next 15%, C last 5%)."""
    usage = (hub.weekly_forecast_qty.fillna(0) * 52 * hub.unit_cost.fillna(0))
    df = pd.DataFrame({"sku": hub.sku, "usage": usage}).sort_values("usage", ascending=False)
    df["cum_pct"] = df.usage.cumsum() / df.usage.sum()
    df["abc_class"] = np.where(df.cum_pct <= 0.80, "A", np.where(df.cum_pct <= 0.95, "B", "C"))
    # make sure the item that crosses 80% is still A
    return df.set_index("sku")[["usage", "abc_class"]]


def weekly_projection(r, weeks=8):
    """Week 11 MPS/MRP record: projected on-hand = last week's on-hand + receipts - requirement.
    Requirement = max(forecast, booked orders); open backorders are booked demand due now (week 1)."""
    rows, onhand = [], r.on_hand_qty
    for w in range(weeks):
        start = r.as_of + timedelta(weeks=w)
        end = start + timedelta(days=7)
        receipts = 0
        if pd.notna(r.receipt_date) and start <= r.receipt_date < end and pd.notna(r.po_qty):
            receipts += r.po_qty
        if pd.notna(r.wo_date) and start <= r.wo_date < end and pd.notna(r.wo_open_qty):
            receipts += r.wo_open_qty
        booked = r.backorder_qty if w == 0 else 0
        req = max(r.weekly_forecast_qty or 0, booked) if w else (r.weekly_forecast_qty or 0) + booked
        onhand = onhand + receipts - req
        rows.append({"week": f"Wk {w + 1} ({start:%b %d})", "requirement": round(req), "receipts": round(receipts),
                     "projected_on_hand": round(onhand), "safety_stock": r.safety_stock_qty,
                     "status": "SHORT" if onhand < 0 else ("Below SS" if onhand < r.safety_stock_qty else "OK")})
    return pd.DataFrame(rows)


# ======================= 6. CALCULATE exceptions =======================
REC = {"Stockout risk": "Expedite supply / review work-order acceleration",
       "Late PO": "Request expedite from supplier",
       "Current backorder": "Escalate; prioritize allocation to backorder",
       "Safety-stock risk": "Review by the order-by date; consider pulling in receipt",
       "Reorder point reached": "Release a replenishment order now",
       "Excess / slow-moving": "Hold replenishment; inventory-disposition review",
       "Forecast spike": "Validate demand with commercial team before ordering"}


def calculate(hub, issues):
    rows = []
    bad = set(issues.sku)
    abc = abc_classes(hub)
    for _, r in hub.iterrows():
        asof = r.as_of
        d = (r.weekly_forecast_qty or 0) / 7                       # daily demand
        out = dict(sku=r.sku, site=r.site, description=r.description, product_family=r.product_family,
                   abc_class=abc.abc_class.get(r.sku), on_hand=r.on_hand_qty, safety_stock=r.safety_stock_qty,
                   weekly_forecast=r.weekly_forecast_qty, backorder=r.backorder_qty, po_number=r.po_number,
                   po_qty=r.po_qty, supplier_id=r.supplier_id, receipt_date=r.receipt_date,
                   work_order_qty=r.wo_open_qty, work_order_date=r.wo_date, lead_time_days=r.lead_time_days)
        if r.sku in bad:
            out.update(priority="Data issue", exceptions="Data quality block",
                       evidence="; ".join(issues.loc[issues.sku == r.sku, "issue"]),
                       recommendation="Resolve data issue before any planning action. No order recommendation.")
            rows.append(out)
            continue

        # ---- inventory position & projection ----
        avail = r.on_hand_qty - r.backorder_qty                     # net of booked-but-unfilled orders
        days_supply = r.on_hand_qty / d if d > 0 else np.inf        # days of supply = on_hand / daily demand
        stockout_date = asof + timedelta(days=max(avail, 0) / d) if d > 0 else pd.NaT
        supplies = [(r.receipt_date, r.po_qty, "PO"), (r.wo_date, r.wo_open_qty, "WO")]
        supplies = [s for s in supplies if pd.notna(s[0]) and pd.notna(s[1])]
        nxt = min(supplies, key=lambda s: s[0]) if supplies else None
        days_to = max((nxt[0] - asof).days, 0) if nxt else 28   # no supply scheduled -> 4-week planning window
        proj = avail - d * days_to                                  # projected inventory at next receipt
        on_order = sum(s[1] for s in supplies)
        inv_position = r.on_hand_qty + on_order - r.backorder_qty   # Week 8: on-hand + on-order (- backorders)
        out.update(days_of_supply=round(days_supply, 1), inventory_position=round(inv_position),
                   stockout_date=stockout_date if (proj < 0 or avail <= 0) else pd.NaT,
                   projected_at_next_supply=round(proj),
                   next_supply=f"{nxt[2]} {int(nxt[1])} on {nxt[0]:%b %d}" if nxt else "None scheduled")

        # ---- exception rules ----
        flags, ev, pr = [], [], []
        if avail <= 0 or proj < 0:
            flags.append("Stockout risk"); pr.append("Critical")
            ev.append(f"On hand {r.on_hand_qty:g} (net of backorders {avail:g}), demand {d:.1f}/day -> runs out ~{stockout_date:%b %d}; "
                      f"next supply: {out['next_supply']}")
        elif proj < r.safety_stock_qty:
            flags.append("Safety-stock risk"); pr.append("Medium")
            ev.append(f"Projected {proj:.0f} units at next supply ({out['next_supply']}) vs safety stock {r.safety_stock_qty:g}")
        if pd.notna(r.receipt_date) and pd.notna(stockout_date) and (proj < 0 or avail <= 0) and r.receipt_date > stockout_date:
            flags.append("Late PO"); pr.append("Critical")
            slip = f"; supplier slipped {int(r.slip_days)} days vs ERP date ({r.delay_reason})" if pd.notna(r.slip_days) and r.slip_days > 0 else ""
            ev.append(f"PO {r.po_number} arrives {r.receipt_date:%b %d}, after stockout{slip}")
        rop_now = d * r.lead_time_days + r.safety_stock_qty if pd.notna(r.lead_time_days) else np.nan
        if pd.notna(rop_now) and inv_position <= rop_now and "Stockout risk" not in flags and "Safety-stock risk" not in flags:
            flags.append("Reorder point reached"); pr.append("High")
            ev.append(f"Inventory position {inv_position:.0f} <= reorder point {rop_now:.0f} (d x L + SS = {d:.1f} x {r.lead_time_days:g} + {r.safety_stock_qty:g})")
        if r.backorder_qty > 0:
            flags.append("Current backorder"); pr.append("High")
            ev.append(f"Backorder {r.backorder_qty:g} units, customer need date {r.customer_need_date:%b %d}")
        if days_supply > RULES["excess_coverage_days"] or r.inventory_age_days > RULES["aging_threshold_days"]:
            flags.append("Excess / slow-moving"); pr.append("Monitor")
            ev.append(f"{days_supply:.0f} days of supply; inventory age {r.inventory_age_days:g} days")
        if r.prior_week_forecast_qty and r.weekly_forecast_qty / r.prior_week_forecast_qty - 1 > RULES["forecast_spike_pct"]:
            chg = r.weekly_forecast_qty / r.prior_week_forecast_qty - 1
            vs_ma = r.weekly_forecast_qty / r.moving_avg_4wk - 1 if r.moving_avg_4wk else np.nan
            flags.append("Forecast spike"); pr.append("Medium")
            ev.append(f"Forecast {r.prior_week_forecast_qty:g} -> {r.weekly_forecast_qty:g} (+{chg:.0%} vs prior week, "
                      f"+{vs_ma:.0%} vs 4-week moving average of actuals); validate before ordering")

        # ---- course formulas ----
        L = r.lead_time_days
        D_annual = (r.weekly_forecast_qty or 0) * 52
        q_eoq = eoq(D_annual, r.unit_cost)                                            # Week 8
        tbo_days = q_eoq / D_annual * RULES["working_days_per_year"] if D_annual and pd.notna(q_eoq) else np.nan
        ss_textbook = (RULES["z"] * (r.std_weekly_demand or 0) * math.sqrt(L / 7)) if pd.notna(L) else np.nan  # textbook
        rop = d * L + r.safety_stock_qty if pd.notna(L) else np.nan                   # Week 8: ROP = d x L + SS
        sugg, order_by = 0, pd.NaT
        if any(f in flags for f in ("Stockout risk", "Safety-stock risk", "Late PO", "Reorder point reached")) and pd.notna(L):
            # Project plan: SS + demand during lead time - projected inventory at receipt
            raw = max(0, r.safety_stock_qty + d * L - max(proj, 0))
            # Week 11 FOQ lot-sizing: order a fixed quantity = max(EOQ, MOQ), rounded up to the lot size
            foq = max(q_eoq if pd.notna(q_eoq) else 0, r.min_order_qty or 0)
            lot = r.lot_size if pd.notna(r.lot_size) and r.lot_size > 0 else 1
            sugg = int(math.ceil(max(raw, foq) / lot) * lot) if raw > 0 else 0
            # Week 11 lead-time offset: release the order L days before it is needed
            need_date = stockout_date if "Stockout risk" in flags else asof + timedelta(days=max(proj, 0) / d if d else 0)
            order_by = (need_date - timedelta(days=int(L))).normalize()
        out.update(annual_demand=round(D_annual), eoq=round(q_eoq) if pd.notna(q_eoq) else None,
                   time_between_orders_days=round(tbo_days, 1) if pd.notna(tbo_days) else None,
                   textbook_safety_stock=round(ss_textbook) if pd.notna(ss_textbook) else None,
                   reorder_point=round(rop) if pd.notna(rop) else None, suggested_qty=sugg,
                   order_by_date=order_by)
        if r.sku in SUBASSEMBLIES:
            out["ss_note"] = "Dependent-demand subassembly: Week 11 advises minimal safety stock; buffer at the finished-good level"
        elif pd.notna(ss_textbook) and r.safety_stock_qty < ss_textbook:
            out["ss_note"] = f"Current safety stock {r.safety_stock_qty:g} is below the 95% service-level level ({ss_textbook:.0f})"

        rec = "; ".join(REC[f] for f in flags) if flags else "Monitor"
        if sugg:
            late = " (ALREADY PAST: order release is late, expedite)" if order_by < asof else ""
            rec += f". Suggested qty {sugg}, order by {order_by:%b %d}{late} (planner review required)"
        out.update(priority=min(pr, key=PRIORITY_RANK.get) if pr else "OK",
                   exceptions=", ".join(flags) if flags else "None",
                   evidence="; ".join(ev) if ev else "Within limits", recommendation=rec)
        rows.append(out)
    res = pd.DataFrame(rows)
    return res.sort_values("priority", key=lambda s: s.map(SORT_ORDER), kind="stable").reset_index(drop=True)


def run_week(erp, fc, mfg, asof):
    t = standardize(erp, fc, mfg)
    issues = validate(t)
    hub = build_hub(t, asof)
    return hub, issues, calculate(hub, issues)


def load_local(folder):
    """Load the three source exports for one week from a local folder."""
    rd = lambda f: {k: v.fillna("") for k, v in pd.read_excel(f"{folder}/{f}", sheet_name=None, dtype=str).items()}
    return rd("erp_inventory_export.xlsx"), rd("demand_forecast_export.xlsx"), rd("manufacturing_supplier_export.xlsx")
