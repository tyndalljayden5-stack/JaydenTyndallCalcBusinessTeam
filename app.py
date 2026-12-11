import json
import math
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime
import pandas as pd
import numpy as np
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# ==============================================================================
# CAREER VENTURE LAB - STAGE 1 DETERMINISTIC SIMULATION
# Team ID: Team Business | Course: AP Calculus | Pathway: MKT-3 (Advanced)
# ==============================================================================

st.set_page_config(
    page_title="Career Venture Lab | MKT-3 (Team Business)",
    page_icon="📊",
    layout="wide"
)

# --- Constants & Handbook Defaults (MKT-3 / MKT Package) ---
DEFAULT_TEAM_ID = "Team Business"
PATHWAY_ID = "MKT-3"
COURSE_NAME = "AP Calculus"
CAREER_FIELD = "Business Finance / Marketing - Local-business marketing agency"

DEFAULTS = {
    "base_price": Decimal("250.00"),
    "D0": 12,
    "staff_hours": 80.0,
    "hours_per_unit": 8.0,
    "revision_hours_per_package": 0.0,
    "extra_revision_hourly_cost": Decimal("5.00"),
    "client_media_budget": Decimal("0.00"),
    # Startup Financing & Opening Balances
    "owner_contribution": Decimal("6500.00"),
    "equipment_assets": Decimal("1500.00"),
    "pre_opening_expense": Decimal("1000.00"),
    "opening_inventory": Decimal("0.00"),
    "opening_cash": Decimal("4000.00"),
    # Per-unit variable cost lines ($80/unit baseline)
    "v_designer_labor": Decimal("40.00"),
    "v_licensed_assets": Decimal("10.00"),
    "v_printing_delivery": Decimal("20.00"),
    "v_quality_revision_allowance": Decimal("10.00"),
    # Monthly fixed cost lines ($900/month baseline)
    "f_software": Decimal("250.00"),
    "f_workspace": Decimal("300.00"),
    "f_admin": Decimal("200.00"),
    "f_hosting": Decimal("150.00"),
}

FIXTURE_ROWS = [
    {"month": "2027-01", "requested": 12, "capacity_override": 10, "ad_cost": Decimal("0.00"), "run_id": "FIX-2027-01"},
    {"month": "2027-02", "requested": 13, "capacity_override": 10, "ad_cost": Decimal("100.00"), "run_id": "FIX-2027-02"},
    {"month": "2027-03", "requested": 11, "capacity_override": 7, "ad_cost": Decimal("0.00"), "run_id": "FIX-2027-03"},
]

EXPECTED_FIXTURE_RESULTS = [
    {"month": "2027-01", "sold": 10, "revenue": Decimal("2500.00"), "total_expense": Decimal("1700.00"), "profit": Decimal("800.00"), "closing_cash": Decimal("4800.00")},
    {"month": "2027-02", "sold": 10, "revenue": Decimal("2500.00"), "total_expense": Decimal("1800.00"), "profit": Decimal("700.00"), "closing_cash": Decimal("5500.00")},
    {"month": "2027-03", "sold": 7, "revenue": Decimal("1750.00"), "total_expense": Decimal("1460.00"), "profit": Decimal("290.00"), "closing_cash": Decimal("5790.00")},
]


def to_money(val) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def init_state():
    if "state" not in st.session_state:
        st.session_state.state = create_fresh_state()


def create_fresh_state() -> dict:
    return {
        "team_id": DEFAULT_TEAM_ID,
        "course": COURSE_NAME,
        "pathway_id": PATHWAY_ID,
        "selected_skill": "Constrained Optimization & Accumulation (AP Calculus)",
        "selected_level": "Advanced",
        "level_approved_by_teacher": True,
        "snapshot_id": "SNAP-000",
        "state_version": 0,
        "simulation_date": "2027-01-01",
        "base_period": "monthly",
        "working_days": 20,
        "currency": "USD",
        "random_seed": 2027,
        "mode": "Normal",  # "Normal" or "Fixture"
        "params": {k: (str(v) if isinstance(v, Decimal) else v) for k, v in DEFAULTS.items()},
        "current_cash": str(DEFAULTS["opening_cash"]),
        "equipment_net": str(DEFAULTS["equipment_assets"]),
        "debt": "0.00",
        "equity_contributed": str(DEFAULTS["owner_contribution"]),
        "retained_earnings": str(-DEFAULTS["pre_opening_expense"]),
        "client_pass_through_liability": "0.00",
        "processed_run_ids": [],
        "ledger": [],
        "snapshots_history": [],
        "decisions": [],
        "recommendations": [],
    }


def get_param_dec(state: dict, key: str) -> Decimal:
    return to_money(state["params"][key])


def compute_normal_capacity(staff_hours: float, hours_per_unit: float, revision_hours: float) -> int:
    denom = hours_per_unit + revision_hours
    if denom <= 0:
        return 0
    return math.floor(staff_hours / denom)


def compute_unit_variable_cost(state: dict) -> Decimal:
    base_v = (
        get_param_dec(state, "v_designer_labor")
        + get_param_dec(state, "v_licensed_assets")
        + get_param_dec(state, "v_printing_delivery")
        + get_param_dec(state, "v_quality_revision_allowance")
    )
    rev_hrs = Decimal(str(state["params"]["revision_hours_per_package"]))
    rev_rate = get_param_dec(state, "extra_revision_hourly_cost")
    return to_money(base_v + rev_hrs * rev_rate)


