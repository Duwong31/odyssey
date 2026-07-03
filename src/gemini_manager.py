import time
from pathlib import Path

from google import genai
from google.genai import types


class GeminiManager:

    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)
        self.store = None

    def create_store(self, display_name: str = "optisigns-kb"):
        self.store = self.client.file_search_stores.create(
            config={"display_name": display_name}
        )
        print(f"Created store: {self.store.name}")
        return self.store

    def get_store(self, store_name: str):
        """Load lại store đã tạo trước đó, dùng store.name (vd: fileSearchStores/xxxxx)"""
        self.store = self.client.file_search_stores.get(name=store_name)
        return self.store

    def upload_directory(self, directory: str, limit: int | None = None):
        if self.store is None:
            raise RuntimeError(
                "No File Search Store loaded. Call create_store() or get_store() first."
            )

        paths = sorted(Path(directory).glob("*.md"))
        if limit is not None:
            paths = paths[-limit:]
        print(f"Found {len(paths)} markdown files")

        uploaded = []

        for path in paths:
            print(f"Uploading {path.name}...")

            operation = self.client.file_search_stores.upload_to_file_search_store(
                file=str(path),
                file_search_store_name=self.store.name,
                config={"display_name": path.name},
            )

            while not operation.done:
                time.sleep(1)
                operation = self.client.operations.get(operation)

            doc_name = operation.response.document_name

            print("  -> uploaded")

            uploaded.append(doc_name)

        print(f"\nUploaded {len(uploaded)} files")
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