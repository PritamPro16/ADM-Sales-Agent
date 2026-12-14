import json
import time
import re
import hashlib

from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlparse, urlunparse
from collections import Counter

from ddgs import DDGS


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

DATA_DIR.mkdir(exist_ok=True)

OUTPUT_FILE = DATA_DIR / "raw_leads.json"

MAX_RESULTS = 20
SEARCH_DELAY = 5


# ==========================================
# LINKEDIN FIRST SEARCH QUERIES
# ==========================================

LINKEDIN_QUERIES = [

    'site:linkedin.com/posts hiring social media manager India',

    'site:linkedin.com/posts hiring social media executive India',

    'site:linkedin.com/posts hiring digital marketing manager India',

    'site:linkedin.com/posts looking for social media agency India',

    'site:linkedin.com/posts looking for digital marketing agency India',

    'site:linkedin.com/posts social media freelancer required India',

    'site:linkedin.com/posts hiring social media manager Kolkata',

    'site:linkedin.com/posts hiring digital marketing executive Kolkata',

    'site:linkedin.com/jobs/view social media manager India',

    'site:linkedin.com/jobs/view social media executive India',

    'site:linkedin.com/jobs/view digital marketing manager India',

    'site:linkedin.com/jobs/view digital marketing executive Kolkata',

    'site:linkedin.com/jobs/view social media manager real estate India',

    'site:linkedin.com/jobs/view digital marketing hospital India',

    'site:linkedin.com/jobs/view social media manager jewellery India',

    'site:linkedin.com/jobs/view social media manager education India',

    'site:linkedin.com/posts hiring social media manager FMCG India',

    'site:linkedin.com/posts outsourcing social media management India'
]


# ==========================================
# OTHER PUBLIC SOURCES
# ==========================================

OTHER_QUERIES = [

    'real estate company hiring social media manager India',

    'hospital hiring digital marketing executive India',

    'jewellery company hiring social media manager India',

    'school hiring social media executive India',

    'FMCG company hiring digital marketing manager India',

    'retail brand hiring social media manager India',

    'company looking for social media agency India',

    'company looking for digital marketing agency India',

    'site:indeed.com social media manager Kolkata hiring',

    'site:naukri.com/job-listings social media manager India',

    'site:foundit.in/job digital marketing manager India',

    'company careers social media manager Kolkata'
]


SEARCH_QUERIES = LINKEDIN_QUERIES + OTHER_QUERIES


# ==========================================
# KEYWORDS
# ==========================================

RELEVANT_KEYWORDS = [

    "social media",
    "digital marketing",
    "content marketing",
    "performance marketing",
    "online marketing",
    "social media management",
    "digital growth",
    "marketing executive",
    "marketing manager"
]


INTENT_KEYWORDS = [

    "hiring",
    "looking for",
    "we are hiring",
    "required",
    "vacancy",
    "job opening",
    "apply",
    "recruiting",
    "join our team",
    "seeking",
    "outsourcing",
    "freelance",
    "agency required"
]


OUTSOURCING_KEYWORDS = [

    "looking for social media agency",
    "looking for a social media agency",
    "looking for digital marketing agency",
    "looking for a digital marketing agency",
    "agency required",
    "outsourcing social media",
    "outsource digital marketing",
    "freelance social media",
    "marketing agency requirement"
]


# ==========================================
# JSON FUNCTIONS
# ==========================================

