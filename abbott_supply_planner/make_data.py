"""Generate synthetic Abbott Structural Heart supply-planning data (Week 01 + Week 02).
All numbers are FAKE. Product family names are public Abbott Structural Heart product lines."""
import json, os, random, shutil
from datetime import date, timedelta
import pandas as pd

random.seed(42)
ROOT = "/home/claude/abbott_supply_planner"
if os.path.exists(f"{ROOT}/data"):
    shutil.rmtree(f"{ROOT}/data")  # only data is regenerated; tests/ and src/ are kept

SITES = {"1010": ("Menlo Park, CA", "MP-01"), "1020": ("Plymouth, MN", "PLY-02")}

MASTER = [
    # sku, desc, family, site, min_order, lot, approved, lead_days, supplier, unit
    ("SH-101", "MitraClip G5 XTW Clip Delivery System", "MitraClip", "1010", 100, 50, "X", 35, "SUP-1001", "EA"),
    ("SH-102", "MitraClip G5 NTW Clip Delivery System", "MitraClip", "1010", 100, 50, "X", 35, "SUP-1001", "EA"),
    ("SH-103", "MitraClip Steerable Guide Catheter", "MitraClip", "1010", 100, 50, "X", 28, "SUP-1004", "EA"),
    ("SH-201", "TriClip G5 XT Delivery System", "TriClip", "1010", 100, 50, "X", 42, "SUP-1002", "EA"),
    ("SH-202", "TriClip G5 XTW Delivery System", "TriClip", "1010", 50, 25, "X", 42, "SUP-1002", "EA"),
    ("SH-301", "Navitor TAVI Valve 23mm", "Navitor", "1010", 100, 50, "X", 42, "SUP-1003", "EA"),
    ("SH-302", "Navitor TAVI Valve 25mm", "Navitor", "1010", 100, 50, "X", 42, "SUP-1003", "EA"),
    ("SH-303", "Navitor TAVI Valve 29mm", "Navitor", "1010", 100, 50, "X", 42, "SUP-1003", "EA"),
    ("SH-304", "FlexNav Delivery System", "Navitor", "1010", 50, 25, "X", None, "SUP-1004", "EA"),  # missing lead time (wk1)
    ("SH-401", "Amulet LAA Occluder 25mm", "Amulet", "1010", 100, 50, "X", 35, "SUP-1005", "EA"),
    ("SH-402", "Amulet LAA Occluder 31mm", "Amulet", "1010", 100, 50, "X", 35, "SUP-1005", "EA"),
    ("SH-501", "Portico TAVI Valve 27mm", "Portico", "1010", 50, 25, "X", 56, "SUP-1003", "EA"),
    ("SH-601", "Tendyne Mitral Valve Large", "Tendyne", "1010", 25, 5, "X", 56, "SUP-1006", "EA"),
    ("SH-701", "Clip Arm Subassembly (Nitinol)", "MitraClip", "1020", 200, 100, "X", 14, "INTERNAL", "EA"),
    ("SH-702", "Valve Frame Subassembly", "Navitor", "1020", 200, 100, "X", 14, "INTERNAL", "EA"),
]
SUPPLIERS = {
    "SUP-1001": "Pacific Catheter Components (fictional)",
    "SUP-1002": "Bay Precision Medical (fictional)",
    "SUP-1003": "Northstar Tissue & Valve (fictional)",
    "SUP-1004": "Sierra Polymer Tubing (fictional)",
    "SUP-1005": "Midwest Nitinol Works (fictional)",
    "SUP-1006": "Coastal Implant Machining (fictional)",
}

