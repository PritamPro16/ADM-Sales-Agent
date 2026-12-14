import os
import sys
import json
import sqlite3
import subprocess

from pathlib import Path
from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from dotenv import load_dotenv


# ==========================================
# APPLICATION CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SERVICES_DIR = BASE_DIR / "services"

DB_FILE = DATA_DIR / "sales_crm.db"

load_dotenv(BASE_DIR / ".env")

PACKAGE_PRICE = int(
    os.getenv("PACKAGE_PRICE", "15000")
)

AUTO_SEND = (
    os.getenv("AUTO_SEND", "false").lower()
    == "true"
)

st.set_page_config(
    page_title="ADM Sales Intelligence",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==========================================
# CUSTOM DESIGN
# ==========================================

st.markdown("""
<style>

.block-container {
    padding-top: 2rem;
    padding-bottom: 2rem;
}

[data-testid="stMetric"] {
    border: 1px solid rgba(128,128,128,0.25);
    padding: 18px;
    border-radius: 12px;
}

.stButton button {
    border-radius: 8px;
    font-weight: 600;
}

</style>
""", unsafe_allow_html=True)


# ==========================================
# DATA UTILITIES
# ==========================================

def load_json(filename):

    path = DATA_DIR / filename

    if not path.exists():
        return []

    try:

        with open(path, "r", encoding="utf-8") as file:

            data = json.load(file)

            return data if isinstance(data, list) else []

    except Exception as error:

        st.warning(f"Unable to read {filename}: {error}")

        return []


def load_table(table):

    allowed_tables = {

        "email_logs",
        "client_replies",
        "client_status",
        "suppression_list"

    }

    if table not in allowed_tables:
        return pd.DataFrame()

    if not DB_FILE.exists():
        return pd.DataFrame()

    try:

        with sqlite3.connect(DB_FILE) as conn:

            return pd.read_sql_query(
                f"SELECT * FROM {table}",
                conn
            )

    except Exception:

        return pd.DataFrame()


def display_table(records, columns=None):

    df = pd.DataFrame(records)

    if df.empty:

        st.info("No records available.")

        return

    if columns:

        available = [

            col for col in columns

            if col in df.columns

        ]

        df = df[available]

    st.dataframe(
        df,
        width="stretch",
        hide_index=True
    )

    st.download_button(

        "Download CSV",

        data=df.to_csv(index=False).encode("utf-8"),

        file_name="adm_export.csv",

        mime="text/csv"

    )


# ==========================================
# LOAD PIPELINE DATA
# ==========================================

raw_leads = load_json("raw_leads.json")

qualified_leads = load_json(
    "ai_qualified_leads.json"
)

rejected_leads = load_json(
    "ai_rejected_leads.json"
)

held_leads = load_json(
    "ai_hold_leads.json"
)

verified_leads = load_json(
    "verified_leads.json"
)

contact_leads = load_json(
    "contact_leads.json"
)

proposals = load_json(
    "sales_proposals.json"
)

email_logs = load_table("email_logs")

client_replies = load_table("client_replies")

client_status = load_table("client_status")

suppression_list = load_table(
    "suppression_list"
)


# ==========================================
# PIPELINE MODULES
# ==========================================

MODULES = {

    "Lead Discovery": "company_search.py",

    "AI Qualification": "ai_lead_analyzer.py",

    "Website Verification": "ai_company_enricher.py",

    "Email Discovery": "email_finder.py",

    "Proposal Generation": "proposal_generator.py",

    "Email Dry Run": "email_sender.py",

    "Reply Tracking": "reply_tracker.py"

}


def run_module(module_name):

    filename = MODULES[module_name]

    script = SERVICES_DIR / filename

    if not script.exists():

        st.error(f"Module not found: {filename}")

        return False

    log_area = st.empty()

    output_lines = []

    process = subprocess.Popen(

        [
            sys.executable,
            "-u",
            str(script)
        ],

        cwd=str(BASE_DIR),

        stdout=subprocess.PIPE,

        stderr=subprocess.STDOUT,

        text=True,

        encoding="utf-8",

        errors="replace",

        env={
            **os.environ,
            "PYTHONIOENCODING": "utf-8"
        }

    )

    for line in process.stdout:

        output_lines.append(line.rstrip())

        log_area.code(
            "\n".join(output_lines[-30:]),
            language="text"
        )

    exit_code = process.wait()

    if exit_code == 0:

        st.success(
            f"{module_name}: process completed"
        )

        return True

    st.error(
        f"{module_name} failed: exit code {exit_code}"
    )

    return False


# ==========================================
# SIDEBAR
# ==========================================

with st.sidebar:

    st.title("ADM")

    st.caption("Sales Intelligence Platform")

    st.markdown("---")

    page = st.radio(

        "Navigation",

        [

            "Overview",

            "Automation Centre",

            "Discovered Leads",

            "Qualified Companies",

            "Verified Websites",

            "Business Contacts",

            "AI Sales Proposals",

            "Email Delivery",

            "Client CRM",

            "Suppression List",

            "Settings"

        ]

    )

    st.markdown("---")

    st.caption("Monthly starter package")

    st.subheader(f"₹{PACKAGE_PRICE:,}")

    st.info("External delivery disabled")

    if st.button("Refresh Dashboard"):

        st.rerun()

    st.caption("Developed for Alwaysdigimedia LLP")


# ==========================================
# OVERVIEW
# ==========================================

if page == "Overview":

    st.title("Sales Intelligence Dashboard")

    st.caption(
        "Alwaysdigimedia LLP | Automated B2B Sales Pipeline"
    )

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Discovered Leads",
        len(raw_leads)
    )

    col2.metric(
        "AI Qualified",
        len(qualified_leads)
    )

    col3.metric(
        "Company Checks Passed",
        len(verified_leads)
    )

    col4, col5, col6 = st.columns(3)

    col4.metric(
        "Business Contacts",
        len(contact_leads)
    )

    col5.metric(
        "AI Proposals",
        len(proposals)
    )

    production_sent = 0

    if not email_logs.empty:

        production_sent = len(

            email_logs[

                (email_logs["mode"] == "production")

                & (email_logs["status"] == "sent")

            ]

        )

    col6.metric(
        "External Emails Sent",
        production_sent
    )

    st.divider()

    left, right = st.columns(2)

    with left:

        st.subheader("Sales Funnel")

        funnel = pd.DataFrame({

            "Stage": [

                "Discovered",
                "Qualified",
                "Verified",
                "Contacts",
                "Proposals"

            ],

            "Count": [

                len(raw_leads),
                len(qualified_leads),
                len(verified_leads),
                len(contact_leads),
                len(proposals)

            ]

        })

        fig = px.funnel(

            funnel,

            x="Count",

            y="Stage",

            color_discrete_sequence=["#2563eb"]

        )

        st.plotly_chart(
            fig,
            width="stretch"
        )

    with right:

        st.subheader("AI Qualification Results")

        qualification = pd.DataFrame({

            "Status": [

                "Qualified",
                "Held",
                "Rejected"

            ],

            "Count": [

                len(qualified_leads),
                len(held_leads),
                len(rejected_leads)

            ]

        })

        if qualification["Count"].sum() > 0:

            fig = px.pie(

                qualification,

                names="Status",

                values="Count",

                hole=0.55,

                color="Status",

                color_discrete_map={

                    "Qualified": "#16a34a",

                    "Held": "#eab308",

                    "Rejected": "#ef4444"

                }

            )

            st.plotly_chart(
                fig,
                width="stretch"
            )

        else:

            st.info("No qualification data available.")

    st.divider()

    col1, col2, col3 = st.columns(3)

    hot_count = sum(

        lead.get("priority") == "HOT"

        for lead in qualified_leads

    )

    warm_count = sum(

        lead.get("priority") == "WARM"

        for lead in qualified_leads

    )

    col1.metric("HOT Leads", hot_count)

    col2.metric("WARM Leads", warm_count)

    col3.metric(

        "Monthly Proposal Value",

        f"₹{len(proposals) * PACKAGE_PRICE:,}"

    )

    st.caption(
        "Proposal value is not confirmed revenue."
    )

    st.subheader("Recent Qualified Companies")

    display_table(

        qualified_leads[:10],

        [

            "company_name",
            "industry",
            "priority",
            "lead_score",
            "source"

        ]

    )


