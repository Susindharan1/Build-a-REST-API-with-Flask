"""
news_headlines_scraper.py

Simple Flask app that scrapes headlines from a news site and provides endpoints:
- GET  /         -> brief welcome
- GET  /headlines -> returns latest headlines as JSON
- GET  /health    -> simple liveness check

Run:
    python news_headlines_scraper.py
"""
from flask import Flask, jsonify, request
import requests
from bs4 import BeautifulSoup
from typing import List, Dict
import logging

app = Flask(__name__)

# Configure basic logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Example target - change to a news site that allows scraping (for demo we use example.com-like structure)
# NOTE: Replace TARGET_NEWS_URL with any real news site you want to scrape, respecting site's robots.txt.
TARGET_NEWS_URL = "https://www.bbc.com/news"  # example: BBC News main page

# Helper: scrape headlines from the target site.
def scrape_headlines(url: str, max_items: int = 10) -> List[Dict[str, str]]:
    """
    Scrapes headlines from the provided URL.

    Returns a list of dicts: [{"title": "...", "link": "..."}, ...]
    """
    headlines = []
    try:
        # Use a short timeout and a realistic User-Agent
        headers = {"User-Agent": "Mozilla/5.0 (compatible; NewsScraper/1.0; +https://example.org/bot)"}
        resp = requests.get(url, headers=headers, timeout=8)
        resp.raise_for_status()
        html = resp.text
    except requests.RequestException as e:
        logger.error("Error fetching %s : %s", url, e)
        raise

    try:
        soup = BeautifulSoup(html, "html.parser")

        # Strategy:
        # - Many news sites use <h3> or <h2> for headlines; attempt common selectors
        # - This is best-effort and may need customization per target site
        selectors = [
            "h3",           # common
            "h2",           # common
            "a.gs-c-promo-heading",  # BBC specific example
            "a.storylink",  # other sites
        ]

        seen = set()
        for sel in selectors:
            for tag in soup.select(sel):
                # Get text and link if available
                title = tag.get_text(strip=True)
                link = ""
                # If the tag is an <a>, use href; otherwise, look for parent <a>
                if tag.name == "a":
                    link = tag.get("href", "")
                else:
                    a = tag.find_parent("a")
                    if a and a.has_attr("href"):
                        link = a["href"]

                if not title:
                    continue

                # Normalize relative urls
                if link and link.startswith("/"):
                    # make absolute
                    from urllib.parse import urljoin
                    link = urljoin(url, link)

                key = (title, link)
                if key in seen:
                    continue
                seen.add(key)

                headlines.append({"title": title, "link": link})
                if len(headlines) >= max_items:
                    break
            if len(headlines) >= max_items:
                break

    except Exception as e:
        logger.exception("Error parsing HTML: %s", e)
        raise

    return headlines

@app.route("/")
def index():
    return jsonify({
        "service": "news-headlines-scraper",
        "endpoints": ["/headlines", "/health"],
        "note": "This is a demo scraper. Respect target site's robots.txt and terms."
    })

@app.route("/health")
def health():
    return jsonify({"status": "ok"}), 200

@app.route("/headlines", methods=["GET"])
def headlines():
    """
    GET /headlines
    Optional query params:
        ?max=5   -> limit number of headlines returned (default 10)
        ?url=... -> override target URL (use with caution)
    """
    max_items = 10
    try:
        max_q = request.args.get("max")
        if max_q:
            try:
                max_items = max(1, min(50, int(max_q)))
            except ValueError:
                return jsonify({"error": "Invalid 'max' parameter; must be integer"}), 400

        # allow overriding url via query param for testing, but default to TARGET_NEWS_URL
        url = request.args.get("url") or TARGET_NEWS_URL

        # Prevent obviously unsafe uses (simple guard)
        if not (url.startswith("http://") or url.startswith("https://")):
            return jsonify({"error": "Invalid url parameter"}), 400

        headlines_list = scrape_headlines(url, max_items=max_items)
        return jsonify({"source": url, "count": len(headlines_list), "headlines": headlines_list}), 200
    except requests.RequestException as e:
        return jsonify({"error": "Failed to fetch the remote site", "details": str(e)}), 502
    except Exception as e:
        logger.exception("Unhandled error in /headlines: %s", e)
        return jsonify({"error": "Internal server error", "details": str(e)}), 500

# Run guard to avoid reloader SystemExit when using IDE %runfile
if __name__ == "__main__":
    # When running inside some IDEs (Spyder) the reloader causes the parent process
    # to exit with SystemExit. To avoid that exception when you run interactively, disable reloader.
    # For normal terminal dev use you can set use_reloader=True if you prefer.
    app.run(host="0.0.0.0", port=5000, debug=True, use_reloader=False)
