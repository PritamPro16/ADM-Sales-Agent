import json
import streamlit as st

from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

INPUT_FILE = DATA_DIR / "ai_enriched_leads.json"
VERIFIED_FILE = DATA_DIR / "verified_leads.json"
DECISIONS_FILE = DATA_DIR / "lead_decisions.json"


st.set_page_config(
    page_title="ADM AI Sales Agent",
    page_icon="📊",
    layout="wide"
)


def load_json(path, default):

    if not path.exists():
        return default

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def save_json(path, data):

    temp_file = path.with_suffix(".tmp")

    with open(temp_file, "w", encoding="utf-8") as file:

        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False
        )

    temp_file.replace(path)


def valid_website(url):

    parsed = urlparse(url)

    return (
        parsed.scheme in ["http", "https"]
        and bool(parsed.hostname)
        and not parsed.username
        and not parsed.password
    )


def save_decision(lead_id, decision):

    decisions = load_json(DECISIONS_FILE, {})

    decisions[lead_id] = decision

    save_json(DECISIONS_FILE, decisions)

    export_verified_leads()


def export_verified_leads():

    leads = load_json(INPUT_FILE, [])
    decisions = load_json(DECISIONS_FILE, {})

    verified = []

    for lead in leads:

        lead_id = lead["lead_id"]

        decision = decisions.get(lead_id, {})

        if decision.get("decision") != "approved":
            continue

        if not (
            decision.get("company_verified")
            and decision.get("website_verified")
            and decision.get("requirement_verified")
        ):
            continue

        result = {
            **lead,
            **decision
        }

        result["status"] = "verified"
        result["email"] = ""
        result["email_verified"] = False
        result["outreach_approved"] = False

        verified.append(result)

    save_json(VERIFIED_FILE, verified)


# ==============================
# LOAD DATA
# ==============================

leads = load_json(INPUT_FILE, [])
decisions = load_json(DECISIONS_FILE, {})


# ==============================
# SIDEBAR
# ==============================

st.sidebar.title("ADM AI")

st.sidebar.caption(
    "Alwaysdigimedia LLP"
)

page = st.sidebar.radio(
    "Navigation",
    [
        "Dashboard",
        "Lead Verification",
        "Verified Companies",
        "Rejected Leads"
    ]
)

st.sidebar.divider()

st.sidebar.write("Monthly Package")
st.sidebar.subheader("₹15,000")

st.sidebar.success("Manual Approval Mode")

st.sidebar.caption(
    "Automatic email sending disabled"
)


# ==============================
# DASHBOARD
# ==============================

if page == "Dashboard":

    st.title("ADM AI Sales Intelligence")

    st.caption(
        "Business Lead Discovery & Sales Management"
    )

    approved = sum(
        decisions.get(
            lead["lead_id"], {}
        ).get("decision") == "approved"
        for lead in leads
    )

    rejected = sum(
        decisions.get(
            lead["lead_id"], {}
        ).get("decision") == "rejected"
        for lead in leads
    )

    pending = len(leads) - approved - rejected

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Potential Leads", len(leads))
    c2.metric("Verified Companies", approved)
    c3.metric("Pending Review", pending)
    c4.metric("Rejected", rejected)

    st.divider()

    st.subheader("Lead Classification")

    hot = sum(
        lead.get("priority") == "HOT"
        for lead in leads
    )

    warm = sum(
        lead.get("priority") == "WARM"
        for lead in leads
    )

    review = sum(
        lead.get("priority") == "REVIEW"
        for lead in leads
    )

    st.bar_chart({
        "HOT": hot,
        "WARM": warm,
        "REVIEW": review
    })

    st.subheader("Potential Revenue Scenario")

    st.metric(
        "If all verified companies convert",
        f"₹{approved * 15000:,}/month"
    )

    st.caption(
        "Illustrative revenue, not confirmed sales."
    )


# ==============================
# LEAD VERIFICATION
# ==============================