# ==========================================
# AUTOMATION CENTRE
# ==========================================

elif page == "Automation Centre":

    st.title("Automation Centre")

    st.caption(
        "Execute individual modules or the complete pipeline."
    )

    st.warning(

        "The pipeline generates proposals but does not "
        "send external sales emails."

    )

    if st.button(

        "Run Complete Sales Pipeline",

        type="primary",

        width="stretch"

    ):

        stages = [

            "Lead Discovery",
            "AI Qualification",
            "Website Verification",
            "Email Discovery",
            "Proposal Generation",
            "Email Dry Run",
            "Reply Tracking"

        ]

        progress = st.progress(0)

        completed = True

        for index, stage in enumerate(stages):

            st.subheader(stage)

            success = run_module(stage)

            if not success:

                completed = False

                st.error(
                    "Pipeline stopped after module failure."
                )

                break

            progress.progress(
                (index + 1) / len(stages)
            )

        if completed:

            st.success(
                "All pipeline processes finished."
            )

            st.info(
                "Refresh the dashboard to load updated data."
            )

    st.divider()

    st.subheader("Individual Automation Modules")

    for name in MODULES:

        left, right = st.columns([3, 1])

        left.write(f"**{name}**")

        if right.button(

            "Run",

            key=f"run_{name}"

        ):

            run_module(name)


