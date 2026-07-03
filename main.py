"""
Daily job: re-scrape OptiSigns Help Center, detect new/updated articles via
content hash, and upload only the delta to the Gemini File Search Store.

Delta detection strategy:
    Each uploaded document stores a SHA-256 hash of its cleaned markdown
    content in Gemini's `custom_metadata` (key="content_hash"). On every run
    we re-read that metadata directly from the store (no external database
    or file needed -- important because this runs as an ephemeral container
    on a daily cron job with no persistent disk).

    For every scraped article:
        - slug not found in store          -> ADDED    (upload new doc)
        - slug found, hash differs         -> UPDATED   (delete old doc, upload new)
        - slug found, hash identical       -> SKIPPED   (no API call)
        - conversion/upload error          -> FAILED    (logged, job continues)
"""
import hashlib
import logging
import os
import sys

from dotenv import load_dotenv

from src.scraper import ZendeskScraper
from src.markdown_converter import MarkdownConverter
from src.utils import slugify
from src.gemini_manager import GeminiManager, _strip_base64_images

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("daily_job")

STORE_NAME_FILE = ".store_name"
STORE_DISPLAY_NAME = "optisigns-kb"


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def get_or_create_manager() -> GeminiManager:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        logger.error("Missing GEMINI_API_KEY env var")
        sys.exit(1)

    manager = GeminiManager(api_key)

    # Prioritize STORE_NAME from env var (ideal for cloud/cron jobs without 
    # persistent storage to read .store_name between runs). 
    # Fallback to local file if env var is missing (typical for dev environment).
    store_name = os.getenv("STORE_NAME")
    if not store_name and os.path.exists(STORE_NAME_FILE):
        with open(STORE_NAME_FILE) as f:
            store_name = f.read().strip()

    if store_name:
        logger.info(f"Using existing store: {store_name}")
        manager.get_store(store_name)
    else:
        manager.create_store(STORE_DISPLAY_NAME)
        logger.info(
            f"Created new store: {manager.store.name}\n"
            f"IMPORTANT: set this as STORE_NAME env var on your cron job "
            f"so future runs reuse it instead of creating a new store each day."
        )
        with open(STORE_NAME_FILE, "w") as f:
            f.write(manager.store.name)

    return manager


def main():
    load_dotenv()

    scraper = ZendeskScraper()
    converter = MarkdownConverter()
    manager = get_or_create_manager()

    logger.info("Re-scraping OptiSigns Help Center...")
    articles = scraper.get_all_articles()
    logger.info(f"Total articles fetched: {len(articles)}")

    logger.info("Loading existing content-hash manifest from the store...")
    existing = manager.get_content_hash_map()
    logger.info(f"Store currently has {len(existing)} documents")

    added = updated = skipped = failed = 0

    for article in articles:
        title = article.get("title", "")
        body = article.get("body", "")
        article_id = article.get("id")

        try:
            markdown = converter.convert(body)

            if not markdown.strip():
                logger.info(f"Skip empty article: {title}")
                skipped += 1
                continue

            slug = slugify(title)
            cleaned = _strip_base64_images(markdown)
            new_hash = _content_hash(cleaned)

            prev = existing.get(slug)

            if prev is None:
                manager.upsert_document(slug, cleaned, new_hash, article_id)
                logger.info(f"+ ADDED   {slug}")
                added += 1

            elif prev["hash"] != new_hash:
                # Hash differs (or prev["hash"] is None because legacy docs lacked metadata)
                # -> Trigger update: delete old version, upload new version
                manager.delete_document(prev["doc_name"])
                manager.upsert_document(slug, cleaned, new_hash, article_id)
                logger.info(f"~ UPDATED {slug}")
                updated += 1

            else:
                logger.info(f"= SKIPPED {slug} (unchanged)")
                skipped += 1

        except Exception as e:
            logger.error(f"x FAILED  {title!r} -> {e}")
            failed += 1

    logger.info("=" * 60)
    logger.info(
        f"DELTA SUMMARY — added: {added}, updated: {updated}, "
        f"skipped: {skipped}, failed: {failed}"
    )
    logger.info("=" * 60)

    if failed > 0:
        # Exit with non-zero code so the job status shows as "failed" on the 
        # cron dashboard, making it easier to notice that logs need checking.
        sys.exit(1)


if __name__ == "__main__":
    main()