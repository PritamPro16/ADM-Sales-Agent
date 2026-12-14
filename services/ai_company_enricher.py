import json
import time
import re
import socket
import ipaddress
import unicodedata

import requests

from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
from collections import Counter
from bs4 import BeautifulSoup

from company_extractor import find_website_candidates


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

DATA_DIR.mkdir(exist_ok=True)

INPUT_FILE = DATA_DIR / "ai_qualified_leads.json"
OUTPUT_FILE = DATA_DIR / "ai_enriched_leads.json"
VERIFIED_FILE = DATA_DIR / "verified_leads.json"
HOLD_FILE = DATA_DIR / "website_hold_leads.json"
CACHE_FILE = DATA_DIR / "website_cache.json"

USER_AGENT = "ADM-Sales-Agent/2.0"

session = requests.Session()
session.headers.update({
    "User-Agent": USER_AGENT
})

MIN_VERIFICATION_SCORE = 85

COMPANY_SUFFIXES = {
    "private", "limited", "pvt", "ltd",
    "llp", "llc", "inc", "corporation",
    "company", "co"
}

GENERIC_WORDS = {
    "india", "group", "services", "solutions",
    "international", "the", "and", "of"
}

COMPETITOR_KEYWORDS = [
    "recruitment agency",
    "staffing agency",
    "staffing solutions",
    "recruitment services",
    "talent acquisition agency",
    "manpower consultancy",
    "digital marketing agency",
    "social media marketing agency",
    "advertising agency",
    "creative marketing agency"
]


# ==========================================
# JSON STORAGE
# ==========================================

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


# ==========================================
# TEXT NORMALIZATION
# ==========================================

def normalize_text(text):

    text = unicodedata.normalize(
        "NFKC", str(text or "")
    ).casefold()

    text = re.sub(r"[^\w\s]", " ", text)

    return " ".join(text.split())


def normalize_company(company):

    words = normalize_text(company).split()

    words = [
        word for word in words
        if word not in COMPANY_SUFFIXES
    ]

    return " ".join(words)


def company_keywords(company):

    return [

        word

        for word in normalize_company(company).split()

        if word not in GENERIC_WORDS
        and len(word) >= 3

    ]


# ==========================================
# PUBLIC WEBSITE SAFETY CHECK
# ==========================================

def is_public_url(url):

    try:

        parsed = urlparse(url)

        if parsed.scheme not in ["http", "https"]:
            return False

        if not parsed.hostname:
            return False

        if parsed.username or parsed.password:
            return False

        if parsed.port not in [None, 80, 443]:
            return False

        addresses = socket.getaddrinfo(
            parsed.hostname,
            None
        )

        if not addresses:
            return False

        for address in addresses:

            ip = ipaddress.ip_address(
                address[4][0]
            )

            if not ip.is_global:
                return False

        return True

    except Exception:

        return False


# ==========================================
# ROBOTS.TXT CHECK
# ==========================================

def robots_allowed(url):

    try:

        parsed = urlparse(url)

        robots_url = (
            f"{parsed.scheme}://"
            f"{parsed.netloc}/robots.txt"
        )

        if not is_public_url(robots_url):
            return False

        response = session.get(
            robots_url,
            timeout=10,
            allow_redirects=False
        )

        if response.status_code == 404:
            return True

        if response.status_code != 200:
            return False

        parser = RobotFileParser()

        parser.parse(
            response.text.splitlines()
        )

        return parser.can_fetch(
            USER_AGENT,
            url
        )

    except requests.RequestException:

        return False


# ==========================================
# WEBSITE CONTENT EXTRACTION
# ==========================================

