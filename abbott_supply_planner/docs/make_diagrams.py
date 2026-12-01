import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = "/home/claude/abbott_supply_planner/docs"
C = {  # fill, edge
    "input": ("#DCEBFB", "#1F4E79"), "code": ("#E9E3FB", "#5B3FA6"), "ai": ("#D7F2EE", "#0F766E"),
    "human": ("#FDEFC7", "#B54708"), "output": ("#DDF5E3", "#027A48"), "guard": ("#FEE4E2", "#B42318"),
}


def box(ax, x, y, w, h, text, kind, size=10, bold=False):
    f, e = C[kind]
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12", fc=f, ec=e, lw=1.8))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size, color="#101828",
            fontweight="bold" if bold else "normal", wrap=True)


def arrow(ax, x1, y1, x2, y2, label=None, color="#475467"):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=14, lw=1.6, color=color))
    if label:
        ax.text((x1 + x2) / 2 + 0.08, (y1 + y2) / 2, label, fontsize=8, color=color, va="center", style="italic")


# ===================== 1. Architecture diagram =====================
fig, ax = plt.subplots(figsize=(13, 8.2))
ax.set_xlim(0, 13); ax.set_ylim(0, 8.2); ax.axis("off")
ax.text(6.5, 7.9, "Supply Planner Exception Agent: Architecture", ha="center", fontsize=16, fontweight="bold", color="#101828")

# inputs
srcs = [("ERP / MRP export\non-hand, safety stock,\nPOs, lead times, cost", 0.3), ("Demand-planning export\nforecast, backorders,\n8-wk demand history", 3.4),
        ("Manufacturing + supplier\nwork orders, confirmed\nPO dates, shipments", 6.5)]
for t, x in srcs:
    box(ax, x, 6.45, 2.8, 1.05, t, "input", 9)
ax.text(9.55, 6.95, "INPUTS: 3 Google Sheets per week\n(synthetic; each system uses its\nown SKU, site and date formats)", fontsize=9, va="center", color="#1F4E79")
for _, x in srcs:
    arrow(ax, x + 1.4, 6.45, 4.8, 5.85)

box(ax, 3.2, 5.05, 3.2, 0.8, "1. Standardize\nrename fields ·\nfix SKU / site / date formats", "code", 9)
box(ax, 6.9, 5.0, 3.9, 0.9, "GUARDRAIL: Validate\nduplicates · negatives · missing · bad dates\n→ BLOCK the SKU, no recommendation", "guard", 8.5)
arrow(ax, 6.4, 5.45, 6.9, 5.45)
box(ax, 3.2, 3.9, 3.2, 0.8, "2. Planning Data Hub\none clean row per SKU + site", "code", 9)
arrow(ax, 4.8, 5.05, 4.8, 4.7)
box(ax, 3.2, 2.55, 3.2, 1.0, "3. Exception rules + course formulas\n(Python, deterministic)\nstockout · late PO · backorder · ROP\nsafety stock · spike · excess · EOQ · ABC", "code", 8.5)
arrow(ax, 4.8, 3.9, 4.8, 3.55)

# outputs
box(ax, 0.2, 0.95, 2.6, 1.0, "Streamlit dashboard\n+ Colab notebook\nKPIs · timeline · evidence", "output", 9)
arrow(ax, 3.6, 2.55, 1.6, 1.95, "evidence")
box(ax, 3.4, 0.95, 2.8, 1.0, "Exception report\n(facts only: no raw data,\nnothing to calculate)", "output", 9)
arrow(ax, 4.8, 2.55, 4.8, 1.95)
box(ax, 6.9, 0.95, 2.9, 1.0, "Custom GPT (ChatGPT Edu)\ninstructions + knowledge file\nexplains · recommends · drafts", "ai", 9)
arrow(ax, 6.2, 1.45, 6.9, 1.45, "")
box(ax, 10.3, 2.55, 2.5, 1.0, "HUMAN planner decides\nApprove · Edit · Reject ·\nNeeds investigation", "human", 9, True)
arrow(ax, 9.8, 1.7, 10.9, 2.55, "")
arrow(ax, 2.8, 1.9, 10.3, 2.95, "", "#B54708")
box(ax, 10.3, 0.95, 2.5, 1.0, "Draft supplier / internal\nemail → HUMAN sends\nmanually + decision log", "human", 9)
arrow(ax, 11.55, 2.55, 11.55, 1.95)
box(ax, 6.75, 2.55, 3.35, 1.0, "GUARDRAILS on the agent\nnever orders, sends, or changes plans\nno invented numbers · Data issue = no email\ndrafts marked 'planner review required'", "guard", 8)
arrow(ax, 8.4, 2.55, 8.4, 1.95, "", "#B42318")

