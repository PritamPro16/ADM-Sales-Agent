import time
import json
import re

from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse
from ddgs import DDGS


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_FILE = DATA_DIR / "raw_leads.json"

DATA_DIR.mkdir(exist_ok=True)

MAX_RESULTS = 20

SEARCH_QUERIES = [

    # General business requirements
    "companies hiring social media manager Kolkata",
    "companies hiring digital marketing executive Kolkata",
    "looking for social media agency India",
    "business looking for digital marketing agency India",
    "freelance social media manager required India",
    "social media outsourcing requirement India",

    # Real estate
    "real estate company hiring social media manager Kolkata",
    "real estate digital marketing executive hiring India",

    # Healthcare
    "hospital hiring social media executive Kolkata",
    "healthcare company hiring digital marketing manager India",

    # Education
    "school hiring social media manager Kolkata",
    "university digital marketing executive vacancy India",

    # Jewellery and retail
    "jewellery company hiring social media manager Kolkata",
    "retail brand hiring social media executive India",

    # Manufacturing and FMCG
    "manufacturing company hiring digital marketing executive India",
    "FMCG company hiring social media manager India",

    # Public posts
    "site:linkedin.com/posts hiring social media manager Kolkata",
    "site:linkedin.com/posts looking for social media agency India",
    "site:facebook.com hiring social media manager Kolkata",

    # Job portals
    "site:indeed.com social media executive Kolkata",
    "site:naukri.com digital marketing executive Kolkata",
    "site:foundit.in social media manager India",

    # Outsourcing contracts
    "social media management tender India",
    "social media management agency RFP India"
]


def identify_source(url):

    domain = urlparse(url).netloc.lower()

    sources = {
        "linkedin.com": "LinkedIn",
        "indeed.com": "Indeed",
        "naukri.com": "Naukri",
        "foundit.in": "Foundit",
        "facebook.com": "Facebook",
        "internshala.com": "Internshala"
    }

    for key, value in sources.items():
        if domain == key or domain.endswith("." + key):
            return value

    return "Website / Other"


def valid_url(url):

    parsed = urlparse(url)

    return (
        parsed.scheme in ["http", "https"]
        and bool(parsed.netloc)
    )


def identify_result_type(title, url):

    title = title.lower()
    path = urlparse(url).path.lower()

    patterns = [
        r"\b\d+\+?\s+.*jobs\b",
        r"\b\d+\+?\s+.*vacancies\b",
        r"\b\d+\s+open\s+roles\b",
        r"\b\d+\s+open\s+jobs\b"
    ]

    if any(re.search(p, title) for p in patterns):
        return "job_listing_page"

    if any(p in path for p in [
        "/jobs/search",
        "/q-social-media",
        "/social-media-manager-jobs-"
    ]):
        return "job_listing_page"

    return "potential_individual_lead"


def load_existing_leads():

    if not OUTPUT_FILE.exists():
        return []

    try:
        with open(OUTPUT_FILE, "r", encoding="utf-8") as file:
            return json.load(file)

    except (OSError, json.JSONDecodeError):
        return []


def search_query(query):

    for backend in ["bing", "auto"]:

        try:

            print(f"Using backend: {backend}")

            with DDGS(timeout=30) as ddgs:

                results = list(ddgs.text(
                    query,
                    max_results=MAX_RESULTS,
                    backend=backend
                ))

            results = [
                result for result in results
                if valid_url(result.get("href", ""))
            ]

            if results:
                return results

        except Exception as e:

            print(f"{backend} failed: {e}")

        time.sleep(3)

    return []


def search_companies():

    existing_leads = load_existing_leads()

    seen_urls = {
        lead.get("source_url")
        for lead in existing_leads
    }

    new_leads = []
    source_counts = {}

    print("=" * 60)
    print("ALWAYSDIGIMEDIA LLP")
    print("INTERNET LEAD DISCOVERY ENGINE V2")
    print("=" * 60)

    for index, query in enumerate(SEARCH_QUERIES, 1):

        print(
            f"\n[{index}/{len(SEARCH_QUERIES)}] "
            f"Searching: {query}"
        )

        results = search_query(query)

        print(f"Search results: {len(results)}")

        for result in results:

            url = result.get("href", "").strip()
            title = result.get("title", "").strip()
            description = result.get("body", "")

            if not title or not valid_url(url):
                continue

            if url in seen_urls:
                continue

            seen_urls.add(url)

            source = identify_source(url)
            result_type = identify_result_type(title, url)

            lead = {
                "title": title,
                "description": description,
                "source_url": url,
                "source": source,
                "result_type": result_type,
                "search_query": query,
                "discovered_at": datetime.now().isoformat(),
                "company_name": "",
                "industry": "",
                "email": "",
                "website": "",
                "lead_score": 0,
                "status": "pending_review"
            }

            new_leads.append(lead)

            source_counts[source] = (
                source_counts.get(source, 0) + 1
            )

            print(f"FOUND [{source}]: {title}")

        time.sleep(5)

    all_leads = existing_leads + new_leads

    # Preserve previous results if a search fails
    if new_leads:

        temp_file = OUTPUT_FILE.with_suffix(".tmp")

        with open(temp_file, "w", encoding="utf-8") as file:

            json.dump(
                all_leads,
                file,
                indent=4,
                ensure_ascii=False
            )

        temp_file.replace(OUTPUT_FILE)

    else:
        print("\nNo new leads. Existing data preserved.")

    individual = sum(
        lead.get("result_type") == "potential_individual_lead"
        for lead in new_leads
    )

    listing_pages = sum(
        lead.get("result_type") == "job_listing_page"
        for lead in new_leads
    )

    print("\n" + "=" * 60)
    print("SEARCH COMPLETED")
    print("=" * 60)

    print(f"Previous leads: {len(existing_leads)}")
    print(f"New leads: {len(new_leads)}")
    print(f"Potential individual leads: {individual}")
    print(f"Job listing pages: {listing_pages}")
    print(f"Total stored leads: {len(all_leads)}")

    print("\nSource-wise results:")

    for source, count in source_counts.items():
        print(f"{source}: {count}")

    print(f"\nOutput path: {OUTPUT_FILE}")

    return all_leads


if __name__ == "__main__":
    search_companies()