def inspect_website(url):

    try:

        if not is_public_url(url):

            return None, "Invalid or non-public URL"

        if not robots_allowed(url):

            return None, "Robots policy or access restriction"

        response = session.get(

            url,
            timeout=15,
            allow_redirects=False

        )

        if response.status_code != 200:

            return None, (
                f"HTTP status {response.status_code}"
            )

        content_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        if "text/html" not in content_type:

            return None, "Not an HTML website"

        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        title = (
            soup.title.get_text(" ", strip=True)
            if soup.title else ""
        )

        meta = soup.find(
            "meta",
            attrs={"name": "description"}
        )

        description = (
            meta.get("content", "")
            if meta else ""
        )

        site_name = soup.find(
            "meta",
            attrs={"property": "og:site_name"}
        )

        brand = (
            site_name.get("content", "")
            if site_name else ""
        )

        headings = " ".join(

            tag.get_text(" ", strip=True)

            for tag in soup.find_all(
                ["h1", "h2"],
                limit=10
            )

        )

        for tag in soup(
            ["script", "style", "noscript"]
        ):

            tag.decompose()

        body = soup.get_text(
            " ",
            strip=True
        )[:20000]

        return {

            "title": title,
            "description": description,
            "brand": brand,
            "headings": headings,
            "body": body

        }, ""

    except Exception as error:

        return None, str(error)


# ==========================================
# COMPANY MATCHING
# ==========================================

def contains_phrase(text, phrase):

    if not phrase:
        return False

    return (
        f" {phrase} "
        in f" {normalize_text(text)} "
    )


def evaluate_candidate(company, candidate):

    website = candidate.get("website", "")

    result = {

        "website": website,
        "score": 0,
        "verified": False,
        "reason": "",
        "evidence": []

    }

    company_name = normalize_company(company)

    keywords = company_keywords(company)

    if not keywords:

        result["reason"] = "Ambiguous company name"

        return result

    website_data, error = inspect_website(website)

    if not website_data:

        result["reason"] = error

        return result

    score = 10

    evidence = ["Public homepage accessible"]

    domain = (
        urlparse(website).hostname or ""
    ).lower()

    domain_compact = re.sub(
        r"[^a-z0-9]", "", domain
    )

    company_compact = re.sub(
        r"[^a-z0-9]", "", company_name
    )

    search_text = " ".join([

        candidate.get("title", ""),
        candidate.get("description", "")

    ])

    identity_text = " ".join([

        website_data["title"],
        website_data["brand"],
        website_data["headings"]

    ])

    website_text = " ".join([

        identity_text,
        website_data["description"],
        website_data["body"]

    ])

    identity_match = contains_phrase(
        identity_text,
        company_name
    )

    search_match = contains_phrase(
        search_text,
        company_name
    )

    domain_match = (

        len(company_compact) >= 4

        and company_compact in domain_compact

    )

    if identity_match:

        score += 40

        evidence.append(
            "Company name matches website identity"
        )

    if search_match:

        score += 20

        evidence.append(
            "Company name matches search result"
        )

    if domain_match:

        score += 25

        evidence.append(
            "Company name matches website domain"
        )

    if contains_phrase(
        website_text,
        company_name
    ):

        score += 5

        evidence.append(
            "Company name appears on website"
        )

    result["score"] = min(score, 100)

    result["evidence"] = evidence

    competitor_text = normalize_text(

        website_data["title"]
        + " "
        + website_data["description"]
        + " "
        + website_data["headings"]

    )

    for keyword in COMPETITOR_KEYWORDS:

        if keyword in competitor_text:

            result["reason"] = (
                f"Possible intermediary or competitor: "
                f"{keyword}"
            )

            return result

    if (
        score >= MIN_VERIFICATION_SCORE
        and identity_match
        and search_match
        and domain_match
    ):

        result["verified"] = True

        result["reason"] = (
            "Automatic company identity checks passed"
        )

    else:

        result["reason"] = (
            "Insufficient company identity evidence"
        )

    return result


# ==========================================
# AUTOMATIC WEBSITE DISCOVERY
# ==========================================