# key
kx, ky = 0.25, 3.0
ax.text(kx, ky + 1.35, "Color key", fontsize=10, fontweight="bold")
for i, (k, lab) in enumerate([("input", "Input data"), ("code", "Code (math, deterministic)"), ("ai", "AI agent (language only)"),
                              ("guard", "Guardrail"), ("human", "Human in the loop"), ("output", "Output")]):
    f, e = C[k]
    ax.add_patch(FancyBboxPatch((kx, ky + 1.05 - i * 0.24), 0.28, 0.17, boxstyle="round,pad=0.01", fc=f, ec=e))
    ax.text(kx + 0.38, ky + 1.13 - i * 0.24, lab, fontsize=8.5, va="center")
plt.savefig(f"{OUT}/architecture_diagram.png", dpi=200, bbox_inches="tight", facecolor="white")
plt.close()

# ===================== 2. Current state tagged =====================
TAG = {"Read": "#2E6FBA", "Look up": "#0F8C83", "Do": "#6B4BC4", "Judge": "#C47A06", "Control": "#C2410C"}
steps = [
    ("Start daily / weekly planning cycle", "Control", "Agent: scheduled run"),
    ("Pull data from ERP/MRP, forecast, manufacturing, supplier systems", "Read", "Agent"),
    ("Combine reports; reconcile SKU, location, PO, forecast data", "Do", "Agent"),
    ("Review and update material master data", "Look up", "Agent flags · Human updates"),
    ("Review on-hand, safety stock, forecast, backorders, open POs", "Look up", "Agent"),
    ("Does the plan show shortage, late supply, or excess?", "Judge", "Agent flags (rules)"),
    ("Shortage: determine urgency and root cause", "Judge", "Agent drafts · Human confirms"),
    ("Decide: expedite PO, reschedule, allocate, escalate", "Judge", "HUMAN"),
    ("Excess: review demand, inventory age, future need", "Look up", "Agent"),
    ("Decide: reduce/hold orders, rebalance, disposition", "Judge", "HUMAN"),
    ("Contact supplier, manufacturing, distribution, quality", "Do", "Agent drafts · HUMAN sends"),
    ("Update ERP plan, document decision, track resolution", "Control", "HUMAN (decision log)"),
    ("Monthly S&OP: review demand, capacity, inventory, build plan", "Judge", "HUMAN"),
    ("Communicate FG / subassembly quantity and mix to manufacturing", "Do", "HUMAN"),
]
fig, ax = plt.subplots(figsize=(13, 8.6))
ax.set_xlim(0, 13); ax.set_ylim(0, len(steps) + 2.6); ax.axis("off")
top = len(steps) + 1.9
ax.text(6.5, top + 0.35, "Current-State Process: Step Tags and Future Owner", ha="center", fontsize=16, fontweight="bold")
ax.text(0.2, top - 0.45, "#", fontweight="bold"); ax.text(0.6, top - 0.45, "Current manual step (from our flowchart)", fontweight="bold")
ax.text(8.0, top - 0.45, "Tag", fontweight="bold"); ax.text(9.6, top - 0.45, "Future state: who does it", fontweight="bold")
for i, (s, tag, who) in enumerate(steps):
    y = top - 1.25 - i
    ax.add_patch(FancyBboxPatch((0.1, y - 0.36), 12.8, 0.72, boxstyle="round,pad=0.01,rounding_size=0.08",
                                fc="#F9FAFB" if i % 2 else "#FFFFFF", ec="#EAECF0"))
    ax.text(0.25, y, str(i + 1), va="center", fontsize=10)
    ax.text(0.6, y, s, va="center", fontsize=10)
    ax.add_patch(FancyBboxPatch((7.9, y - 0.24), 1.3, 0.48, boxstyle="round,pad=0.01,rounding_size=0.15", fc=TAG[tag], ec=TAG[tag]))
    ax.text(8.55, y, tag, va="center", ha="center", fontsize=9.5, color="white", fontweight="bold")
    human = "HUMAN" in who
    ax.text(9.6, y, who, va="center", fontsize=9.5, color="#B54708" if human else "#0F766E", fontweight="bold" if human else "normal")
ax.text(0.2, 0.15, "Tag key:", fontsize=9.5, fontweight="bold", va="center")
x = 1.1
for t, c in TAG.items():
    ax.add_patch(FancyBboxPatch((x, 0.0), 0.95, 0.3, boxstyle="round,pad=0.01,rounding_size=0.1", fc=c, ec=c))
    ax.text(x + 0.475, 0.15, t, ha="center", va="center", fontsize=8.5, color="white", fontweight="bold")
    x += 1.1
ax.text(6.8, 0.15, "Teal = agent automates   ·   Orange = human keeps (judgment, sending, sign-off)", fontsize=9.5, va="center")
plt.savefig(f"{OUT}/current_state_tagged.png", dpi=200, bbox_inches="tight", facecolor="white")
plt.close()
print("diagrams done")