elif page == "Lead Verification":

    st.title("Lead Verification")

    priority_filter = st.selectbox(
        "Filter by priority",
        ["ALL", "HOT", "WARM", "REVIEW"]
    )

    pending_leads = []

    for lead in leads:

        lead_id = lead["lead_id"]

        if decisions.get(
            lead_id, {}
        ).get("decision") in [
            "approved", "rejected"
        ]:
            continue

        if (
            priority_filter != "ALL"
            and lead.get("priority") != priority_filter
        ):
            continue

        pending_leads.append(lead)

    st.write(
        f"Pending leads: {len(pending_leads)}"
    )

    if not pending_leads:

        st.success("No pending leads in this category.")

    for lead in pending_leads:

        lead_id = lead["lead_id"]

        company = lead.get(
            "company_name"
        ) or "Unknown Company"

        priority = lead.get("priority", "REVIEW")

        with st.expander(
            f"{company} | {priority} | "
            f"Score: {lead.get('lead_score', 0)}"
        ):

            st.write(
                "**Industry:**",
                lead.get("industry", "Unknown")
            )

            st.write(
                "**Requirement:**",
                lead.get("requirement", "")
            )

            st.write(
                "**Intent:**",
                lead.get("intent", "")
            )

            st.write(
                "**AI Reason:**",
                lead.get("reason", "")
            )

            st.write(
                "**Evidence:**",
                lead.get("evidence", "")
            )

            st.write(
                "**AI Confidence:**",
                f"{lead.get('confidence', 0)}%"
            )

            st.write(
                "**Original Description:**",
                lead.get("description", "")
            )

            source_url = lead.get("source_url", "")

            if valid_website(source_url):

                st.link_button(
                    "Open Original Requirement",
                    source_url
                )

            st.divider()

            company_name = st.text_input(
                "Confirmed company name",
                value=lead.get("company_name", ""),
                key=f"company_{lead_id}"
            )

            candidates = lead.get(
                "website_candidates", []
            )

            websites = [
                candidate["website"]
                for candidate in candidates
                if valid_website(
                    candidate.get("website", "")
                )
            ]

            websites = list(dict.fromkeys(websites))

            for website in websites:

                st.markdown(
                    f"[Inspect website]({website})"
                )

            selected_website = st.selectbox(
                "Select official website",
                ["Select website"] + websites + [
                    "Enter manually"
                ],
                key=f"website_{lead_id}"
            )

            if selected_website == "Enter manually":

                selected_website = st.text_input(
                    "Official website URL",
                    key=f"manual_{lead_id}"
                )

            company_verified = st.checkbox(
                "I confirmed the company identity",
                key=f"cv_{lead_id}"
            )

            website_verified = st.checkbox(
                "I confirmed the official website",
                key=f"wv_{lead_id}"
            )

            requirement_verified = st.checkbox(
                "I confirmed the requirement is relevant and active",
                key=f"rv_{lead_id}"
            )

            notes = st.text_area(
                "Verification notes",
                key=f"notes_{lead_id}"
            )

            col1, col2 = st.columns(2)

            with col1:

                if st.button(
                    "Approve Lead",
                    key=f"approve_{lead_id}",
                    type="primary"
                ):

                    if lead.get("intent") == "tender":

                        st.error(
                            "Government tenders require "
                            "separate procurement review."
                        )

                    elif not company_name.strip():

                        st.error("Enter a company name.")

                    elif not valid_website(
                        selected_website
                    ):

                        st.error(
                            "Select a valid official website."
                        )

                    elif not all([
                        company_verified,
                        website_verified,
                        requirement_verified
                    ]):

                        st.error(
                            "Complete all verification checks."
                        )

                    else:

                        save_decision(
                            lead_id,
                            {
                                "decision": "approved",
                                "company_name": company_name.strip(),
                                "website": selected_website,
                                "company_verified": True,
                                "website_verified": True,
                                "requirement_verified": True,
                                "verification_notes": notes,
                                "verified_at": datetime.now().isoformat()
                            }
                        )

                        st.rerun()

            with col2:

                if st.button(
                    "Reject Lead",
                    key=f"reject_{lead_id}"
                ):

                    save_decision(
                        lead_id,
                        {
                            "decision": "rejected",
                            "rejection_reason": (
                                notes or "Manually rejected"
                            ),
                            "rejected_at": datetime.now().isoformat()
                        }
                    )

                    st.rerun()


# ==============================
# VERIFIED COMPANIES
# ==============================

elif page == "Verified Companies":

    st.title("Verified Companies")

    verified = load_json(VERIFIED_FILE, [])

    st.metric(
        "Verified Companies",
        len(verified)
    )

    if not verified:

        st.info("No verified companies yet.")

    else:

        rows = []

        for lead in verified:

            rows.append({
                "Company": lead.get("company_name"),
                "Industry": lead.get("industry"),
                "Website": lead.get("website"),
                "Priority": lead.get("priority"),
                "Score": lead.get("lead_score"),
                "Status": lead.get("status")
            })

        st.dataframe(
            rows,
            use_container_width=True
        )

        st.download_button(
            "Export Verified Leads",
            data=json.dumps(
                verified,
                indent=4,
                ensure_ascii=False
            ),
            file_name="verified_leads.json",
            mime="application/json"
        )

        for lead in verified:

            if st.button(
                f"Return to review: {lead['company_name']}",
                key=f"undo_{lead['lead_id']}"
            ):

                save_decision(
                    lead["lead_id"],
                    {"decision": "pending"}
                )

                st.rerun()


# ==============================
# REJECTED LEADS
# ==============================

elif page == "Rejected Leads":

    st.title("Rejected Leads")

    rejected = []

    for lead in leads:

        decision = decisions.get(
            lead["lead_id"], {}
        )

        if decision.get("decision") == "rejected":

            rejected.append({
                **lead,
                **decision
            })

    st.metric("Manually Rejected", len(rejected))

    for lead in rejected:

        with st.expander(
            lead.get("company_name") or lead["title"]
        ):

            st.write(
                lead.get("rejection_reason", "")
            )

            if st.button(
                "Restore Lead",
                key=f"restore_{lead['lead_id']}"
            ):

                save_decision(
                    lead["lead_id"],
                    {"decision": "pending"}
                )

                st.rerun()