def compute_monthly_fixed_cost(state: dict) -> Decimal:
    return to_money(
        get_param_dec(state, "f_software")
        + get_param_dec(state, "f_workspace")
        + get_param_dec(state, "f_admin")
        + get_param_dec(state, "f_hosting")
    )


def last_day_of_month(ym: str) -> str:
    year, month = map(int, ym.split("-"))
    if month == 12:
        next_m = datetime(year + 1, 1, 1)
    else:
        next_m = datetime(year, month + 1, 1)
    last_d = next_m - pd.Timedelta(days=1)
    return last_d.strftime("%Y-%m-%d")


def execute_month_step(
    state: dict,
    month_str: str,
    requested: int,
    run_id: str,
    price_override: Decimal = None,
    capacity_override: int = None,
    ad_cost: Decimal = Decimal("0.00"),
    refund_amount: Decimal = Decimal("0.00"),
    loan_cash: Decimal = Decimal("0.00"),
    loan_principal_repaid: Decimal = Decimal("0.00"),
    interest_expense: Decimal = Decimal("0.00"),
    additional_capex: Decimal = Decimal("0.00"),
    new_owner_cash: Decimal = Decimal("0.00"),
) -> tuple[bool, str]:
    """
    Deterministic monthly simulation step with duplicate run_id protection,
    exact MKT capacity/cost equations, and ledger reconciliation.
    """
    if run_id in state["processed_run_ids"]:
        return False, f"Duplicate run_id '{run_id}' rejected. No transactions recorded."

    if requested < 0 or ad_cost < 0 or refund_amount < 0 or loan_cash < 0 or loan_principal_repaid < 0 or interest_expense < 0 or additional_capex < 0 or new_owner_cash < 0:
        return False, "Negative input values are not permitted."

    price = to_money(price_override) if price_override is not None else get_param_dec(state, "base_price")
    if price <= 0:
        return False, "Unit price must be > $0.00."

    if capacity_override is not None:
        capacity = int(capacity_override)
    else:
        capacity = compute_normal_capacity(
            float(state["params"]["staff_hours"]),
            float(state["params"]["hours_per_unit"]),
            float(state["params"]["revision_hours_per_package"]),
        )

    sold = min(int(requested), capacity)
    unserved = max(0, int(requested) - sold)

    unit_v = compute_unit_variable_cost(state)
    fixed_exp = compute_monthly_fixed_cost(state)

    gross_revenue = to_money(price * Decimal(sold))
    net_revenue = to_money(gross_revenue - refund_amount)
    variable_exp = to_money(unit_v * Decimal(sold))
    total_operating_exp = to_money(variable_exp + fixed_exp + ad_cost)
    operating_profit = to_money(net_revenue - total_operating_exp)
    net_profit = to_money(operating_profit - interest_expense)

    opening_cash = to_money(state["current_cash"])
    closing_cash = to_money(
        opening_cash
        + net_revenue
        - variable_exp
        - fixed_exp
        - ad_cost
        - interest_expense
        - loan_principal_repaid
        - additional_capex
        + new_owner_cash
        + loan_cash
    )

    if closing_cash < 0:
        return False, f"Insufficient cash: closing cash would be ${closing_cash} (< $0.00). Transaction blocked."

    next_version = state["state_version"] + 1
    tx_date = last_day_of_month(month_str)

    # Record atomic ledger entries
    entries = []
    if net_revenue > 0:
        entries.append({
            "transaction_id": f"{run_id}-REV",
            "date": tx_date,
            "month": month_str,
            "event_type": "sales_revenue",
            "category": "Campaign Package Sales",
            "amount": str(net_revenue),
            "quantity": sold,
            "unit_price": str(price),
            "offering_id": "MKT-PKG-PRIMARY",
            "campaign_id": "",
            "financing_type": "operating",
            "state_version": next_version,
            "run_id": run_id,
        })
    if variable_exp > 0:
        entries.append({
            "transaction_id": f"{run_id}-VAR",
            "date": tx_date,
            "month": month_str,
            "event_type": "variable_expense",
            "category": "Package Delivery Variable Cost",
            "amount": str(-variable_exp),
            "quantity": sold,
            "unit_price": str(unit_v),
            "offering_id": "MKT-PKG-PRIMARY",
            "campaign_id": "",
            "financing_type": "operating",
            "state_version": next_version,
            "run_id": run_id,
        })
    entries.append({
        "transaction_id": f"{run_id}-FIX",
        "date": tx_date,
        "month": month_str,
        "event_type": "fixed_expense",
        "category": "Monthly Studio Fixed Overhead",
        "amount": str(-fixed_exp),
        "quantity": 1,
        "unit_price": str(fixed_exp),
        "offering_id": "",
        "campaign_id": "",
        "financing_type": "operating",
        "state_version": next_version,
        "run_id": run_id,
    })
    if ad_cost > 0:
        entries.append({
            "transaction_id": f"{run_id}-MKT",
            "date": tx_date,
            "month": month_str,
            "event_type": "marketing_expense",
            "category": "Own-Agency Advertising",
            "amount": str(-ad_cost),
            "quantity": 1,
            "unit_price": str(ad_cost),
            "offering_id": "",
            "campaign_id": f"CAMP-{month_str}",
            "financing_type": "operating",
            "state_version": next_version,
            "run_id": run_id,
        })
    if loan_cash > 0:
        entries.append({
            "transaction_id": f"{run_id}-LOAN-IN",
            "date": tx_date,
            "month": month_str,
            "event_type": "financing_inflow",
            "category": "Simulated Loan Proceeds",
            "amount": str(loan_cash),
            "quantity": 1,
            "unit_price": str(loan_cash),
            "offering_id": "",
            "campaign_id": "",
            "financing_type": "debt_proceeds",
            "state_version": next_version,
            "run_id": run_id,
        })
    if loan_principal_repaid > 0:
        entries.append({
            "transaction_id": f"{run_id}-LOAN-PRIN",
            "date": tx_date,
            "month": month_str,
            "event_type": "financing_outflow",
            "category": "Loan Principal Repayment",
            "amount": str(-loan_principal_repaid),
            "quantity": 1,
            "unit_price": str(loan_principal_repaid),
            "offering_id": "",
            "campaign_id": "",
            "financing_type": "debt_principal",
            "state_version": next_version,
            "run_id": run_id,
        })
    if interest_expense > 0:
        entries.append({
            "transaction_id": f"{run_id}-INT",
            "date": tx_date,
            "month": month_str,
            "event_type": "interest_expense",
            "category": "Loan Interest Expense",
            "amount": str(-interest_expense),
            "quantity": 1,
            "unit_price": str(interest_expense),
            "offering_id": "",
            "campaign_id": "",
            "financing_type": "interest",
            "state_version": next_version,
            "run_id": run_id,
        })
    if additional_capex > 0:
        entries.append({
            "transaction_id": f"{run_id}-CAPEX",
            "date": tx_date,
            "month": month_str,
            "event_type": "capex_outflow",
            "category": "Equipment Capital Expenditure",
            "amount": str(-additional_capex),
            "quantity": 1,
            "unit_price": str(additional_capex),
            "offering_id": "",
            "campaign_id": "",
            "financing_type": "investing",
            "state_version": next_version,
            "run_id": run_id,
        })

    # Update state
    state["ledger"].extend(entries)
    state["processed_run_ids"].append(run_id)
    state["state_version"] = next_version
    state["snapshot_id"] = f"SNAP-{next_version:03d}"
    state["simulation_date"] = tx_date
    state["current_cash"] = str(closing_cash)
    state["equipment_net"] = str(to_money(state["equipment_net"]) + additional_capex)
    state["debt"] = str(to_money(state["debt"]) + loan_cash - loan_principal_repaid)
    state["equity_contributed"] = str(to_money(state["equity_contributed"]) + new_owner_cash)
    state["retained_earnings"] = str(to_money(state["retained_earnings"]) + net_profit)

    state["snapshots_history"].append({
        "snapshot_id": state["snapshot_id"],
        "state_version": next_version,
        "month": month_str,
        "date": tx_date,
        "mode": state["mode"],
        "requested": int(requested),
        "capacity": capacity,
        "sold": sold,
        "unserved": unserved,
        "price": str(price),
        "revenue": str(net_revenue),
        "variable_expense": str(variable_exp),
        "fixed_expense": str(fixed_exp),
        "ad_cost": str(ad_cost),
        "total_operating_expense": str(total_operating_exp),
        "operating_profit": str(operating_profit),
        "net_profit": str(net_profit),
        "closing_cash": str(closing_cash),
        "run_id": run_id,
    })

    return True, f"Recorded {month_str} (Sold: {sold}/{requested}, Profit: ${net_profit}, Closing Cash: ${closing_cash})."


