import glob
import os

import chromadb

from . import config

POLICY_DIR = os.path.join(os.path.dirname(__file__), "policies")

_client = chromadb.PersistentClient(path=config.CHROMA_PATH)
_collection = _client.get_or_create_collection("kiran_policy")


def _chunk(text: str, size: int = 500, overlap: int = 50):
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start:start + size])
        start += size - overlap
    return chunks


def ingest_policies():
    if _collection.count() > 0:
        return
    documents, ids, metadatas = [], [], []
    for path in sorted(glob.glob(os.path.join(POLICY_DIR, "*.txt"))):
        name = os.path.basename(path)
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        for i, chunk in enumerate(_chunk(text)):
            documents.append(chunk)
            ids.append(f"{name}-{i}")
            metadatas.append({"source": name})
    if documents:
        _collection.add(documents=documents, ids=ids, metadatas=metadatas)


def search_policy(query: str, k: int = 3):
    results = _collection.query(query_texts=[query], n_results=k)
    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    return [{"text": doc, "source": meta.get("source")} for doc, meta in zip(documents, metadatas)]
