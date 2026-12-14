import json
import re
import time
import requests

from pathlib import Path
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup
from urllib.robotparser import RobotFileParser


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

INPUT_FILE = DATA_DIR / "verified_leads.json"
OUTPUT_FILE = DATA_DIR / "contact_leads.json"

USER_AGENT = "ADM-Sales-Agent/1.0"

HEADERS = {
    "User-Agent": USER_AGENT
}

EMAIL_PATTERN = re.compile(
    r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
)

EMAIL_PRIORITIES = {
    "marketing": 100,
    "business": 100,
    "partnerships": 95,
    "enquiry": 90,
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
    "business",
    "enquiry",
    "partnership"
]

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


def get_domain(url):

    domain = urlparse(url).hostname or ""

    return domain.lower().removeprefix("www.")


def same_domain(url, website):

    return get_domain(url) == get_domain(website)


def robots_allowed(url):

    parsed = urlparse(url)

    robots_url = (
        f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    )

    try:

        response = SESSION.get(
            robots_url,
            timeout=10
        )

        if response.status_code == 404:
            return True

        if response.status_code != 200:
            return False

        parser = RobotFileParser()
        parser.parse(response.text.splitlines())

        return parser.can_fetch(USER_AGENT, url)

    except requests.RequestException:
        return False


def fetch_page(url, website):

    if not same_domain(url, website):
        return None

    if not robots_allowed(url):
        print(f"Skipping restricted page: {url}")
        return None

    try:

        response = SESSION.get(
            url,
            timeout=15,
            allow_redirects=False
        )

        if response.status_code != 200:
            return None

        content_type = response.headers.get(
            "Content-Type", ""
        )

        if "text/html" not in content_type.lower():
            return None

        return BeautifulSoup(
            response.text,
            "html.parser"
        )

    except requests.RequestException as e:

        print(f"Website error: {e}")
        return None


def extract_emails(soup, website):

    emails = set()

    if soup is None:
        return emails

    # Extract visible email addresses
    text = soup.get_text(" ", strip=True)

    emails.update(
        EMAIL_PATTERN.findall(text)
    )

    # Extract mailto addresses
    for link in soup.find_all("a", href=True):

        href = link["href"]

        if href.lower().startswith("mailto:"):

            email = href[7:].split("?")[0]

            emails.update(
                EMAIL_PATTERN.findall(email)
            )

    valid_emails = set()
    company_domain = get_domain(website)

    for email in emails:

        email = email.lower().strip()

        local_part, domain = email.rsplit("@", 1)

        # Only accept company-domain email addresses
        if not (
            domain == company_domain
            or domain.endswith("." + company_domain)
        ):
            continue

        # Only accept business role addresses
        if local_part not in EMAIL_PRIORITIES:
            continue

        valid_emails.add(email)

    return valid_emails


def discover_contact_pages(soup, website):

    pages = set()

    if soup is None:
        return pages

    for link in soup.find_all("a", href=True):

        href = link["href"]

        text = link.get_text(
            " ", strip=True
        ).lower()

        url = urljoin(website, href)

        if urlparse(url).scheme not in [
            "http", "https"
        ]:
            continue

        if not same_domain(url, website):
            continue

        if any(
            keyword in text
            or keyword in urlparse(url).path.lower()
            for keyword in CONTACT_KEYWORDS
        ):

            pages.add(url.split("#")[0])

    return pages


def find_business_emails(website):

    discovered = {}

    print(f"Scanning: {website}")

    homepage = fetch_page(
        website,
        website
    )

    for email in extract_emails(homepage, website):

        discovered[email] = website

    contact_pages = discover_contact_pages(
        homepage,
        website
    )

    # Add common contact page URLs
    for path in [
        "/contact",
        "/contact-us",
        "/about-us"
    ]:

        contact_pages.add(
            urljoin(website, path)
        )

    # Limit website requests
    for page in sorted(contact_pages)[:5]:

        print(f"Checking: {page}")

        time.sleep(3)

        soup = fetch_page(page, website)

        for email in extract_emails(soup, website):

            discovered[email] = page

    results = []

    for email, source_url in discovered.items():

        local_part = email.split("@")[0]

        results.append({
            "email": email,
            "priority": EMAIL_PRIORITIES.get(
                local_part, 0
            ),
            "source_url": source_url
        })

    results.sort(
        key=lambda x: x["priority"],
        reverse=True
    )

    return results


def process_leads():

    if not INPUT_FILE.exists():

        print("ERROR: enriched_leads.json not found.")
        return []

    with open(INPUT_FILE, "r", encoding="utf-8") as file:

        leads = json.load(file)

    processed = []
    email_cache = {}

    print("=" * 60)
    print("ALWAYSDIGIMEDIA LLP")
    print("BUSINESS EMAIL DISCOVERY ENGINE")
    print("=" * 60)

    for index, lead in enumerate(leads, 1):

        company = lead.get("company_name", "")
        website = lead.get("website", "")

        print(f"\n[{index}/{len(leads)}] {company}")

        lead["email"] = ""
        lead["email_candidates"] = []
        lead["email_verified"] = False

        if not (
            website
            and lead.get("website_verified")
            and lead.get("company_verified")
        ):

            lead["status"] = "verification_required"

            print("Company or website verification required")

            processed.append(lead)
            continue

        domain = get_domain(website)

        if domain in email_cache:

            emails = email_cache[domain]

        else:

            emails = find_business_emails(website)

            email_cache[domain] = emails

        lead["email_candidates"] = emails

        if emails:

            lead["email"] = emails[0]["email"]
            lead["status"] = "email_review"

            for item in emails:

                print(
                    f"FOUND: {item['email']} "
                    f"| Score: {item['priority']}"
                )

        else:

            lead["status"] = "email_not_found"

            print("No public business email found")

        processed.append(lead)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:

        json.dump(
            processed,
            file,
            indent=4,
            ensure_ascii=False
        )

    found = sum(
        bool(lead.get("email"))
        for lead in processed
    )

    pending = sum(
        lead["status"] == "verification_required"
        for lead in processed
    )

    print("\n" + "=" * 60)
    print("EMAIL DISCOVERY COMPLETED")
    print("=" * 60)

    print(f"Total leads: {len(processed)}")
    print(f"Leads with emails: {found}")
    print(f"Verification pending: {pending}")
    print(f"Saved to: {OUTPUT_FILE}")

    return processed


if __name__ == "__main__":
    process_leads()