import json
import re
import time

from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse, urljoin, unquote
from collections import Counter

import requests
from bs4 import BeautifulSoup

from ai_company_enricher import (
    is_public_url,
    robots_allowed
)


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

INPUT_FILE = DATA_DIR / "verified_leads.json"
OUTPUT_FILE = DATA_DIR / "contact_leads.json"
HOLD_FILE = DATA_DIR / "contact_hold_leads.json"

DATA_DIR.mkdir(exist_ok=True)

USER_AGENT = "ADM-Sales-Agent/2.0"

MAX_CONTACT_PAGES = 6
REQUEST_DELAY = 3

session = requests.Session()

session.headers.update({
    "User-Agent": USER_AGENT
})


# ==========================================
# EMAIL PRIORITY
# ==========================================

EMAIL_PRIORITIES = {

    "marketing": 100,
    "digitalmarketing": 100,
    "business": 100,
    "partnerships": 95,
    "partnership": 95,
    "enquiry": 90,
    "enquiries": 90,
    "inquiry": 90,
    "info": 85,
    "contact": 85,
    "hello": 80,
    "sales": 75,
    "office": 60,
    "admin": 40

}

CONTACT_KEYWORDS = [

    "contact",
    "about",
    "enquiry",
    "inquiry",
    "business",
    "partnership"

]

EMAIL_PATTERN = re.compile(

    r"[A-Za-z0-9._%+-]+"
    r"@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",

    re.IGNORECASE

)

