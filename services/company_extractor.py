import time

from ddgs import DDGS
from urllib.parse import urlparse


BLOCKED_DOMAINS = [
    "linkedin.com",
    "indeed.com",
    "naukri.com",
    "foundit.in",
    "facebook.com",
    "instagram.com",
    "glassdoor.com",
    "internshala.com",
    "youtube.com",
    "justdial.com",
    "ambitionbox.com",
    "wikipedia.org",
    "shine.com",
    "simplyhired.co.in",
    "bebee.com",
    "tender247.com",
    "thecompanycheck.com",
    "zaubacorp.com",
    "jobaaj.com",
    "jobsora.com",
    "goodfirms.co",
    "crunchbase.com",
    "indiamart.com"
]


def is_blocked_domain(domain):

    domain = domain.lower()

    return any(
        domain == blocked
        or domain.endswith("." + blocked)
        for blocked in BLOCKED_DOMAINS
    )


def find_website_candidates(company_name):

    company_name = company_name.strip()

    if not company_name:
        return []

    query = f"{company_name} official website India"

    print(f"Searching website: {company_name}")

    candidates = []
    seen_domains = set()

    for backend in ["bing", "auto"]:

        try:

            results = DDGS(timeout=30).text(
                query,
                max_results=10,
                backend=backend
            )

            for result in results:

                url = result.get("href", "")

                if not url.startswith(
                    ("https://", "http://")
                ):
                    continue

                parsed = urlparse(url)

                domain = parsed.hostname or ""

                domain = domain.lower().removeprefix(
                    "www."
                )

                if not domain:
                    continue

                if is_blocked_domain(domain):
                    continue

                if domain in seen_domains:
                    continue

                seen_domains.add(domain)

                website = (
                    f"{parsed.scheme}://{parsed.netloc}"
                )

                candidates.append({
                    "website": website,
                    "title": result.get("title", ""),
                    "description": result.get("body", ""),
                    "source_url": url
                })

                if len(candidates) >= 3:
                    break

            if candidates:
                break

        except Exception as error:

            print(
                f"Search backend {backend} failed: {error}"
            )

            time.sleep(3)

    return candidates


if __name__ == "__main__":

    company = input("Enter company name: ")

    results = find_website_candidates(company)

    if not results:

        print("No website candidates found.")

    else:

        for index, result in enumerate(results, 1):

            print(f"\nCandidate {index}")
            print(f"Website: {result['website']}")
            print(f"Title: {result['title']}")
            print(f"Description: {result['description']}")