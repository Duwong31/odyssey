import os

from dotenv import load_dotenv

from src.gemini_manager import GeminiManager

load_dotenv()

manager = GeminiManager(os.getenv("GEMINI_API_KEY"))
limit = int(os.getenv("MAX_ARTICLES", "0"))
from pathlib import Path

if Path(".store_name").exists():

    with open(".store_name") as f:
        store_name = f.read().strip()

    print(f"Using existing store: {store_name}")

    manager.get_store(store_name)

else:

    manager.create_store("optisigns-kb")

    with open(".store_name", "w") as f:
        f.write(manager.store.name)

files = manager.upload_directory("data/markdown", limit=limit if limit > 0 else None)