# ---------------- scenario numbers per week ----------------
# fields: on_hand, ss, age, fcst, prior_fcst, backorder (qty, need_date, priority) | None,
#         po (po#, qty, erp_date, supplier_latest_date, delay_reason, ship_status, in_transit) | None,
#         wo (wo#, released, completed, planned_date) | None, scenario label
D = date
W1 = {
    "SH-101": dict(oh=900, ss=300, age=60, f=120, pf=115, bo=None, po=("4500101", 400, D(2026,12,21), D(2026,12,21), "", "Not shipped", 0), wo=None, s="Normal supply"),
    "SH-102": dict(oh=120, ss=200, age=35, f=150, pf=145, bo=None, po=("4500102", 500, D(2026,12,28), D(2026,12,28), "", "Not shipped", 0), wo=None, s="Stockout before next PO (critical)"),
    "SH-103": dict(oh=400, ss=300, age=45, f=70, pf=68, bo=None, po=("4500103", 300, D(2026,12,21), D(2026,12,21), "", "Not shipped", 0), wo=None, s="Safety stock breached, no stockout"),
    "SH-201": dict(oh=260, ss=150, age=50, f=80, pf=78, bo=None, po=("4500201", 400, D(2026,12,14), D(2027,1,11), "Raw material shortage - nitinol wire", "Delayed", 0), wo=None, s="Late PO: supplier pushed receipt past stockout date (ERP date is stale)"),
    "SH-202": dict(oh=40, ss=100, age=20, f=60, pf=60, bo=(35, D(2026,12,4), "High"), po=None, wo=("WO-88202", 120, 0, D(2026,12,9)), s="Existing backorder (+ stockout risk until work order completes 12/9)"),
    "SH-301": dict(oh=600, ss=150, age=55, f=90, pf=88, bo=None, po=("4500301", 300, D(2026,12,28), D(2026,12,28), "", "Not shipped", 0), wo=None, s="Normal supply"),
    "SH-302": dict(oh=950, ss=150, age=40, f=140, pf=95, bo=None, po=("4500302", 400, D(2027,1,4), D(2027,1,4), "", "Not shipped", 0), wo=None, s="Forecast spike (+47% vs prior week)"),
    "SH-303": dict(oh=450, ss=120, age=70, f=60, pf=62, bo=None, po=("4500303", 200, D(2026,12,21), D(2026,12,21), "", "In transit", 200), wo=None, s="Normal supply"),
    "SH-304": dict(oh=300, ss=80, age=30, f=40, pf=41, bo=None, po=("4500304", 150, D(2026,12,28), D(2026,12,28), "", "Not shipped", 0), wo=None, s="Bad data: missing lead time -> block recommendation"),
    "SH-401": dict(oh=700, ss=200, age=65, f=110, pf=108, bo=None, po=("4500401", 400, D(2026,12,21), D(2026,12,21), "", "Not shipped", 0), wo=None, s="Normal supply"),
    "SH-402": dict(oh=350, ss=120, age=40, f=70, pf=70, bo=None, po=("4500402", 200, D(2026,12,28), D(2026,12,28), "", "Not shipped", 0), wo=None, s="Bad data: duplicate SKU/site inventory record"),
    "SH-501": dict(oh=1300, ss=60, age=410, f=25, pf=26, bo=None, po=None, wo=None, s="Excess / slow-moving (~364 days of supply, 410 days old)"),
    "SH-601": dict(oh=-15, ss=20, age=90, f=10, pf=10, bo=None, po=("4500601", 50, D(2027,1,18), D(2027,1,18), "", "Not shipped", 0), wo=None, s="Bad data: negative on-hand"),
    "SH-701": dict(oh=800, ss=250, age=15, f=200, pf=195, bo=None, po=None, wo=("WO-88701", 600, 0, D(2026,12,10)), s="Normal supply (covered by work order)"),
    "SH-702": dict(oh=340, ss=250, age=12, f=150, pf=150, bo=None, po=None, wo=("WO-88702", 400, 0, D(2026,12,14)), s="Safety stock breached until work order completes"),
}
W2 = {
    "SH-101": dict(oh=785, ss=300, age=67, f=118, pf=120, bo=None, po=("4500101", 400, D(2026,12,21), D(2026,12,21), "", "Shipped", 400), wo=None, s="Normal supply"),
    "SH-102": dict(oh=0, ss=200, age=0, f=155, pf=150, bo=(30, D(2026,12,9), "Critical"), po=("4500102", 500, D(2026,12,28), D(2026,12,16), "Expedite accepted - partial early ship", "In transit", 200), wo=None, s="Stockout + backorder; supplier expedite partially helps (still critical)"),
    "SH-103": dict(oh=330, ss=300, age=52, f=70, pf=70, bo=None, po=("4500103", 300, D(2026,12,21), D(2026,12,21), "", "In transit", 300), wo=None, s="Safety stock risk continues"),
    "SH-201": dict(oh=180, ss=150, age=57, f=82, pf=80, bo=None, po=("4500201", 400, D(2026,12,14), D(2027,1,18), "Raw material shortage - slipped again", "Delayed", 0), wo=None, s="Late PO worsens (slipped another week)"),
    "SH-202": dict(oh=95, ss=100, age=3, f=60, pf=60, bo=None, po=None, wo=("WO-88202", 120, 120, D(2026,12,9)), s="Backorder cleared, but NO new supply scheduled -> stockout in ~11 days"),
    "SH-301": dict(oh=650, ss=150, age=62, f=135, pf=90, bo=None, po=("4500301", 300, D(2026,12,28), D(2026,12,28), "", "Not shipped", 0), wo=None, s="NEW forecast spike (+50%) -> higher demand also drops it below reorder point"),
    "SH-302": dict(oh=810, ss=150, age=47, f=145, pf=140, bo=None, po=("4500302", 400, D(2027,1,4), D(2027,1,4), "", "Not shipped", 0), wo=None, s="Spike stabilized (no flag)"),
    "SH-303": dict(oh=430, ss=120, age=5, f=60, pf=60, bo=None, po=None, wo=None, s="PO received, no new order placed -> inventory position below reorder point (reorder now)"),
    "SH-304": dict(oh=260, ss=80, age=37, f=40, pf=40, bo=None, po=("4500304", 150, D(2026,12,28), D(2026,12,28), "", "Not shipped", 0), wo=None, s="Data fixed (lead time added) -> now normal"),
    "SH-401": dict(oh=590, ss=200, age=72, f=110, pf=110, bo=None, po=("4500401", 400, D(2026,12,21), "TBD", "Supplier did not confirm date", "Not shipped", 0), wo=None, s="Bad data: supplier confirmed date = 'TBD'"),
    "SH-402": dict(oh=400, ss=120, age=47, f=70, pf=70, bo=None, po=("4500402", 200, D(2026,12,28), D(2026,12,28), "", "Not shipped", 0), wo=None, s="Duplicate fixed -> normal"),
    "SH-501": dict(oh=1275, ss=60, age=417, f=25, pf=25, bo=None, po=None, wo=None, s="Excess / slow-moving persists"),
    "SH-601": dict(oh=90, ss=20, age=97, f=10, pf=10, bo=None, po=("4500601", 50, D(2027,1,18), D(2027,1,18), "", "Not shipped", 0), wo=None, s="Negative on-hand corrected -> normal"),
    "SH-701": dict(oh=1200, ss=250, age=2, f=200, pf=200, bo=None, po=None, wo=("WO-88701", 600, 600, D(2026,12,10)), s="Normal supply"),
    "SH-702": dict(oh=190, ss=250, age=19, f=165, pf=150, bo=None, po=None, wo=("WO-88702", 400, 150, D(2026,12,18)), s="Work order slipped to 12/18 -> now stockout risk (worsened)"),
}
STD_COST = {  # fictional standard cost per unit (USD)
    "SH-101": 4200, "SH-102": 4200, "SH-103": 900, "SH-201": 4800, "SH-202": 4800,
    "SH-301": 6500, "SH-302": 6500, "SH-303": 6500, "SH-304": 1500, "SH-401": 2800,
    "SH-402": 2800, "SH-501": 6000, "SH-601": 9500, "SH-701": 350, "SH-702": 600,
}
W3 = {  # Dec 14: the planner approved the agent's recommendations last week and the emails went out
    "SH-101": dict(oh=680, ss=300, age=74, f=118, pf=118, bo=None, po=("4500101", 400, D(2026,12,21), D(2026,12,21), "", "In transit", 400), wo=None, s="Normal supply"),
    "SH-102": dict(oh=700, ss=200, age=5, f=155, pf=155, bo=None, po=("4500152", 1000, D(2026,12,28), D(2026,12,28), "", "Not shipped", 0), wo=None, s="RESOLVED: supplier expedited PO 4500102, backorder filled, new PO for suggested qty placed"),
    "SH-103": dict(oh=560, ss=300, age=3, f=70, pf=70, bo=None, po=("4500153", 300, D(2027,1,4), D(2027,1,4), "", "Not shipped", 0), wo=None, s="RESOLVED: receipt pulled in to Dec 11, next PO placed"),
    "SH-201": dict(oh=500, ss=150, age=3, f=82, pf=82, bo=None, po=("4500251", 650, D(2027,1,11), D(2027,1,11), "", "Not shipped", 0), wo=None, s="RESOLVED: supplier air-freighted PO 4500201 (arrived Dec 11), new PO placed"),
    "SH-202": dict(oh=520, ss=100, age=2, f=60, pf=60, bo=None, po=None, wo=None, s="RESOLVED: work order for suggested qty released and completed Dec 12"),
    "SH-301": dict(oh=520, ss=150, age=69, f=95, pf=135, bo=None, po=("4500301", 300, D(2026,12,28), D(2026,12,28), "", "Not shipped", 0), wo=None, s="RESOLVED: commercial team confirmed spike was a one-time order; forecast back to normal"),
    "SH-302": dict(oh=665, ss=150, age=54, f=140, pf=145, bo=None, po=("4500302", 400, D(2027,1,4), D(2027,1,4), "", "Not shipped", 0), wo=None, s="Normal supply"),
    "SH-303": dict(oh=370, ss=120, age=12, f=60, pf=60, bo=None, po=("4500353", 300, D(2026,12,28), D(2026,12,28), "", "Not shipped", 0), wo=None, s="RESOLVED: reorder placed after reorder-point alert"),
    "SH-304": dict(oh=220, ss=80, age=44, f=40, pf=40, bo=None, po=("4500304", 150, D(2026,12,28), D(2026,12,28), "", "Not shipped", 0), wo=None, s="Normal supply"),
    "SH-401": dict(oh=480, ss=200, age=79, f=110, pf=110, bo=None, po=("4500401", 400, D(2026,12,21), D(2026,12,21), "", "Shipped", 400), wo=None, s="RESOLVED: supplier confirmed the 'TBD' date (Dec 21)"),
    "SH-402": dict(oh=330, ss=120, age=54, f=70, pf=70, bo=None, po=("4500402", 200, D(2026,12,28), D(2026,12,28), "", "Not shipped", 0), wo=None, s="Normal supply"),
    "SH-501": dict(oh=1250, ss=60, age=424, f=25, pf=25, bo=None, po=None, wo=None, s="Excess / slow-moving: disposition review in progress (takes longer than a week)"),
    "SH-601": dict(oh=80, ss=20, age=104, f=10, pf=10, bo=None, po=("4500601", 50, D(2027,1,18), D(2027,1,18), "", "Not shipped", 0), wo=None, s="Normal supply"),
    "SH-701": dict(oh=1000, ss=250, age=9, f=200, pf=200, bo=None, po=None, wo=("WO-88711", 600, 0, D(2026,12,22)), s="Normal supply (covered by work order)"),
    "SH-702": dict(oh=480, ss=250, age=2, f=160, pf=165, bo=None, po=None, wo=("WO-88712", 400, 0, D(2026,12,23)), s="RESOLVED: work order accelerated to Dec 12, next work order scheduled"),
}
WEEKS = {"week_01": (D(2026, 11, 30), W1), "week_02": (D(2026, 12, 7), W2), "week_03": (D(2026, 12, 14), W3)}
LEAD_FIX_WEEK2 = {"SH-304": 35}

