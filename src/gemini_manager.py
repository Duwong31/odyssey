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
# No chunking_config set -> let Gemini decide (equivalent to 'auto' 
# in OpenAI Vector Store). Google does not publicly disclose the 
# exact default chunking formula, so the chunk count logged below 
# is an ESTIMATE based on reference sizes (200 tokens/chunk, overlap 20).
ASSUMED_AVG_TOKENS_PER_CHUNK = 200
ASSUMED_AVG_OVERLAP_TOKENS = 20

MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 5  # Increases after each retry

# Base64 embedded images like ![](data:image/png;base64,....) provide 
# no value for semantic search (embeddings do not "understand" base64), 
# but they can be extremely long (hundreds of thousands of characters) 
# and have caused mid-upload errors. We strip them before uploading, 
# keeping only the actual text.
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
        """Reload a previously created store (used for resuming, does not create a new one)."""
        self.store = self.client.file_search_stores.get(name=store_name)
        return self.store

    def get_content_hash_map(self) -> dict:
        """
        Reads all existing documents in the store and returns a map:
            { slug (display_name without .md): {"doc_name": ..., "hash": ...} }
        The hash is read from custom_metadata (key='content_hash') written during
        the previous upload job. This serves as a "manifest" for delta detection —
        no separate local file storage is needed, which is ideal for environments 
        like Render Cron Jobs that lack persistent disks.
        Documents without a content_hash (e.g., manual uploads) will have 
        hash=None and will be treated as needing an update in the next run.
        """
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
        # force=True is mandatory: Gemini refuses to delete documents that 
        # are already indexed (have chunks/embeddings) without this flag, 
        # throwing: "400 FAILED_PRECONDITION: Cannot delete non-empty Document".
        self.client.file_search_stores.documents.delete(
            name=doc_name, config={"force": True}
        )

    def upsert_document(self, slug: str, cleaned_text: str, content_hash: str, article_id=None):
        """
        Uploads 1 document, attaching content_hash + article_id to custom_metadata 
        to serve as the basis for delta comparison in future runs. Retries on transient errors.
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
        Queries the store directly to see which files (by display_name) are already present.
        Used for resuming: skips successfully uploaded files from previous runs
        without needing a separate progress file.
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
        Uploads CLEANED content (not the original file) via BytesIO.
        Retries on transient errors (network/timeout/400 errors due to content).
        """
        last_error = None
        content_bytes = cleaned_text.encode("utf-8")

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                # Create a new buffer for each attempt because the stream is consumed after the first read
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
                f"Store already contains {len(already_uploaded)} files -> skipping, "
                f"uploading missing files only."
            )

        uploaded = []
        failed_files = []
        total_bytes = 0
        total_estimated_chunks = 0

        for path in paths:
            if path.name in already_uploaded:
                continue  # Resume: file already exists in store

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
                continue  # Don't stop the whole job, proceed to the next file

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
            f"DONE — {len(uploaded)} files uploaded this session "
            f"(+{len(already_uploaded)} existing), "
            f"~{total_estimated_chunks} chunks embedded this session (estimated), "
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