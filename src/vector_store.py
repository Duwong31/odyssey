from openai import OpenAI

class VectorStoreManager:

    def __init__(self):
        self.client = OpenAI()

    def create_vector_store(self, name: str):
        vector_store = self.client.vector_stores.create(
            name=name
        )

        print(f"Vector Store created: {vector_store.id}")

        return vector_store