def erp_date(d):  # SAP-style YYYYMMDD text
    return d.strftime("%Y%m%d") if isinstance(d, date) else d
def fc_date(d):   # MM/DD/YYYY text
    return d.strftime("%m/%d/%Y")
def messy_date(d, i):  # mixed formats in mfg/supplier export
    if not isinstance(d, date):
        return d
    return [d, d.strftime("%d-%b-%Y"), d.strftime("%Y/%m/%d")][i % 3]
def mfg_item(sku, i):  # inconsistent item numbers
    return [sku.lower(), sku.replace("-", ""), sku + " "][i % 3]

key_rows = []
for wk, (asof, S) in WEEKS.items():
    inc = f"{ROOT}/data/incoming/{wk}"
    os.makedirs(inc, exist_ok=True)

    # ---------- A. ERP export ----------
    inv, pos, mm = [], [], []
    for i, m in enumerate(MASTER):
        sku, desc, fam, site, moq, lot, appr, lead, sup, uom = m
        s = S[sku]
        if wk != "week_01" and sku in LEAD_FIX_WEEK2:
            lead = LEAD_FIX_WEEK2[sku]
        inv.append({"MATNR": sku, "WERKS": site, "LABST": s["oh"], "EISBE": s["ss"], "MEINS": uom,
                    "LAST_COUNT_DT": erp_date(asof - timedelta(days=3)), "INV_AGE_DAYS": s["age"]})
        if wk == "week_01" and sku == "SH-402":  # duplicate record
            inv.append({"MATNR": sku, "WERKS": site, "LABST": 410, "EISBE": s["ss"], "MEINS": uom,
                        "LAST_COUNT_DT": erp_date(asof - timedelta(days=10)), "INV_AGE_DAYS": s["age"]})
        if s["po"]:
            po, qty, edate, _, _, _, _ = s["po"]
            pos.append({"EBELN": po, "MATNR": sku, "LIFNR": sup, "MENGE": qty, "EINDT": erp_date(edate),
                        "PO_STATUS": "Open", "PLIFZ": lead})
        mm.append({"MATNR": sku, "MAKTX": desc, "PROD_FAMILY": fam, "DISPO": "P27 - Production Planner II",
                   "BSTMI": moq, "BSTRF": lot, "APPROVED_SRC": appr, "STPRS": STD_COST[sku], "PLIFZ": lead})
    with pd.ExcelWriter(f"{inc}/erp_inventory_export.xlsx") as xw:
        pd.DataFrame(inv).to_excel(xw, "Inventory Snapshot", index=False)
        pd.DataFrame(pos).to_excel(xw, "Open Purchase Orders", index=False)
        pd.DataFrame(mm).to_excel(xw, "Material Master", index=False)

    # ---------- B. Demand forecast export ----------
    fc, bo, hist = [], [], []
    for sku, desc, fam, site, *_ in MASTER:
        s = S[sku]
        loc = SITES[site][0]
        code = sku.replace("-", "")  # SKU Code format differs: SH101
        fc.append({"SKU Code": code, "Location": loc, "Week Start": fc_date(asof),
                   "Forecast Qty": s["f"], "Prior Week Forecast Qty": s["pf"]})
        if s["bo"]:
            q, need, pr = s["bo"]
            bo.append({"SKU Code": code, "Location": loc, "Backorder Qty": q,
                       "Customer Need Date": fc_date(need), "Priority": pr})
        for k in range(8, 0, -1):
            base = s["pf"]
            hist.append({"SKU Code": code, "Location": loc, "Week Start": fc_date(asof - timedelta(weeks=k)),
                         "Actual Demand Qty": max(0, round(base * random.uniform(0.70, 1.30)))})
    with pd.ExcelWriter(f"{inc}/demand_forecast_export.xlsx") as xw:
        pd.DataFrame(fc).to_excel(xw, "Weekly Forecast", index=False)
        pd.DataFrame(bo, columns=["SKU Code", "Location", "Backorder Qty", "Customer Need Date", "Priority"]).to_excel(xw, "Backorder Report", index=False)
        pd.DataFrame(hist).to_excel(xw, "Demand History", index=False)

    # ---------- C. Manufacturing + supplier export ----------
    wos, conf, ship = [], [], []
    for i, (sku, desc, fam, site, *rest) in enumerate(MASTER):
        s = S[sku]
        sup = rest[4]
        sc = SITES[site][1]
        if s["wo"]:
            wo, rel, comp, pdate = s["wo"]
            wos.append({"Item Number": mfg_item(sku, i), "Site Code": sc, "Work Order": wo,
                        "Planned Completion Date": messy_date(pdate, i), "Released Qty": rel,
                        "Completed Qty": comp, "Work Order Status": "Complete" if comp >= rel else "In Process"})
        if s["po"]:
            po, qty, _, latest, reason, sstat, intransit = s["po"]
            conf.append({"Supplier ID": sup, "Item Number": mfg_item(sku, i), "PO Number": po,
                         "Latest Confirmed Date": messy_date(latest, i), "Confirmed Qty": qty, "Delay Reason": reason})
            ship.append({"PO Number": po, "Item Number": mfg_item(sku, i), "Shipment Status": sstat,
                         "In Transit Qty": intransit,
                         "Estimated Arrival Date": messy_date(latest, i) if sstat != "Not shipped" else ""})
    with pd.ExcelWriter(f"{inc}/manufacturing_supplier_export.xlsx") as xw:
        pd.DataFrame(wos).to_excel(xw, "Work Order Status", index=False)
        pd.DataFrame(conf).to_excel(xw, "Supplier Confirmations", index=False)
        pd.DataFrame(ship).to_excel(xw, "Shipment Status", index=False)

    for sku, *_ in MASTER:
        key_rows.append({"week": wk, "sku": sku, "intended_scenario": S[sku]["s"]})

