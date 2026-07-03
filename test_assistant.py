
Test assistant · PY
import os
import sys
 
from dotenv import load_dotenv
 
from src.gemini_manager import GeminiManager
 
load_dotenv()
 
SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""
 
 
def load_store_name() -> str:
    if not os.path.exists(".store_name"):
        print("Could not find .store_name — please run `python upload.py` first.")
        sys.exit(1)
 
    with open(".store_name") as f:
        return f.read().strip()
 
 
def print_sources(response):
    metadata = response.candidates[0].grounding_metadata
    if not metadata or not metadata.grounding_chunks:
        return
 
    print("\nSources:")
    seen = set()
    for chunk in metadata.grounding_chunks:
        title = getattr(chunk.retrieved_context, "title", None) if chunk.retrieved_context else None
        uri = getattr(chunk.retrieved_context, "uri", None) if chunk.retrieved_context else None
        key = title or uri
        if key and key not in seen:
            seen.add(key)
            print(f"  - {title or uri}")
 
 
def main():
    store_name = load_store_name()
 
    manager = GeminiManager(os.getenv("GEMINI_API_KEY"))
    manager.get_store(store_name)
 
    print(f"Connected to store: {store_name}")
    print("Type your question and press Enter. Type 'exit' or 'quit' to stop.\n")
 
    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break
 
        if not question:
            continue
 
        if question.lower() in ("exit", "quit"):
            print("Exiting.")
            break
 
        response = manager.ask(question, SYSTEM_PROMPT)
 
        print(f"\nOptiBot: {response.text}")
        print_sources(response)
        print()
 
 
if __name__ == "__main__":
    main()