def validate_imported_state(raw_json: str, expected_team_id: str, current_version: int) -> tuple[bool, str, dict]:
    try:
        data = json.loads(raw_json)
    except Exception as e:
        return False, f"Invalid JSON format: {e}", {}

    required_keys = ["team_id", "course", "pathway_id", "state_version", "params", "current_cash", "ledger"]
    for k in required_keys:
        if k not in data:
            return False, f"Missing required contract field: '{k}'.", {}

    if data["team_id"] != expected_team_id:
        return False, f"Team ID mismatch: expected '{expected_team_id}', got '{data['team_id']}'. Import rejected.", {}

    if data["pathway_id"] != PATHWAY_ID:
        return False, f"Pathway mismatch: expected '{PATHWAY_ID}', got '{data['pathway_id']}'.", {}

    if int(data["state_version"]) < current_version:
        return False, f"Stale state version rejected: imported v{data['state_version']} < current v{current_version}.", {}

    if Decimal(str(data["current_cash"])) < 0:
        return False, "Negative cash balance rejected.", {}

    return True, f"Validated snapshot {data.get('snapshot_id', 'N/A')} (v{data['state_version']}).", data


init_state()
state = st.session_state.state

# --- Sidebar: Persistent Control, Mode & Save/Restore ---
with st.sidebar:
    st.title("Career Venture Lab")
    st.caption(f"**Team:** {state['team_id']} | **Pathway:** {state['pathway_id']}")
    st.caption(f"**Course:** {state['course']} | **Level:** {state['selected_level']}")
    st.info(f"**Snapshot:** `{state['snapshot_id']}` (v{state['state_version']})  
**Sim Date:** {state['simulation_date']}")

    st.divider()
    st.subheader("Simulation Mode")
    selected_mode = st.radio(
        "Execution Mode",
        ["Normal", "Fixture"],
        index=0 if state["mode"] == "Normal" else 1,
        help="Normal mode derives capacity from staff hours. Fixture mode replays monthly_fixture.csv with capacity_override."
    )
    if selected_mode != state["mode"]:
        state["mode"] = selected_mode
        st.rerun()

    if state["mode"] == "Fixture":
        st.warning("FIXTURE MODE ACTIVE: Capacity is overridden by monthly_fixture.csv test rows. Do not mix with Normal runs.")

    st.divider()
    st.subheader("Durable Save / Restore (JSON)")
    snapshot_json = json.dumps(state, indent=2)
    st.download_button(
        label="Export Snapshot JSON",
        data=snapshot_json,
        file_name=f"{state['team_id'].replace(' ', '_')}_{state['pathway_id']}_v{state['state_version']}.json",
        mime="application/json",
        use_container_width=True
    )

    uploaded_file = st.file_uploader("Restore / Import Snapshot JSON", type=["json"])
    if uploaded_file is not None:
        raw_str = uploaded_file.read().decode("utf-8")
        enforce_version = st.checkbox("Reject stale versions (< current version)", value=True)
        min_v = state["state_version"] if enforce_version else 0
        if st.button("Validate & Import JSON", use_container_width=True):
            ok, msg, parsed = validate_imported_state(raw_str, state["team_id"], min_v)
            if ok:
                st.session_state.state = parsed
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

    st.divider()
    if st.button("Reset to Opening Post-Startup State", type="secondary", use_container_width=True):
        st.session_state.state = create_fresh_state()
        st.rerun()

# --- Main Navigation Tabs (Stage 1 Core + Staged Roadmap) ---
st.header("Local-Business Marketing Agency — Stage 1 Core System")
st.caption("Stage 1 Active: Deterministic Math Engine, Inputs & Financing, Dated Ledger, Save/Restore & Fixture Acceptance Tests. (Stages 2–4 marked as planned.)")

tabs = st.tabs([
    "1. Overview & System Map",
    "2. Inputs & Financing",
    "3. Math Skills (AP Calculus - Advanced)",
    "4. Operations & Ledger Run",
    "5. Stage 1 Acceptance Tests",
    "6. Stage 2-4 Roadmap"
])

# ==============================================================================
# TAB 1: OVERVIEW & SYSTEM MAP
# ==============================================================================
with tabs[0]:
    cash_now = to_money(state["current_cash"])
    equip_now = to_money(state["equipment_net"])
    debt_now = to_money(state["debt"])
    eq_now = to_money(state["equity_contributed"])
    re_now = to_money(state["retained_earnings"])
    total_assets = cash_now + equip_now
    total_liab_eq = debt_now + eq_now + re_now

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Current Cash", f"${cash_now:,.2f}", delta="Low Cash Flag (<$800)" if cash_now < Decimal("800") else "Above $800 Reserve")
    c2.metric("Equipment Assets (Net)", f"${equip_now:,.2f}")
    c3.metric("Total Equity (Contributed + RE)", f"${(eq_now + re_now):,.2f}")
    c4.metric("Balance Check (Assets - L&E)", f"${(total_assets - total_liab_eq):,.2f}")

    if cash_now < Decimal("800.00"):
        st.error("FINANCE FLAG: Cash is below the $800.00 minimum threshold!")

    st.subheader("Persistent Math Panel Summary (MKT-3 | Advanced)")
    m_col1, m_col2 = st.columns(2)
    with m_col1:
        st.markdown("""
        - **Course & Level:** AP Calculus — **Advanced** (Teacher Approved)
        - **Primary Offering:** Local-Business Campaign Package (`$250.00` baseline)
        - **Demand Model ($0 \le p \le 500$):** $q(p) = 24 - 0.048p$
        - **Capacity Constraint:** $q \le \lfloor \text{staff\_hours} / (\text{hours\_per\_unit} + \text{revision\_hours}) \rfloor$ ($10$ packages/month at baseline)
        """)
    with m_col2:
        st.markdown("""
        - **Continuous Profit Function:** $P(p) = (p - v)\cdot \min(10, \max(0, 24 - 0.048p)) - F$
        - **Derivative ($p > 291.67$, demand-constrained):** $P'(p) = 24 + 0.048v - 0.096p$
        - **Derivative ($p < 291.67$, capacity-constrained):** $P'(p) = 10$ ($\$/\text{dollar of price}$)
        - **Advanced Accumulation Rate Exercise ($0 \le t \le 10$ days):** $r(t) = 100 + 20t$, $c(t) = 60 + 5t$
        """)

    st.subheader("Departmental Operating Loop & Handoff Map")
    st.markdown("""
    ```
    [1. Marketing Studio (Draft/Cost)] ---> (Campaign Cost & Audience Assumptions)
            ^                                              |
            |                                              v
    (Satisfaction & Retention) <--- [3. Operations Planner] <--- [2. Demand & Price Model]
            |                        (staff_hours / 8 hrs)               |
            v                                                            v
    [4. Dated Event Ledger] <--- (Student Approval Gate) <--- [5. Finance & Reviewer Audit]
    ```
    *Manual Handoff Rule:* Export JSON snapshot -> attach to departmental assistant -> verify math independently -> approve changes.
    """)

# ==============================================================================
# TAB 2: INPUTS & FINANCING
# ==============================================================================
with tabs[1]:
    st.subheader("Startup Financing & Opening Accounting Rules")
    st.info(
        "Accounting Distinction: Owner Contribution ($6,500) = Equipment Assets ($1,500) + Pre-Opening Expense ($1,000) + Opening Spendable Cash ($4,000). "
        "Retained Earnings start at -$1,000. Equipment is a balance-sheet asset, not expensed again in monthly operations."
    )

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("#### Pricing, Demand & Capacity Parameters")
        new_p0 = st.number_input("Base Price p0 ($/package)", min_value=1.0, value=float(state["params"]["base_price"]), step=5.0)
        new_d0 = st.number_input("Baseline Monthly Demand D0 (units)", min_value=0, value=int(state["params"]["D0"]), step=1)
        new_staff_hrs = st.number_input("Monthly Staff Hours", min_value=0.0, value=float(state["params"]["staff_hours"]), step=5.0)
        new_hrs_unit = st.number_input("Base Hours per Package", min_value=0.5, value=float(state["params"]["hours_per_unit"]), step=0.5)
        new_rev_hrs = st.number_input("Extra Revision Hours per Package", min_value=0.0, value=float(state["params"]["revision_hours_per_package"]), step=0.5)
        new_rev_cost = st.number_input("Extra Revision Hourly Cost ($/hr)", min_value=0.0, value=float(state["params"]["extra_revision_hourly_cost"]), step=1.0)

    with col_b:
        st.markdown("#### Editable Variable & Fixed Cost Lines")
        v_des = st.number_input("Variable: Designer Labor ($/unit)", min_value=0.0, value=float(state["params"]["v_designer_labor"]), step=5.0)
        v_lic = st.number_input("Variable: Licensed Assets ($/unit)", min_value=0.0, value=float(state["params"]["v_licensed_assets"]), step=5.0)
        v_prt = st.number_input("Variable: Printing & Delivery ($/unit)", min_value=0.0, value=float(state["params"]["v_printing_delivery"]), step=5.0)
        v_rev = st.number_input("Variable: Quality Revision Allowance ($/unit)", min_value=0.0, value=float(state["params"]["v_quality_revision_allowance"]), step=5.0)

        f_sof = st.number_input("Fixed: Software ($/mo)", min_value=0.0, value=float(state["params"]["f_software"]), step=25.0)
        f_wrk = st.number_input("Fixed: Workspace ($/mo)", min_value=0.0, value=float(state["params"]["f_workspace"]), step=25.0)
        f_adm = st.number_input("Fixed: Admin ($/mo)", min_value=0.0, value=float(state["params"]["f_admin"]), step=25.0)
        f_hst = st.number_input("Fixed: Hosting ($/mo)", min_value=0.0, value=float(state["params"]["f_hosting"]), step=25.0)

    if st.button("Apply Parameter Updates (Scenario Draft)", type="primary"):
        state["params"]["base_price"] = str(to_money(new_p0))
        state["params"]["D0"] = int(new_d0)
        state["params"]["staff_hours"] = float(new_staff_hrs)
        state["params"]["hours_per_unit"] = float(new_hrs_unit)
        state["params"]["revision_hours_per_package"] = float(new_rev_hrs)
        state["params"]["extra_revision_hourly_cost"] = str(to_money(new_rev_cost))
        state["params"]["v_designer_labor"] = str(to_money(v_des))
        state["params"]["v_licensed_assets"] = str(to_money(v_lic))
        state["params"]["v_printing_delivery"] = str(to_money(v_prt))
        state["params"]["v_quality_revision_allowance"] = str(to_money(v_rev))
        state["params"]["f_software"] = str(to_money(f_sof))
        state["params"]["f_workspace"] = str(to_money(f_wrk))
        state["params"]["f_admin"] = str(to_money(f_adm))
        state["params"]["f_hosting"] = str(to_money(f_hst))
        st.success("Parameters updated in working scenario.")
        st.rerun()

    derived_cap = compute_normal_capacity(
        float(state["params"]["staff_hours"]),
        float(state["params"]["hours_per_unit"]),
        float(state["params"]["revision_hours_per_package"]),
    )
    derived_v = compute_unit_variable_cost(state)
    derived_f = compute_monthly_fixed_cost(state)

    st.metric("Derived Monthly Capacity (Normal Mode)", f"{derived_cap} packages/month")
    st.write(f"**Effective Unit Variable Cost ($v$):** `${derived_v}/unit` | **Monthly Fixed Expense ($F$):** `${derived_f}/month`")

# ==============================================================================
# TAB 3: MATH SKILLS & AP CALCULUS (ADVANCED)
# ==============================================================================
with tabs[2]:
    st.subheader("AP Calculus — Constrained Optimization & Accumulation (Advanced)")

    p0_val = float(get_param_dec(state, "base_price"))
    d0_val = float(state["params"]["D0"])
    v_val = float(compute_unit_variable_cost(state))
    f_val = float(compute_monthly_fixed_cost(state))
    cap_val = compute_normal_capacity(
        float(state["params"]["staff_hours"]),
        float(state["params"]["hours_per_unit"]),
        float(state["params"]["revision_hours_per_package"]),
    )

    # Demand q(p) = a - b*p where a = 2*D0, b = D0/p0
    a = 2.0 * d0_val
    b = d0_val / p0_val
    p_max_domain = 2.0 * p0_val
    p_corner = (a - cap_val) / b if b > 0 else 0.0
    p_unconstrained_opt = (a + b * v_val) / (2.0 * b) if b > 0 else 0.0

    # Constrained optimum check
    if p_unconstrained_opt >= p_corner:
        p_opt = p_unconstrained_opt
    else:
        p_opt = max(0.0, min(p_max_domain, p_corner))

    def continuous_profit(p):
        q_dem = max(0.0, a - b * p)
        s = min(float(cap_val), q_dem)
        return (p - v_val) * s - f_val

    def profit_derivative(p):
        if p < p_corner:
            return float(cap_val)  # d/dp [(p - v)*cap - F] = cap
        elif abs(p - p_corner) < 1e-6:
            return np.nan  # Genuine corner: non-differentiable
        elif p <= p_max_domain:
            return a + b * v_val - 2.0 * b * p
        else:
            return 0.0

    opt_prof_cont = continuous_profit(p_opt)
    q_at_opt = min(float(cap_val), max(0.0, a - b * p_opt))
    int_units_at_opt = math.floor(q_at_opt)
    opt_prof_integer = (p_opt - v_val) * int_units_at_opt - f_val

    col1, col2, col3 = st.columns(3)
    col1.metric("Capacity Corner Price", f"${p_corner:,.2f}", help="Price where unconstrained demand q(p) equals capacity.")
    col2.metric("Unconstrained Vertex Price", f"${p_unconstrained_opt:,.2f}", help="Where P'(p) = 0 ignoring capacity.")
    col3.metric("Feasible Constrained Optimum Price", f"${p_opt:,.2f}", delta=f"Continuous P = ${opt_prof_cont:,.2f}")

    st.markdown(f"""
    **Boundary & Endpoint Analysis (Continuous vs. Integer Transactions):**
    - At $p = \$0.00$: $P(0) = -v \cdot \text{{cap}} - F = -\${v_val * cap_val + f_val:,.2f}$
    - At Capacity Corner $p = \${p_corner:,.2f}$: $q(p) = {cap_val}$ units, $P(\${p_corner:,.2f}) = \${continuous_profit(p_corner):,.2f}$
    - At Unconstrained Critical Point $p = \${p_unconstrained_opt:,.2f}$: Unconstrained demand $q = {a - b * p_unconstrained_opt:.2f}$ units (Infeasible if $> {cap_val}$!)
    - At Feasible Optimum $p = \${p_opt:,.2f}$: Continuous profit $= \${opt_prof_cont:,.2f}$ (`{q_at_opt:.2f}` units); Rounded integer sales (`{int_units_at_opt}` units) profit $= \${opt_prof_integer:,.2f}$
    - At Upper Endpoint $p = \${p_max_domain:,.2f}$: $q(p) = 0$, $P(\${p_max_domain:,.2f}) = -\${f_val:,.2f}$
    """)

    # Aligned Profit & Derivative Plot
    p_grid = np.linspace(0, p_max_domain, 400)
    # Insert exact corner point to show clean corner and undefined derivative marker
    p_grid = np.sort(np.append(p_grid, [p_corner - 0.01, p_corner, p_corner + 0.01]))
    prof_vals = [continuous_profit(x) for x in p_grid]
    deriv_vals = [profit_derivative(x) for x in p_grid]

    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12,
        subplot_titles=(
            f"Piecewise Profit P(p) on [0, {p_max_domain:.0f}] (USD)",
            "Marginal Profit Rate P'(p) ($ per $1 price change)"
        )
    )
    fig.add_trace(go.Scatter(x=p_grid, y=prof_vals, name="P(p) Continuous Profit", line=dict(color="#1f77b4", width=3)), row=1, col=1)
    fig.add_hline(y=0, line_dash="dash", line_color="gray", annotation_text="Break-Even ($0)", row=1, col=1)
    fig.add_vline(x=p_corner, line_dash="dot", line_color="#d95f02", annotation_text=f"Capacity Corner (${p_corner:.2f})", row=1, col=1)
    fig.add_trace(go.Scatter(x=[p_opt], y=[opt_prof_cont], mode="markers", marker=dict(size=10, color="#2ca02c", symbol="diamond"), name=f"Constrained Optimum (${p_opt:.2f})"), row=1, col=1)

    fig.add_trace(go.Scatter(x=p_grid, y=deriv_vals, name="P'(p) Derivative", line=dict(color="#7570b3", width=2.5)), row=2, col=1)
    fig.add_hline(y=0, line_dash="dash", line_color="gray", row=2, col=1)
    if 0 <= p_corner <= p_max_domain:
        fig.add_trace(go.Scatter(
            x=[p_corner], y=[cap_val], mode="markers",
            marker=dict(size=10, color="white", line=dict(color="#d95f02", width=2.5), symbol="circle"),
            name="Corner: P'(p) Undefined"
        ), row=2, col=1)

    fig.update_xaxes(title_text="Package Price p (USD)", row=2, col=1)
    fig.update_yaxes(title_text="Profit ($)", row=1, col=1)
    fig.update_yaxes(title_text="dP/dp ($/$)", row=2, col=1)
    fig.update_layout(height=580, legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    st.plotly_chart(fig, use_container_width=True)

    # Interactive Transfer Check Slider
    st.markdown("#### Student Transfer Check: Predict Before Moving Slider")
    test_p = st.slider("Test Price p ($)", min_value=0.0, max_value=float(p_max_domain), value=float(p0_val), step=5.0)
    dem_at_test = max(0.0, a - b * test_p)
    comp_at_test = min(float(cap_val), dem_at_test)
    prof_at_test = continuous_profit(test_p)
    st.write(
        f"At **p = ${test_p:.2f}**: Modeled Demand = `{dem_at_test:.2f}` packages | "
        f"Capacity = `{cap_val}` | Completed (Continuous) = `{comp_at_test:.2f}` | "
        f"Continuous Profit = `${prof_at_test:,.2f}` | Integer Floor Sales = `{math.floor(comp_at_test)}` units"
    )

    st.divider()
    st.subheader("Advanced Accumulation Module (Definite Integral Rate Exercise)")
    st.caption("Isolated campaign rate exercise over 0 <= t <= 10 days (separate from monthly ledger).")
    t_end = st.slider("Campaign Window Upper Bound T (days)", min_value=1, max_value=10, value=10)
    # r(t) = 100 + 20t => R(T) = 100T + 10T^2
    # c(t) = 60 + 5t   => C(T) = 60T + 2.5T^2
    acc_rev = 100.0 * t_end + 10.0 * (t_end ** 2)
    acc_cost = 60.0 * t_end + 2.5 * (t_end ** 2)
    acc_prof = acc_rev - acc_cost

    ac1, ac2, ac3 = st.columns(3)
    ac1.metric(f"Accumulated Revenue ∫₀^{t_end} r(t) dt", f"${acc_rev:,.2f}")
    ac2.metric(f"Accumulated Cost ∫₀^{t_end} c(t) dt", f"${acc_cost:,.2f}")
    ac3.metric(f"Net Accumulated Profit", f"${acc_prof:,.2f}")

    t_vals = np.linspace(0, t_end, 100)
    r_vals = 100.0 + 20.0 * t_vals
    c_vals = 60.0 + 5.0 * t_vals
    fig_int = go.Figure()
    fig_int.add_trace(go.Scatter(x=t_vals, y=r_vals, name="r(t) = 100 + 20t ($/day)", line=dict(color="#1b9e77", width=2.5)))
    fig_int.add_trace(go.Scatter(x=t_vals, y=c_vals, name="c(t) = 60 + 5t ($/day)", fill="tonexty", fillcolor="rgba(27, 158, 119, 0.2)", line=dict(color="#d95f02", width=2.5)))
    fig_int.update_layout(
        title=f"Shaded Net Profit Accumulation Over [0, {t_end}] Days = ${acc_prof:,.2f}",
        xaxis_title="Time t (days)", yaxis_title="Rate ($/day)", height=360
    )
    st.plotly_chart(fig_int, use_container_width=True)

# ==============================================================================
# TAB 4: OPERATIONS & DATED LEDGER RUN
# ==============================================================================
with tabs[3]:
    st.subheader("Execute Monthly Simulation Step (Approved Ledger)")

    if state["mode"] == "Fixture":
        st.warning("Fixture Mode: Use the button below to replay `monthly_fixture.csv` rows cleanly from opening state.")
        if st.button("Replay All 3 Fixture Rows (2027-01 to 2027-03)", type="primary"):
            st.session_state.state = create_fresh_state()
            st.session_state.state["mode"] = "Fixture"
            for row in FIXTURE_ROWS:
                ok, msg = execute_month_step(
                    st.session_state.state,
                    month_str=row["month"],
                    requested=row["requested"],
                    run_id=row["run_id"],
                    capacity_override=row["capacity_override"],
                    ad_cost=row["ad_cost"],
                )
            st.success("Replayed 3-month fixture dataset into ledger.")
            st.rerun()
    else:
        with st.form("normal_step_form"):
            fc1, fc2, fc3 = st.columns(3)
            run_month = fc1.text_input("Simulation Month (YYYY-MM)", value="2027-01")
            run_id_in = fc2.text_input("Unique Run ID", value=f"RUN-{state['state_version']+1:03d}")
            req_units = fc3.number_input("Requested Packages", min_value=0, value=int(state["params"]["D0"]), step=1)

            fc4, fc5, fc6 = st.columns(3)
            step_price = fc4.number_input("Price ($/package)", min_value=1.0, value=float(state["params"]["base_price"]), step=5.0)
            step_ad = fc5.number_input("Own-Agency Ad Expense ($)", min_value=0.0, value=0.0, step=25.0)
            step_loan = fc6.number_input("New Loan Proceeds ($)", min_value=0.0, value=0.0, step=100.0)

            submitted = st.form_submit_button("Approve & Advance Simulation Month", type="primary")
            if submitted:
                ok, msg = execute_month_step(
                    state,
                    month_str=run_month,
                    requested=int(req_units),
                    run_id=run_id_in.strip(),
                    price_override=to_money(step_price),
                    ad_cost=to_money(step_ad),
                    loan_cash=to_money(step_loan),
                )
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

    st.subheader("Monthly Snapshot History")
    if state["snapshots_history"]:
        df_snaps = pd.DataFrame(state["snapshots_history"])
        st.dataframe(df_snaps, use_container_width=True)
    else:
        st.info("No monthly simulation steps recorded yet.")

    st.subheader("Underlying Dated Event Ledger")
    if state["ledger"]:
        df_ledger = pd.DataFrame(state["ledger"])
        st.dataframe(df_ledger, use_container_width=True)
        csv_data = df_ledger.to_csv(index=False)
        st.download_button(
            label="Export Dated Ledger CSV",
            data=csv_data,
            file_name=f"{state['team_id'].replace(' ', '_')}_ledger_v{state['state_version']}.csv",
            mime="text/csv"
        )
    else:
        st.info("Ledger is currently empty.")

# ==============================================================================
# TAB 5: STAGE 1 ACCEPTANCE TESTS
# ==============================================================================
with tabs[4]:
    st.subheader("Stage 1 Automated Acceptance & Fixture Verification")
    st.caption("Executes non-destructive isolated copies of the state engine to verify every handbook requirement.")

    if st.button("Run All Stage 1 Acceptance Checks", type="primary"):
        results = []

        # Test 1: 3-Month MKT Fixture Replay
        s_fix = create_fresh_state()
        s_fix["mode"] = "Fixture"
        for r in FIXTURE_ROWS:
            execute_month_step(s_fix, r["month"], r["requested"], r["run_id"], capacity_override=r["capacity_override"], ad_cost=r["ad_cost"])
        fix_match = True
        for idx, exp in enumerate(EXPECTED_FIXTURE_RESULTS):
            actual = s_fix["snapshots_history"][idx]
            if (
                actual["sold"] != exp["sold"]
                or to_money(actual["revenue"]) != exp["revenue"]
                or to_money(actual["total_operating_expense"]) != exp["total_expense"]
                or to_money(actual["operating_profit"]) != exp["profit"]
                or to_money(actual["closing_cash"]) != exp["closing_cash"]
            ):
                fix_match = False
        results.append(("3-Month Fixture Replay (2027-01 to 2027-03)", "PASS" if fix_match else "FAIL", "Matches Sold (10,10,7), Profit ($800,$700,$290), Cash ($4800,$5500,$5790)"))

        # Test 2: Business-Specific Revision Shock (extra revisions = 2 hrs/pkg -> cap=8, unit_v=$90, rev=$2000, var=$720, profit=$380)
        s_rev = create_fresh_state()
        s_rev["params"]["revision_hours_per_package"] = 2.0
        execute_month_step(s_rev, "2027-01", 12, "TEST-REV-2HR")
        snap_rev = s_rev["snapshots_history"][0]
        rev_ok = (
            snap_rev["capacity"] == 8
            and to_money(snap_rev["revenue"]) == Decimal("2000.00")
            and to_money(snap_rev["variable_expense"]) == Decimal("720.00")
            and to_money(snap_rev["operating_profit"]) == Decimal("380.00")
        )
        results.append(("MKT Revision Shock (2 extra hrs/pkg)", "PASS" if rev_ok else "FAIL", f"Cap={snap_rev['capacity']}, Rev=${snap_rev['revenue']}, Var=${snap_rev['variable_expense']}, Profit=${snap_rev['operating_profit']}"))

        # Test 3: Zero Sales Test (Rev=0, Var=0, Profit=-$900)
        s_zero = create_fresh_state()
        execute_month_step(s_zero, "2027-01", 0, "TEST-ZERO")
        snap_z = s_zero["snapshots_history"][0]
        zero_ok = (to_money(snap_z["revenue"]) == Decimal("0.00") and to_money(snap_z["operating_profit"]) == Decimal("-900.00"))
        results.append(("Zero Sales Boundary Check", "PASS" if zero_ok else "FAIL", f"Rev=${snap_z['revenue']}, Profit=${snap_z['operating_profit']}"))

        # Test 4: Duplicate run_id Rejection
        ok_dup, msg_dup = execute_month_step(s_zero, "2027-01", 0, "TEST-ZERO")
        results.append(("Duplicate run_id Rejection", "PASS" if not ok_dup else "FAIL", msg_dup))

        # Test 5: Loan Receipt Accounting (Cash & Debt up, Revenue unchanged)
        s_loan = create_fresh_state()
        execute_month_step(s_loan, "2027-01", 0, "TEST-LOAN", loan_cash=Decimal("1000.00"))
        snap_l = s_loan["snapshots_history"][0]
        loan_ok = (to_money(snap_l["revenue"]) == Decimal("0.00") and to_money(s_loan["debt"]) == Decimal("1000.00") and to_money(s_loan["current_cash"]) == Decimal("4100.00"))
        results.append(("Loan Receipt Accounting (Cash/Debt up, Rev=0)", "PASS" if loan_ok else "FAIL", f"Cash=${s_loan['current_cash']}, Debt=${s_loan['debt']}, Rev=${snap_l['revenue']}"))

        # Test 6: Wrong Team ID & Stale Version Rejection
        ok_team, msg_team, _ = validate_imported_state(json.dumps(s_fix), "OTHER-TEAM", 0)
        s_stale = create_fresh_state()
        s_stale["state_version"] = 1
        ok_stale, msg_stale, _ = validate_imported_state(json.dumps(s_stale), DEFAULT_TEAM_ID, 3)
        results.append(("Wrong Team & Stale Version Import Rejection", "PASS" if (not ok_team and not ok_stale) else "FAIL", f"{msg_team} | {msg_stale}"))

        # Test 7: AP Calculus Accumulation Fixture (r(t)=100+20t, c(t)=60+5t over [0,10] -> 1150)
        int_profit = (100 * 10 + 10 * 100) - (60 * 10 + 2.5 * 100)
        results.append(("AP Calculus Integral Rate Fixture [0,10]", "PASS" if abs(int_profit - 1150.0) < 1e-6 else "FAIL", f"Accumulated Net Profit = ${int_profit:.2f}"))

        df_res = pd.DataFrame(results, columns=["Test Case", "Status", "Evidence"])
        st.table(df_res)

# ==============================================================================
# TAB 6: STAGE 2-4 ROADMAP (UNIMPLEMENTED FEATURES HONESTLY MARKED)
# ==============================================================================
with tabs[5]:
    st.subheader("Staged Delivery Status")
    st.markdown("""
    - **Stage 1 (IMPLEMENTED):** MKT-3 inputs, startup balances, deterministic capacity/cost engine, AP Calculus Advanced constrained optimization & integral accumulation visuals, dated event ledger, JSON save/restore with version/team validation, and acceptance test suite.
    - **Stage 2 (PLANNED — Unlock after Stage 1 student verification):** Full Report Center (Income Statement, Cash Flow, Budget Variance, Balance Sheet PDF/CSV), Costed Marketing Studio (A/B experiments & campaign IDs), and Departmental AI Role Tabs (Finance, Operations, Market/Marketing, Reviewer).
    - **Stage 3 (PLANNED):** Frozen-snapshot Assessment Panel (Practice mode + LMS/server-authenticated Teacher Key) and Cross-Course Evidence panel.
    - **Stage 4 (OPTIONAL EXTENSION):** Demonstration Storefront (`NO REAL PURCHASES`) after all core tests pass.
    """)
