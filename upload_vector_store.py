from dotenv import load_dotenv
from src.vector_store import VectorStoreManager

load_dotenv()

manager = VectorStoreManager()

vector_store = manager.create_vector_store(
    "OptiSigns Knowledge Base"
)