def load_existing_leads():

    if not OUTPUT_FILE.exists():
        return []

    with open(
        OUTPUT_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def save_leads(leads):

    temp_file = OUTPUT_FILE.with_suffix(".tmp")

    with open(
        temp_file,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            leads,
            file,
            indent=4,
            ensure_ascii=False
        )

    temp_file.replace(OUTPUT_FILE)


# ==========================================
# URL NORMALIZATION
# ==========================================

def normalize_url(url):

    parsed = urlparse(url)

    if parsed.scheme not in ["http", "https"]:
        return ""

    if not parsed.hostname:
        return ""

    domain = parsed.hostname.lower()

    path = parsed.path.rstrip("/")

    if (
        domain == "linkedin.com"
        or domain.endswith(".linkedin.com")
    ):

        domain = "www.linkedin.com"

        job_match = re.search(
            r"/jobs/view/(?:[^/]*-)?(\d+)$",
            path
        )

        if job_match:

            path = (
                "/jobs/view/"
                + job_match.group(1)
            )

    return urlunparse((

        parsed.scheme,
        domain,
        path,
        "",
        "",
        ""

    ))


def generate_discovery_id(url):

    return hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()[:24]


# ==========================================
# SOURCE IDENTIFICATION
# ==========================================

def identify_source(url):

    domain = (
        urlparse(url).hostname or ""
    ).lower()

    sources = {

        "linkedin.com": "LinkedIn",
        "indeed.com": "Indeed",
        "naukri.com": "Naukri",
        "foundit.in": "Foundit",
        "facebook.com": "Facebook"

    }

    for website, source in sources.items():

        if (
            domain == website
            or domain.endswith("." + website)
        ):

            return source

    return "Website / Other"


# ==========================================
# RESULT CLASSIFICATION
# ==========================================

def identify_result_type(url, title):

    source = identify_source(url)

    path = urlparse(url).path.lower()

    title = title.lower()

    if source == "LinkedIn":

        if "/jobs/view/" in path:

            return "linkedin_individual_job"

        if (
            "/posts/" in path
            or "/feed/update/" in path
        ):

            return "linkedin_hiring_post"

        return "job_listing_page"

    if source == "Indeed":

        if (
            "/viewjob" in path
            or "/job/" in path
        ):

            return "individual_job"

        return "job_listing_page"

    if source == "Naukri":

        if "/job-listings" in path:

            return "individual_job"

        return "job_listing_page"

    if source == "Foundit":

        if "/job/" in path:

            return "individual_job"

        return "job_listing_page"

    if re.search(
        r"\b\d+[\d,]*\+?\s+.*jobs\b",
        title
    ):

        return "job_listing_page"

    if any(
        word in title
        for word in [

            "jobs in india",
            "jobs in kolkata",
            "job vacancies in",
            "latest job openings",
            "job search results"

        ]
    ):

        return "job_listing_page"

    return "potential_individual_lead"


# ==========================================
# AUTOMATIC FILTERING
# ==========================================

def qualify_result(title, description, url):

    text = f"{title} {description}".lower()

    result_type = identify_result_type(
        url,
        title
    )

    if result_type == "job_listing_page":

        return False, "Generic job listing"

    if re.search(
        r"\b(intern|internship|trainee)\b",
        title.lower()
    ):

        return False, "Internship or trainee role"

    if not any(
        keyword in text
        for keyword in RELEVANT_KEYWORDS
    ):

        return False, "Irrelevant requirement"

    has_intent = any(
        keyword in text
        for keyword in INTENT_KEYWORDS
    )

    if (
        not has_intent
        and result_type not in [

            "linkedin_individual_job",
            "individual_job"

        ]
    ):

        return False, "No hiring or outsourcing signal"

    if any(
        keyword in text
        for keyword in [

            "no longer accepting applications",
            "applications closed",
            "job has expired",
            "position has been filled"

        ]
    ):

        return False, "Apparently closed requirement"

    return True, "Potential business lead"


# ==========================================
# DISCOVERY SCORE
# ==========================================

def calculate_score(title, description, url):

    text = f"{title} {description}".lower()

    source = identify_source(url)

    score = 30

    if source == "LinkedIn":

        score += 20

    if any(
        keyword in text
        for keyword in INTENT_KEYWORDS
    ):

        score += 20

    if any(
        keyword in text
        for keyword in OUTSOURCING_KEYWORDS
    ):

        score += 20

    if "kolkata" in text:

        score += 10

    return min(score, 100)


# ==========================================
# SEARCH ENGINE
# ==========================================

def search_query(query):

    for backend in ["bing", "auto"]:

        try:

            results = DDGS(timeout=30).text(

                query,
                max_results=MAX_RESULTS,
                backend=backend,
                timelimit="m"

            )

            valid_results = [

                result
                for result in results

                if result.get("href", "").startswith(
                    ("http://", "https://")
                )

            ]

            if valid_results:

                return valid_results

        except Exception as error:

            print(
                f"Backend {backend} failed: {error}"
            )

            time.sleep(3)

    return []


# ==========================================
# MAIN DISCOVERY ENGINE
# ==========================================

def discover_leads():

    leads = load_existing_leads()

    existing_urls = {

        normalize_url(
            lead.get("source_url", "")
        )

        for lead in leads

    }

    new_leads = []

    rejected = Counter()

    print("=" * 60)
    print("ALWAYSDIGIMEDIA LLP")
    print("AI SALES AGENT V3")
    print("LINKEDIN-FIRST LEAD DISCOVERY")
    print("=" * 60)

    print(f"Existing leads: {len(leads)}")
    print(f"Total queries: {len(SEARCH_QUERIES)}")
    print(f"LinkedIn queries: {len(LINKEDIN_QUERIES)}")

    for index, query in enumerate(
        SEARCH_QUERIES,
        1
    ):

        print(
            f"\n[{index}/{len(SEARCH_QUERIES)}]"
        )

        print(f"Searching: {query}")

        results = search_query(query)

        added = 0

        for result in results:

            title = result.get("title", "")

            description = result.get("body", "")

            original_url = result.get("href", "")

            normalized_url = normalize_url(
                original_url
            )

            if not normalized_url:

                rejected["Invalid URL"] += 1

                continue

            if normalized_url in existing_urls:

                rejected["Duplicate"] += 1

                continue

            approved, reason = qualify_result(

                title,
                description,
                original_url

            )

            if not approved:

                rejected[reason] += 1

                continue

            score = calculate_score(

                title,
                description,
                original_url

            )

            lead = {

                "discovery_id": generate_discovery_id(
                    normalized_url
                ),

                "title": title,

                "description": description,

                "source_url": original_url,

                "normalized_url": normalized_url,

                "source": identify_source(
                    original_url
                ),

                "result_type": identify_result_type(
                    original_url,
                    title
                ),

                "search_query": query,

                "discovered_at": datetime.now(
                    timezone.utc
                ).isoformat(),

                "company_name": "",

                "industry": "",

                "website": "",

                "email": "",

                "lead_score": score,

                "status": "pending_ai_analysis"

            }

            existing_urls.add(normalized_url)

            new_leads.append(lead)

            added += 1

        print(f"Search results: {len(results)}")
        print(f"New potential leads: {added}")

        if added:

            save_leads(leads + new_leads)

        time.sleep(SEARCH_DELAY)

    all_leads = leads + new_leads

    save_leads(all_leads)

    source_counts = Counter(

        lead.get("source", "Unknown")

        for lead in new_leads

    )

    print("\n" + "=" * 60)
    print("DISCOVERY SUMMARY")
    print("=" * 60)

    print(f"Previous leads: {len(leads)}")

    print(f"New leads: {len(new_leads)}")

    print(f"Total saved leads: {len(all_leads)}")

    print("\nNEW LEADS BY SOURCE")

    for source, count in source_counts.most_common():

        print(f"{source}: {count}")

    print("\nFILTERED RESULTS")

    for reason, count in rejected.most_common():

        print(f"{reason}: {count}")

    print(f"\nSaved to: {OUTPUT_FILE}")

    print("LEAD DISCOVERY COMPLETED")

    return all_leads


if __name__ == "__main__":

    discover_leads()