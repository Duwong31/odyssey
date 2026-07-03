# OptiBot — OptiSigns Support Assistant (Gemini File Search)

OptiBot is a RAG-based customer-support assistant for OptiSigns.com. It
scrapes support articles from Zendesk, converts them to Markdown, embeds
them into a Gemini File Search Store, and answers questions grounded only
in that content. A daily job keeps the knowledge base in sync by uploading
only new/changed articles (delta), not re-uploading everything each time.

## Table of contents

- [Project structure](#project-structure)
- [Setup](#setup)
- [How to run locally](#how-to-run-locally)
- [Chunking strategy](#chunking-strategy-auto)
- [Delta detection & logging](#delta-detection--logging)
- [Daily job (Task 3)](#daily-job-task-3)
- [Link to daily job logs](#link-to-daily-job-logs)
- [Screenshot: assistant answering a sample question](#screenshot-assistant-answering-a-sample-question)

## Project structure

```
project/
├── .env                       # local secrets (not committed)
├── main.py                    # daily job: scrape -> delta detect -> upload
├── upload.py                  # one-off bulk upload (data/markdown/*.md)
├── test_assistant.py          # interactive terminal Q&A against the KB
├── Dockerfile
├── requirements.txt
├── .github/workflows/daily-sync.yml   # (if using GitHub Actions)
├── data/markdown/*.md         # scraped articles saved as markdown (optional/local use)
└── src/
    ├── scraper.py              # ZendeskScraper: pulls articles from Help Center API
    ├── markdown_converter.py   # HTML -> clean Markdown (also strips base64 images)
    ├── file_writer.py          # FileWriter saves processed content as Markdown (.md) files in the data/markdown directory.
    ├── utils.py                 # slugify(title) -> filename-safe slug
    └── gemini_manager.py        # File Search Store client: upload/delta/query/logging
```

## Setup

**1. Requirements**
- Python 3.12+
- A Gemini API key from [aistudio.google.com/api-keys](https://aistudio.google.com/api-keys)

**2. Install dependencies**
```bash
pip install -r requirements.txt
```

**3. Create a `.env` file** in the project root:
```
GEMINI_API_KEY=AIzaSy...
```

**4. (Only for the daily job / main.py) Store reuse**

The daily job needs to reuse the *same* Gemini File Search Store across
runs — otherwise delta detection breaks and every run re-uploads
everything. The store name is resolved in this order:

1. `STORE_NAME` environment variable (used in production / cron jobs,
   since those containers don't keep local files between runs)
2. `.store_name` local file (used for local/dev runs)

On the very first run, if neither exists, a new store is created and its
name is printed in the logs and written to `.store_name`. Copy that value
into `STORE_NAME` on your hosting platform so future scheduled runs reuse
it.

## How to run locally

**One-off bulk upload** (upload everything under `data/markdown/`):
```bash
python upload.py
```

**Interactive Q&A test** (chat with OptiBot in the terminal):
```bash
python test_assistant.py
```

**Run the full daily job manually** (scrape + delta detect + upload,
same code that runs on the schedule):
```bash
python main.py
```

**Run via Docker** (same environment as production):
```bash
docker build -t optibot .
docker run --rm --env-file .env optibot
```

## Chunking strategy: Auto

We let **Gemini decide chunk sizes automatically** — no `chunking_config`
is passed to `upload_to_file_search_store()`. This is the equivalent of
OpenAI Vector Store's `'auto'` chunking strategy.

Why auto instead of a fixed chunk size:

1. **Dynamic Adjustment** — Gemini adjusts chunk size to the content and
   context of each document instead of forcing one fixed size on every file.
2. **Context Preservation** — keeps semantic context inside each chunk,
   which improves the relevance and coherence of search results.
3. **Flexibility** — the 404+ markdown articles vary a lot in length and
   structure (short how-tos, long guides, tables, step lists), so auto
   adapts better than guessing one fixed size upfront.
4. **Efficiency** — automatically-sized chunks avoid wasting tokens on
   chunks that are too large or too small for a given article.

**Trade-off:** Google does not publish the exact chunk size/formula used
by auto mode (unlike OpenAI, which documents its 'auto' behavior in more
detail). Because of this, the chunk counts logged by the scripts are an
**estimate**, computed via `client.models.count_tokens()` against a
reference chunk size (200 tokens, 20 token overlap) — not the literal
number of chunks Gemini created internally.

## Delta detection & logging

Both `upload.py` (bulk) and `main.py` (daily job) log per-file and
aggregate counts. The daily job additionally implements delta detection:

- Each uploaded document stores a **SHA-256 hash** of its cleaned markdown
  content in Gemini's `custom_metadata` (key `content_hash`). This makes
  the File Search Store itself the source of truth for "what's already
  uploaded" — no external database is needed, which matters because the
  daily job runs in an ephemeral container with no persistent disk.
- On every run:
  - slug not in store → **ADDED**
  - slug in store, hash differs → **UPDATED** (old doc deleted with
    `force=True`, new one uploaded)
  - slug in store, hash identical → **SKIPPED** (no API call)
  - conversion/upload error → **FAILED** (logged, job continues)

Sample end-of-run log line:
```
DELTA SUMMARY — added: 0, updated: 2, skipped: 402, failed: 0
```

## Daily job (Task 3)

`main.py` wraps the scraper and uploader into a single job:

1. Re-scrape all articles from the Zendesk Help Center API
2. Convert each to Markdown (base64 images are stripped during conversion)
3. Compare content hash against the store's existing metadata
4. Upload only added/updated articles; skip unchanged ones
5. Log `added / updated / skipped / failed` counts

It is containerized via the included `Dockerfile` and scheduled to run
once per day on **[PLATFORM NAME — e.g. Railway]**, using a cron
expression equivalent to once daily.

**Deployment environment variables:**
| Variable | Description |
|---|---|
| `GEMINI_API_KEY` | Gemini API key (secret) |
| `STORE_NAME` | Existing File Search Store name, set after the first run so subsequent runs reuse it instead of creating a new store |

##  Daily job logs

<!-- TODO: replace with your actual deployment logs link -->
🔗 [Daily job run logs — Railway](/src/assets/logs_result.png)

> If your logs require login to view, attach a text/screenshot export of
> the latest `DELTA SUMMARY` run as an artifact instead, so reviewers
> without access can still verify it.

## Screenshot: assistant answering a sample question

<!-- TODO: replace with an actual screenshot showing test_assistant.py
     answering a real question, citing Article URLs from the docs -->
![OptiBot sample answer](/src/assets/assistant_answer.png)

*Example: asking `test_assistant.py` "How do I add a YouTube video?" and
getting an answer grounded in the uploaded docs, with cited sources.*