INTERMEDIARY_KEYWORDS = [

    "recruitment agency",
    "placement consultancy",
    "staffing agency",
    "recruitment services",
    "manpower consultancy",
    "staffing solutions",
    "digital marketing agency",
    "social media marketing agency"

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
# DOMAIN VALIDATION
# ==========================================

def get_domain(url):

    return (
        urlparse(url).hostname or ""
    ).lower().removeprefix("www.")


def same_domain(url1, url2):

    return get_domain(url1) == get_domain(url2)


def valid_email(email, website):

    if not EMAIL_PATTERN.fullmatch(email):
        return False

    local, domain = email.lower().rsplit("@", 1)

    website_domain = get_domain(website)

    if not website_domain:
        return False

    if not (

        domain == website_domain

        or domain.endswith("." + website_domain)

    ):

        return False

    if local not in EMAIL_PRIORITIES:
        return False

    return True


# ==========================================
# FETCH PUBLIC WEBSITE
# ==========================================

def fetch_page(url, website):

    try:

        if not same_domain(url, website):
            return None

        if not is_public_url(url):
            return None

        if not robots_allowed(url):

            print("Access restricted:", url)

            return None

        response = session.get(

            url,
            timeout=15,
            allow_redirects=False

        )

        if response.status_code != 200:
            return None

        content_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        if "text/html" not in content_type:
            return None

        return BeautifulSoup(
            response.text,
            "html.parser"
        )

    except requests.RequestException as error:

        print(f"Request failed: {error}")

        return None


# ==========================================
# BUSINESS EMAIL EXTRACTION
# ==========================================

def extract_emails(soup, website, source_url):

    emails = set()

    # Extract publicly visible mailto links.

    for link in soup.find_all("a", href=True):

        href = link["href"]

        if href.lower().startswith("mailto:"):

            address = unquote(
                href[7:].split("?")[0]
            )

            emails.update(
                EMAIL_PATTERN.findall(address)
            )

    # Remove hidden scripts and styles.

    for tag in soup(
        ["script", "style", "noscript"]
    ):

        tag.decompose()

    visible_text = soup.get_text(
        " ",
        strip=True
    )

    emails.update(
        EMAIL_PATTERN.findall(visible_text)
    )

    results = []

    for email in emails:

        email = email.lower().strip()

        if not valid_email(email, website):
            continue

        local = email.split("@")[0]

        results.append({

            "email": email,

            "priority": EMAIL_PRIORITIES[local],

            "source_url": source_url,

            "publicly_listed": True,

            "domain_match": True,

            "deliverability_verified": False

        })

    return results


# ==========================================
# CONTACT PAGE DISCOVERY
# ==========================================

def discover_contact_pages(soup, website):

    pages = set()

    for link in soup.find_all("a", href=True):

        href = link["href"]

        url = urljoin(website, href)

        url = url.split("#")[0]

        if not url.startswith(
            ("http://", "https://")
        ):

            continue

        if not same_domain(url, website):
            continue

        text = link.get_text(
            " ",
            strip=True
        ).lower()

        path = urlparse(url).path.lower()

        if any(

            keyword in text or keyword in path

            for keyword in CONTACT_KEYWORDS

        ):

            pages.add(url)

    # Fallback common contact pages.

    for path in [

        "/contact",
        "/contact-us",
        "/about",
        "/about-us"

    ]:

        pages.add(
            urljoin(website, path)
        )

    return sorted(

        pages,

        key=lambda url: (

            "contact" not in url.lower(),
            len(url),
            url

        )

    )[:MAX_CONTACT_PAGES]


# ==========================================
# COMPANY TYPE CHECK
# ==========================================

def check_company_type(soup):

    title = (

        soup.title.get_text(
            " ", strip=True
        )

        if soup.title else ""

    )

    headings = " ".join(

        tag.get_text(" ", strip=True)

        for tag in soup.find_all(
            ["h1", "h2"],
            limit=10
        )

    )

    text = (
        title + " " + headings
    ).lower()

    for keyword in INTERMEDIARY_KEYWORDS:

        if keyword in text:

            return False, keyword

    return True, ""


# ==========================================
# AUTOMATIC EMAIL DISCOVERY
# ==========================================

def find_business_emails(website):

    found = {}

    print(f"Checking homepage: {website}")

    homepage = fetch_page(
        website,
        website
    )

    if homepage is None:

        return [], "website_access_failed"

    allowed, reason = check_company_type(
        homepage
    )

    if not allowed:

        return [], f"possible_intermediary: {reason}"

    pages = discover_contact_pages(
        homepage,
        website
    )

    homepage_emails = extract_emails(

        homepage,
        website,
        website

    )

    for item in homepage_emails:

        found[item["email"]] = item

    for page in pages:

        if page.rstrip("/") == website.rstrip("/"):
            continue

        time.sleep(REQUEST_DELAY)

        print(f"Checking: {page}")

        soup = fetch_page(
            page,
            website
        )

        if soup is None:
            continue

        emails = extract_emails(

            soup,
            website,
            page

        )

        for item in emails:

            found.setdefault(
                item["email"],
                item
            )

    results = sorted(

        found.values(),

        key=lambda item: item["priority"],

        reverse=True

    )

    return results, "completed"


# ==========================================
# MAIN PROCESS
# ==========================================

def process_leads():

    if not INPUT_FILE.exists():

        print("Verified leads file missing.")

        return

    leads = load_json(INPUT_FILE, [])

    contacts = []
    held = []

    processed_domains = set()

    print("=" * 60)
    print("ALWAYSDIGIMEDIA LLP")
    print("AUTOMATIC EMAIL DISCOVERY V2")
    print("=" * 60)

    print(f"Total companies: {len(leads)}")

    for index, original in enumerate(leads, 1):

        lead = original.copy()

        company = lead.get(
            "company_name",
            ""
        )

        website = lead.get(
            "website",
            ""
        )

        lead.update({

            "email": "",
            "email_candidates": [],
            "email_verified": False,
            "email_publicly_listed": False,
            "email_domain_matched": False,
            "deliverability_verified": False,
            "outreach_approved": False,
            "contact_mode": "automatic"

        })

        print(f"\n[{index}/{len(leads)}] {company}")

        if not (

            website

            and lead.get("company_verified")

            and lead.get("website_verified")

        ):

            lead["status"] = "company_check_failed"

            held.append(lead)

            continue

        domain = get_domain(website)

        if domain in processed_domains:

            lead["status"] = "duplicate_company"

            held.append(lead)

            continue

        processed_domains.add(domain)

        emails, reason = find_business_emails(
            website
        )

        lead["email_candidates"] = emails

        lead["contact_discovery_reason"] = reason

        if emails:

            best = emails[0]

            lead["email"] = best["email"]

            lead["email_source_url"] = (
                best["source_url"]
            )

            lead["email_priority"] = (
                best["priority"]
            )

            lead["email_publicly_listed"] = True

            lead["email_domain_matched"] = True

            lead["contact_found_at"] = (
                datetime.now().isoformat()
            )

            lead["status"] = (
                "public_business_contact_found"
            )

            contacts.append(lead)

            print(f"EMAIL FOUND: {lead['email']}")

        else:

            lead["status"] = "automatic_contact_hold"

            held.append(lead)

            print(f"HELD: {reason}")

        save_json(OUTPUT_FILE, contacts)
        save_json(HOLD_FILE, held)

    save_json(OUTPUT_FILE, contacts)
    save_json(HOLD_FILE, held)

    print("\n" + "=" * 60)
    print("AUTOMATIC EMAIL DISCOVERY SUMMARY")
    print("=" * 60)

    print(f"Total companies: {len(leads)}")

    print(f"Emails found: {len(contacts)}")

    print(f"Automatic hold: {len(held)}")

    print("Manual verification required: 0")

    print("Emails sent: 0")

    print("\nBUSINESS CONTACTS")

    for lead in contacts:

        print(

            f"{lead['company_name']} | "
            f"{lead['email']} | "
            f"{lead['email_priority']}"

        )

    print(f"\nSaved to: {OUTPUT_FILE}")

    print("EMAIL DISCOVERY COMPLETED")


if __name__ == "__main__":

    process_leads()