# ==========================================
# DISCOVERED LEADS
# ==========================================

elif page == "Discovered Leads":

    st.title("Discovered Leads")

    st.metric(
        "Total Discovered",
        len(raw_leads)
    )

    sources = sorted({

        str(lead.get("source") or "Unknown")

        for lead in raw_leads

    })

    selected = st.selectbox(
        "Filter by source",
        ["All"] + sources
    )

    filtered = [

        lead for lead in raw_leads

        if selected == "All"

        or str(lead.get("source") or "Unknown") == selected

    ]

    display_table(

        filtered,

        [

            "title",
            "description",
            "source",
            "source_url",
            "result_type",
            "discovered_at"

        ]

    )


# ==========================================
# QUALIFIED COMPANIES
# ==========================================

elif page == "Qualified Companies":

    st.title("AI Qualified Companies")

    priority = st.selectbox(

        "Priority",

        ["ALL", "HOT", "WARM"]

    )

    filtered = [

        lead for lead in qualified_leads

        if priority == "ALL"

        or lead.get("priority") == priority

    ]

    st.metric(
        "Matching Companies",
        len(filtered)
    )

    display_table(

        filtered,

        [

            "company_name",
            "industry",
            "location",
            "requirement",
            "priority",
            "lead_score",
            "confidence",
            "source",
            "source_url"

        ]

    )


# ==========================================
# VERIFIED WEBSITES
# ==========================================

elif page == "Verified Websites":

    st.title("Automatically Checked Websites")

    st.metric(
        "Company Checks Passed",
        len(verified_leads)
    )

    display_table(

        verified_leads,

        [

            "company_name",
            "website",
            "verification_score",
            "verification_reason",
            "verified_at"

        ]

    )

    st.caption(

        "Website identity scores are heuristic "
        "and do not confirm buying intent."

    )


# ==========================================
# BUSINESS CONTACTS
# ==========================================

elif page == "Business Contacts":

    st.title("Public Business Contacts")

    st.metric(
        "Contacts Found",
        len(contact_leads)
    )

    display_table(

        contact_leads,

        [

            "company_name",
            "website",
            "email",
            "email_priority",
            "email_source_url",
            "deliverability_verified"

        ]

    )


# ==========================================
# AI SALES PROPOSALS
# ==========================================

elif page == "AI Sales Proposals":

    st.title("AI Generated Sales Proposals")

    st.metric(
        "Available Proposals",
        len(proposals)
    )

    if not proposals:

        st.info("No proposals generated yet.")

    for index, proposal in enumerate(proposals):

        company = proposal.get(
            "company_name", "Unknown"
        )

        with st.expander(

            f"{company} | {proposal.get('priority', '')}",

            expanded=index == 0

        ):

            st.write(
                "**Recipient:**",
                proposal.get("recipient", "")
            )

            st.write(
                "**Subject:**",
                proposal.get("subject", "")
            )

            st.write(
                "**Sales angle:**",
                proposal.get("sales_angle", "")
            )

            st.text_area(

                "Generated email",

                value=proposal.get("body", ""),

                height=350,

                disabled=True,

                key=f"proposal_{index}"

            )

            st.download_button(

                "Download Proposal",

                data=proposal.get("body", ""),

                file_name=f"proposal_{index + 1}.txt",

                key=f"download_{index}"

            )

            if not proposal.get("send_eligible"):

                st.info(
                    "Draft only — external delivery unavailable."
                )


