import json
import re
from pathlib import Path
from collections import Counter


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

INPUT_FILE = DATA_DIR / "raw_leads.json"
OUTPUT_FILE = DATA_DIR / "qualified_leads.json"
REJECTED_FILE = DATA_DIR / "rejected_leads.json"


INDUSTRIES = {
    "Real Estate": [
        "real estate", "realty", "property",
        "housing", "developer"
    ],
    "Healthcare": [
        "hospital", "healthcare", "clinic",
        "medical", "pharma", "diagnostic"
    ],
    "Education": [
        "school", "college", "university",
        "institute", "education", "academy"
    ],
    "Jewellery": [
        "jewellery", "jewelry", "jewellers"
    ],
    "Retail": [
        "retail", "fashion", "clothing",
        "cosmetics", "skincare"
    ],
    "FMCG": [
        "fmcg", "consumer goods", "food products"
    ],
    "Technology": [
        "software", "technology", "saas", "fintech"
    ],
    "Manufacturing": [
        "manufacturing", "industrial", "manufacturer"
    ],
    "Hospitality": [
        "hotel", "restaurant", "resort"
    ],
    "Sports": [
        "sports", "fitness", "gym"
    ]
}


MARKETING_KEYWORDS = [
    "social media",
    "digital marketing",
    "online marketing",
    "content marketing",
    "brand marketing",
    "performance marketing",
    "marketing executive",
    "marketing manager"
]


HIRING_KEYWORDS = [
    "hiring",
    "vacancy",
    "vacancies",
    "required",
    "requirement",
    "looking for",
    "recruitment",
    "job",
    "career",
    "apply",
    "opening"
]


OUTSOURCING_KEYWORDS = [
    "looking for social media agency",
    "looking for a social media agency",
    "looking for digital marketing agency",
    "looking for a digital marketing agency",
    "outsourcing",
    "request for proposal",
    "rfp",
    "tender",
    "agency required",
    "freelance"
]


EXCLUDED_KEYWORDS = [
    "production house",
    "film production company",
    "news channel",
    "television channel",
    "digital marketing agency is hiring",
    "social media agency is hiring",
    "advertising agency is hiring"
]


def detect_industry(text):

    for industry, keywords in INDUSTRIES.items():

        if any(keyword in text for keyword in keywords):
            return industry

    return "Unknown"


def reject_lead(lead, reason):

    lead["lead_score"] = 0
    lead["priority"] = "REJECTED"
    lead["status"] = "rejected"
    lead["qualification_reasons"] = [reason]

    return lead


def qualify_lead(lead):

    title = str(lead.get("title") or "")
    description = str(lead.get("description") or "")

    text = f"{title} {description}".lower()

    score = 0
    reasons = []

    industry = detect_industry(text)

    lead["industry"] = industry

    # Reject general job listing pages
    if lead.get("result_type") == "job_listing_page":
        return reject_lead(
            lead,
            "General job listing page"
        )

    # Reject likely competitors
    if any(k in text for k in EXCLUDED_KEYWORDS):
        return reject_lead(
            lead,
            "Possible competitor or media company"
        )

    # Reject internships
    if re.search(r"\b(intern|internship)\b", text):
        return reject_lead(
            lead,
            "Internship requirement"
        )

    # Relevant marketing requirement
    marketing_match = any(
        k in text for k in MARKETING_KEYWORDS
    )

    if not marketing_match:
        return reject_lead(
            lead,
            "No relevant marketing requirement"
        )

    score += 30
    reasons.append("Relevant marketing requirement")

    # Hiring signals
    if any(k in text for k in HIRING_KEYWORDS):

        score += 20
        reasons.append("Possible hiring requirement")

    # Outsourcing signals
    if any(k in text for k in OUTSOURCING_KEYWORDS):

        score += 30
        reasons.append("Possible outsourcing opportunity")

    # Industry preference
    if industry != "Unknown":

        score += 15
        reasons.append(f"Target industry: {industry}")

    # Kolkata preference
    if any(k in text for k in [
        "kolkata",
        "calcutta",
        "west bengal"
    ]):

        score += 10
        reasons.append("Preferred location")

    score = min(score, 100)

    if score >= 75:
        priority = "HOT"

    elif score >= 50:
        priority = "WARM"

    else:
        priority = "REVIEW"

    lead["lead_score"] = score
    lead["priority"] = priority
    lead["qualification_reasons"] = reasons
    lead["status"] = "pending_verification"

    return lead


def save_json(path, data):

    with open(path, "w", encoding="utf-8") as file:

        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False
        )


def qualify_all_leads():

    if not INPUT_FILE.exists():

        print("ERROR: raw_leads.json not found.")
        return []

    with open(INPUT_FILE, "r", encoding="utf-8") as file:

        raw_leads = json.load(file)

    qualified = []
    rejected = []

    print("=" * 60)
    print("ALWAYSDIGIMEDIA LLP")
    print("INTELLIGENT LEAD QUALIFICATION V2")
    print("=" * 60)

    for lead in raw_leads:

        result = qualify_lead(lead)

        if result["priority"] != "REJECTED":

            qualified.append(result)

            print(
                f"[{result['priority']}] "
                f"Score: {result['lead_score']} | "
                f"{result.get('title')}"
            )

        else:

            rejected.append(result)

    qualified.sort(
        key=lambda x: x["lead_score"],
        reverse=True
    )

    save_json(OUTPUT_FILE, qualified)
    save_json(REJECTED_FILE, rejected)

    priorities = Counter(
        lead["priority"] for lead in qualified
    )

    rejection_reasons = Counter(
        reason
        for lead in rejected
        for reason in lead["qualification_reasons"]
    )

    print("\n" + "=" * 60)
    print("QUALIFICATION COMPLETED")
    print("=" * 60)

    print(f"Total raw leads: {len(raw_leads)}")
    print(f"Qualified leads: {len(qualified)}")
    print(f"Hot leads: {priorities['HOT']}")
    print(f"Warm leads: {priorities['WARM']}")
    print(f"Review leads: {priorities['REVIEW']}")
    print(f"Rejected leads: {len(rejected)}")

    print("\nREJECTION ANALYSIS:")

    for reason, count in rejection_reasons.items():
        print(f"{reason}: {count}")

    print(f"\nSaved to: {OUTPUT_FILE}")

    return qualified


if __name__ == "__main__":
    qualify_all_leads()