import io
import logging
import re
import time
from pathlib import Path

from google import genai
from google.genai import types
from google.genai import errors as genai_errors

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("gemini_manager")

# --- Chunking strategy: AUTO ---
ASSUMED_AVG_TOKENS_PER_CHUNK = 200
ASSUMED_AVG_OVERLAP_TOKENS = 20

MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 5  # increases after each retry

_BASE64_IMAGE_RE = re.compile(
    r"!\[[^\]]*\]\(data:image/[^;]+;base64,[A-Za-z0-9+/=]+\)"
)


def _strip_base64_images(text: str) -> str:
    return _BASE64_IMAGE_RE.sub("[image removed]", text)


class GeminiManager:

    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)
        self.store = None

    def create_store(self, display_name: str = "optisigns-kb"):
        self.store = self.client.file_search_stores.create(
            config={"display_name": display_name}
        )
        logger.info(f"Created store: {self.store.name}")
        return self.store

    def get_store(self, store_name: str):
        """Load an existing store"""
        self.store = self.client.file_search_stores.get(name=store_name)
        return self.store

    def get_content_hash_map(self) -> dict:
        result = {}
        for doc in self.client.file_search_stores.documents.list(parent=self.store.name):
            if not doc.display_name:
                continue
            slug = doc.display_name[:-3] if doc.display_name.endswith(".md") else doc.display_name

            content_hash = None
            if doc.custom_metadata:
                for meta in doc.custom_metadata:
                    if meta.key == "content_hash":
                        content_hash = meta.string_value
                        break

            result[slug] = {"doc_name": doc.name, "hash": content_hash}
        return result

    def delete_document(self, doc_name: str):
        self.client.file_search_stores.documents.delete(name=doc_name)

    def upsert_document(self, slug: str, cleaned_text: str, content_hash: str, article_id=None):
        """
        Upload 1 document, plus content_hash + article_id in custom_metadata
        in order to compare with delta. Retry when encountering errors.
        """
        last_error = None
        content_bytes = cleaned_text.encode("utf-8")
        display_name = f"{slug}.md"

        custom_metadata = [{"key": "content_hash", "string_value": content_hash}]
        if article_id is not None:
            custom_metadata.append({"key": "article_id", "string_value": str(article_id)})

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                buf = io.BytesIO(content_bytes)
                operation = self.client.file_search_stores.upload_to_file_search_store(
                    file=buf,
                    file_search_store_name=self.store.name,
                    config={
                        "display_name": display_name,
                        "mime_type": "text/markdown",
                        "custom_metadata": custom_metadata,
                    },
                )

                while not operation.done:
                    time.sleep(1)
                    operation = self.client.operations.get(operation)

                doc_name = operation.response.document_name
                doc = self.client.file_search_stores.documents.get(name=doc_name)
                return doc_name, doc

            except genai_errors.ClientError as e:
                last_error = e
                logger.warning(
                    f"  !! Upload error for {display_name} (attempt {attempt}/{MAX_RETRIES}): {e}"
                )
                if attempt < MAX_RETRIES:
                    wait = RETRY_BACKOFF_SECONDS * attempt
                    time.sleep(wait)

        raise last_error

    def _get_already_uploaded_names(self) -> set:
        """
        Skip files that are already uploaded
        """
        names = set()
        for doc in self.client.file_search_stores.documents.list(parent=self.store.name):
            if doc.display_name:
                names.add(doc.display_name)
        return names

    def _estimate_chunk_count(self, text: str) -> int:
        if not text.strip():
            return 0

        result = self.client.models.count_tokens(
            model="gemini-2.5-flash",
            contents=text,
        )
        n_tokens = result.total_tokens

        step = ASSUMED_AVG_TOKENS_PER_CHUNK - ASSUMED_AVG_OVERLAP_TOKENS
        if n_tokens <= ASSUMED_AVG_TOKENS_PER_CHUNK:
            return 1
        return 1 + -(-(n_tokens - ASSUMED_AVG_TOKENS_PER_CHUNK) // step)  # ceil division

    def _upload_one(self, path: Path, cleaned_text: str):
        """
        Upload cleaned content (not original file) via BytesIO,
        retry when encountering errors (network/timeout/400 errors due to content).
        """
        last_error = None
        content_bytes = cleaned_text.encode("utf-8")

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                # Re-create buffer for each attempt as the stream is consumed after the first read
                buf = io.BytesIO(content_bytes) 
                operation = self.client.file_search_stores.upload_to_file_search_store(
                    file=buf,
                    file_search_store_name=self.store.name,
                    config={
                        "display_name": path.name,
                        "mime_type": "text/markdown",
                    },
                )

                while not operation.done:
                    time.sleep(1)
                    operation = self.client.operations.get(operation)

                doc_name = operation.response.document_name
                doc = self.client.file_search_stores.documents.get(name=doc_name)
                return doc_name, doc

            except genai_errors.ClientError as e:
                last_error = e
                logger.warning(
                    f"  !! Upload error for {path.name} (attempt {attempt}/{MAX_RETRIES}): {e}"
                )
                if attempt < MAX_RETRIES:
                    wait = RETRY_BACKOFF_SECONDS * attempt
                    logger.info(f"     Retrying in {wait}s...")
                    time.sleep(wait)

        raise last_error

    def upload_directory(self, directory: str):
        if self.store is None:
            self.create_store()

        paths = sorted(Path(directory).glob("*.md"))
        logger.info(f"Found {len(paths)} markdown files")

        already_uploaded = self._get_already_uploaded_names()
        if already_uploaded:
            logger.info(
                f"Store already has {len(already_uploaded)} pre-existing files -> skipping, "
                f"only uploading missing files."
            )

        uploaded = []
        failed_files = []
        total_bytes = 0
        total_estimated_chunks = 0

        for path in paths:
            if path.name in already_uploaded:
                continue  # resume logic

            raw_text = path.read_text(encoding="utf-8", errors="ignore")
            cleaned_text = _strip_base64_images(raw_text)

            if len(cleaned_text) < len(raw_text):
                removed = len(raw_text) - len(cleaned_text)
                logger.info(
                    f"  (stripped base64 images in {path.name}, "
                    f"reduced by {removed:,} characters)"
                )

            est_chunks = self._estimate_chunk_count(cleaned_text)

            logger.info(f"Uploading {path.name} (~{est_chunks} estimated chunks)...")

            try:
                doc_name, doc = self._upload_one(path, cleaned_text)
            except Exception as e:
                logger.error(f"  -> FAILED after {MAX_RETRIES} attempts: {path.name} | {e}")
                failed_files.append(path.name)
                continue  # do not stop the entire job, continue to the next file

            total_bytes += doc.size_bytes or 0
            total_estimated_chunks += est_chunks

            logger.info(
                f"  -> OK | state={doc.state} | size_bytes={doc.size_bytes} "
                f"| estimated_chunks={est_chunks}"
            )
            uploaded.append(doc_name)

        store = self.client.file_search_stores.get(name=self.store.name)

        logger.info("=" * 60)
        logger.info(
            f"DONE — {len(uploaded)} files uploaded in this session "
            f"(+{len(already_uploaded)} pre-existing), "
            f"~{total_estimated_chunks} chunks embedded (estimated), "
            f"{total_bytes} bytes"
        )
        if failed_files:
            logger.warning(
                f"{len(failed_files)} files failed and were skipped — rerun "
                f"`python upload.py` to automatically retry (without creating a new store): "
                f"{failed_files}"
            )
        logger.info(
            f"Store status -> active: {store.active_documents_count}, "
            f"pending: {store.pending_documents_count}, "
            f"failed: {store.failed_documents_count}"
        )
        logger.info("=" * 60)

        return uploaded

    def ask(self, question: str, system_prompt: str = None):
        response = self.client.models.generate_content(
            model="gemini-2.5-flash",
            contents=question,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                tools=[
                    types.Tool(
                        file_search=types.FileSearch(
                            file_search_store_names=[self.store.name]
                        )
                    )
                ],
            ),
        )
        return response