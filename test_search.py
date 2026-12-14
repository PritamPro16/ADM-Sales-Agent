from ddgs import DDGS
import time

backends = [
    "auto",
    "google",
    "bing",
    "duckduckgo",
    "brave",
    "yahoo"
]

query = "social media manager jobs Kolkata"

for backend in backends:

    print(f"\nTesting search engine: {backend}")

    try:
        with DDGS(timeout=30) as ddgs:

            results = list(ddgs.text(
                query,
                max_results=5,
                backend=backend
            ))

            print(f"Results found: {len(results)}")

            for result in results:
                print(result.get("title"))
                print(result.get("href"))

    except Exception as e:
        print(f"FAILED: {e}")

    time.sleep(5)