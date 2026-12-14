import json
import time

from pathlib import Path
from company_extractor import find_website_candidates
from company_extractor import find_website_candidates


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

INPUT_FILE = DATA_DIR / "ai_qualified_leads.json"
OUTPUT_FILE = DATA_DIR / "ai_enriched_leads.json"
CACHE_FILE = DATA_DIR / "website_cache.json"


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


def enrich_ai_leads():

    DATA_DIR.mkdir(exist_ok=True)

    leads = load_json(INPUT_FILE, [])
    cache = load_json(CACHE_FILE, {})

    if not leads:
        print(f"No AI-qualified leads found: {INPUT_FILE}")
        return

    enriched = []

    print("=" * 60)
    print("ALWAYSDIGIMEDIA LLP")
    print("AI COMPANY WEBSITE DISCOVERY")
    print("=" * 60)

    print(f"Total leads loaded: {len(leads)}")

    for index, original_lead in enumerate(leads, 1):

        lead = original_lead.copy()

        company = str(
            lead.get("company_name") or ""
        ).strip()

        priority = lead.get("priority", "REVIEW")
        intent = lead.get("intent", "")

        print(f"\n[{index}/{len(leads)}]")
        print(f"Company: {company or 'Unknown'}")
        print(f"Priority: {priority}")

        lead["website"] = ""
        lead["website_candidates"] = []
        lead["website_verified"] = False
        lead["company_verified"] = False

        if intent == "tender":

            lead["status"] = "tender_review"

            print("Skipped: Procurement review required")

        elif not company or priority == "REVIEW":

            lead["status"] = "manual_review"

            print("Skipped: Manual review required")

        elif priority in ["HOT", "WARM"]:

            company_key = company.lower()

            if company_key in cache:

                candidates = cache[company_key]

                print("Using cached website results")

            else:

                try:

                    candidates = (
                        find_website_candidates(company) or []
                    )

                    if candidates:

                        cache[company_key] = candidates
                        save_json(CACHE_FILE, cache)

                except Exception as error:

                    print(f"Website search error: {error}")
                    candidates = []

                time.sleep(5)

            lead["website_candidates"] = candidates

            if candidates:

                lead["status"] = "website_review"

                for number, candidate in enumerate(
                    candidates, 1
                ):

                    print(
                        f"{number}. "
                        f"{candidate.get('website', '')}"
                    )

            else:

                lead["status"] = "website_not_found"

                print("No website candidates found")

        else:

            lead["status"] = "manual_review"

        enriched.append(lead)

    save_json(OUTPUT_FILE, enriched)

    websites_found = sum(
        bool(lead.get("website_candidates"))
        for lead in enriched
    )

    manual_review = sum(
        lead.get("status") == "manual_review"
        for lead in enriched
    )

    tender_review = sum(
        lead.get("status") == "tender_review"
        for lead in enriched
    )

    websites_missing = sum(
        lead.get("status") == "website_not_found"
        for lead in enriched
    )

    print("\n" + "=" * 60)
    print("WEBSITE DISCOVERY SUMMARY")
    print("=" * 60)

    print(f"Total leads: {len(enriched)}")
    print(f"Website candidates found: {websites_found}")
    print(f"Websites not found: {websites_missing}")
    print(f"Manual review: {manual_review}")
    print(f"Tender review: {tender_review}")

    print(f"\nSaved to: {OUTPUT_FILE}")
    print("COMPANY ENRICHMENT COMPLETED")

    return enriched


if __name__ == "__main__":
    enrich_ai_leads()