def verify_company(company, cache):

    company_key = normalize_company(company)

    candidates = cache.get(company_key, [])

    # Reuse existing candidate URLs where available.

    if not candidates:

        candidates = cache.get(
            company.lower(), []
        )

    if not candidates:

        try:

            candidates = (
                find_website_candidates(company)
                or []
            )

            if candidates:

                cache[company_key] = candidates

                save_json(CACHE_FILE, cache)

        except Exception as error:

            print(f"Search error: {error}")

            candidates = []

        time.sleep(5)

    evaluated = []

    for candidate in candidates[:3]:

        website = candidate.get("website", "")

        print(f"Checking: {website}")

        result = evaluate_candidate(
            company,
            candidate
        )

        evaluated.append(result)

        print(
            f"Score: {result['score']} | "
            f"{result['reason']}"
        )

        time.sleep(3)

    evaluated.sort(

        key=lambda item: item["score"],

        reverse=True

    )

    passed = [

        item for item in evaluated

        if item["verified"]

    ]

    # Conflicting official website candidates
    # are held rather than guessed.

    best = passed[0] if len(passed) == 1 else None

    return best, evaluated


# ==========================================
# MAIN ENRICHMENT ENGINE
# ==========================================

def enrich_ai_leads():

    leads = load_json(INPUT_FILE, [])

    cache = load_json(CACHE_FILE, {})

    enriched = []
    verified = []
    held = []

    print("=" * 60)
    print("ALWAYSDIGIMEDIA LLP")
    print("AUTOMATIC WEBSITE VERIFICATION V2")
    print("=" * 60)

    print(f"Total leads: {len(leads)}")

    if not INPUT_FILE.exists():

        print("Input file missing.")

        return

    for index, original_lead in enumerate(
        leads, 1
    ):

        lead = original_lead.copy()

        company = str(
            lead.get("company_name") or ""
        ).strip()

        print(f"\n[{index}/{len(leads)}] {company}")

        lead.update({

            "website": "",
            "website_candidates": [],
            "company_verified": False,
            "website_verified": False,
            "requirement_verified": False,
            "email_verified": False,
            "outreach_approved": False,
            "email": "",
            "verification_score": 0,
            "verification_mode": "automatic",
            "verification_evidence": [],
            "status": "automatic_hold"

        })

        if not company:

            lead["verification_reason"] = (
                "Company name missing"
            )

            held.append(lead)
            enriched.append(lead)

            continue

        if lead.get("priority") not in [
            "HOT", "WARM"
        ]:

            lead["verification_reason"] = (
                "Lead is not eligible"
            )

            held.append(lead)
            enriched.append(lead)

            continue

        best, candidates = verify_company(
            company,
            cache
        )

        lead["website_candidates"] = candidates

        if best:

            lead["website"] = best["website"]

            lead["verification_score"] = best["score"]

            lead["verification_evidence"] = (
                best["evidence"]
            )

            lead["verification_reason"] = (
                best["reason"]
            )

            lead["company_verified"] = True

            lead["website_verified"] = True

            lead["verified_at"] = (
                datetime.now().isoformat()
            )

            lead["status"] = "pending_email_discovery"

            verified.append(lead)

            print("COMPANY IDENTITY CHECK PASSED")

        else:

            lead["verification_reason"] = (
                "No unique, sufficiently supported website"
            )

            held.append(lead)

            print("AUTOMATIC HOLD")

        enriched.append(lead)

    save_json(OUTPUT_FILE, enriched)

    save_json(VERIFIED_FILE, verified)

    save_json(HOLD_FILE, held)

    print("\n" + "=" * 60)
    print("AUTOMATIC VERIFICATION SUMMARY")
    print("=" * 60)

    print(f"Total leads: {len(leads)}")

    print(f"Company identity passed: {len(verified)}")

    print(f"Automatic hold: {len(held)}")

    print("Manual verification required: 0")

    print("\nVERIFIED COMPANY CANDIDATES")

    for lead in verified:

        print(

            f"{lead['company_name']} | "
            f"{lead['website']} | "
            f"Score: {lead['verification_score']}"

        )

    print(f"\nSaved to: {VERIFIED_FILE}")

    print("AUTOMATIC VERIFICATION COMPLETED")


if __name__ == "__main__":

    enrich_ai_leads()