# ==========================================
# EMAIL DELIVERY
# ==========================================

elif page == "Email Delivery":

    st.title("Email Delivery History")

    st.info(
        "Test deliveries and production records are separated."
    )

    if email_logs.empty:

        st.info("No delivery records available.")

    else:

        mode = st.selectbox(

            "Delivery Mode",

            ["All", "test", "production"]

        )

        filtered = email_logs.copy()

        if mode != "All":

            filtered = filtered[
                filtered["mode"] == mode
            ]

        st.dataframe(

            filtered,

            width="stretch",

            hide_index=True

        )


# ==========================================
# CLIENT CRM
# ==========================================

elif page == "Client CRM":

    st.title("Client Relationship Management")

    statuses = [

        "INTERESTED",

        "MEETING_REQUESTED",

        "NEGOTIATION",

        "AWAITING_REPLY"

    ]

    columns = st.columns(4)

    for col, status in zip(columns, statuses):

        count = 0

        if not client_status.empty:

            count = int(

                (client_status["status"] == status).sum()

            )

        col.metric(

            status.replace("_", " ").title(),

            count

        )

    st.subheader("Client Status")

    if client_status.empty:

        st.info("No production client records yet.")

    else:

        st.dataframe(

            client_status,

            width="stretch",

            hide_index=True

        )

    st.subheader("Customer Replies")

    if client_replies.empty:

        st.info("No matched sales replies yet.")

    else:

        st.dataframe(

            client_replies,

            width="stretch",

            hide_index=True

        )


# ==========================================
# SUPPRESSION LIST
# ==========================================

elif page == "Suppression List":

    st.title("Opt-out and Suppression List")

    st.caption(
        "Suppressed recipients are excluded from delivery."
    )

    if suppression_list.empty:

        st.info("No suppressed recipients.")

    else:

        st.dataframe(

            suppression_list,

            width="stretch",

            hide_index=True

        )


# ==========================================
# SETTINGS
# ==========================================

elif page == "Settings":

    st.title("System Settings")

    st.write(

        "**Company:**",

        os.getenv("COMPANY_NAME", "Alwaysdigimedia LLP")

    )

    st.write(

        "**Website:**",

        os.getenv("COMPANY_WEBSITE")

    )

    st.write(

        "**Business Email:**",

        os.getenv("SMTP_EMAIL")

    )

    st.write(

        "**Gemini Model:**",

        os.getenv("GEMINI_MODEL")

    )

    st.write(

        "**Daily AI Request Limit:**",

        os.getenv("AI_DAILY_REQUEST_LIMIT", "20")

    )

    st.write(

        "**Daily Email Limit:**",

        os.getenv("DAILY_EMAIL_LIMIT", "10")

    )

    st.write(

        "**Auto Send Configuration:**",

        AUTO_SEND

    )

    portfolio = BASE_DIR / os.getenv(

        "PORTFOLIO_PATH",

        "assets/company_portfolio.pdf"

    )

    st.write(

        "**Portfolio Available:**",

        portfolio.is_file()

    )

    st.write(

        "**CRM Database Available:**",

        DB_FILE.is_file()

    )

    st.write(

        "**Gemini API Configured:**",

        bool(os.getenv("GEMINI_API_KEY"))

    )

    st.write(

        "**SMTP Password Configured:**",

        bool(os.getenv("SMTP_PASSWORD"))

    )

    st.info(

        "Credentials are stored in .env and "
        "are not displayed on the dashboard."

    )


# ==========================================
# FOOTER
# ==========================================

st.divider()

st.caption(

    f"© {datetime.now().year} Alwaysdigimedia LLP | "

    "ADM Sales Intelligence Platform V1.0"

)