# ---------- reference ----------
ref = f"{ROOT}/data/reference"
os.makedirs(ref, exist_ok=True)
os.makedirs(f"{ROOT}/data/processed", exist_ok=True)
os.makedirs(f"{ROOT}/outputs", exist_ok=True)
os.makedirs(f"{ROOT}/src", exist_ok=True)
os.makedirs(f"{ROOT}/tests", exist_ok=True)

dd = [
    ("sku", "MATNR (ERP)", "SKU Code (forecast, no dash)", "Item Number (mfg; lowercase/no dash/trailing space)", "Normalize to UPPER, 'SH-###'"),
    ("site", "WERKS 1010/1020", "Location 'Menlo Park, CA'/'Plymouth, MN'", "Site Code MP-01/PLY-02", "Map via site table"),
    ("on_hand_qty", "LABST", "", "", "Must be >= 0"),
    ("safety_stock_qty", "EISBE", "", "", ""),
    ("inventory_age_days", "INV_AGE_DAYS", "", "", ""),
    ("weekly_forecast_qty", "", "Forecast Qty", "", ""),
    ("prior_week_forecast_qty", "", "Prior Week Forecast Qty", "", ""),
    ("backorder_qty / customer_need_date", "", "Backorder Report (MM/DD/YYYY)", "", ""),
    ("open_po_qty", "MENGE", "", "Confirmed Qty", ""),
    ("confirmed_receipt_date", "EINDT (YYYYMMDD, may be stale)", "", "Latest Confirmed Date (mixed formats) - USE THIS when present", "Supplier date overrides ERP"),
    ("lead_time_days", "PLIFZ", "", "", "Required; blank = data-quality block"),
    ("unit_cost", "STPRS (standard cost, fictional)", "", "", "Used for EOQ holding cost and ABC"),
    ("work_order_open_qty", "", "", "Released Qty - Completed Qty", ""),
    ("planned_completion_date", "", "", "Planned Completion Date (mixed formats)", ""),
]
sites = [{"WERKS": k, "Location": v[0], "Site Code": v[1]} for k, v in SITES.items()]
sups = [{"Supplier ID": k, "Supplier Name": v} for k, v in SUPPLIERS.items()]
with pd.ExcelWriter(f"{ref}/data_dictionary.xlsx") as xw:
    pd.DataFrame(dd, columns=["standard_field", "ERP export", "Forecast export", "Mfg/supplier export", "Rule"]).to_excel(xw, "Field Map", index=False)
    pd.DataFrame(sites).to_excel(xw, "Site Map", index=False)
    pd.DataFrame(sups).to_excel(xw, "Suppliers", index=False)

rules = {
    "excess_coverage_days": 180, "aging_threshold_days": 365, "forecast_spike_pct": 0.25,
    "stale_source_days": 7, "ordering_cost_per_po": 150, "holding_cost_pct": 0.20,
    "service_level": 0.95, "z": 1.65, "working_days_per_year": 250, "priority_order": ["Critical", "High", "Medium", "Monitor"],
    "formulas": {
        "inventory_position": "on_hand + confirmed_open_po + open_work_order - backorder",
        "days_of_supply": "on_hand / (weekly_forecast / 7)",
        "projected_inventory_at_receipt": "on_hand - demand_until_receipt",
        "suggested_qty": "max(0, safety_stock + demand_during_lead_time - projected_inventory_at_receipt), round up to lot size",
    },
}
with open(f"{ref}/planning_rules.json", "w") as f:
    json.dump(rules, f, indent=2)

pd.DataFrame(key_rows).to_excel(f"{ROOT}/tests/answer_key_scenarios.xlsx", index=False)
print("done")
