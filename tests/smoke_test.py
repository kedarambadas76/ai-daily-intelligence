import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import settings, setup_logging

setup_logging()
log = logging.getLogger("smoke_test")

DOCS = [
    "ChromaDB is an open-source vector database used to store embeddings for semantic search.",
    "APScheduler is a Python library for running jobs on a cron-like schedule.",
    "Ollama lets you run large language models locally through an HTTP API.",
]
QUESTION = "Which tool helps me run an LLM on my own laptop?"


def check_ollama():
    import ollama
    installed = [m.model for m in ollama.list().models]
    log.info("Ollama models installed: %s", installed)
    if not any(m.startswith(settings.ollama_model) for m in installed):
        raise RuntimeError(f"Model '{settings.ollama_model}' not pulled. Run: ollama pull {settings.ollama_model}")


def embed(texts):
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(settings.embedding_model)
    vectors = model.encode(texts, normalize_embeddings=True)
    log.info("Embedding shape: %s", vectors.shape)
    return model, vectors


def store_and_search(model, vectors):
    import chromadb
    client = chromadb.PersistentClient(path=str(settings.chroma_path))
    col = client.get_or_create_collection("smoke_test")
    col.upsert(
        ids=[f"doc{i}" for i in range(len(DOCS))],
        embeddings=vectors.tolist(),
        documents=DOCS,
    )
    q_vec = model.encode([QUESTION], normalize_embeddings=True).tolist()
    result = col.query(query_embeddings=q_vec, n_results=1)
    best_doc, distance = result["documents"][0][0], result["distances"][0][0]
    log.info("Retrieved (distance %.3f): %s", distance, best_doc)
    return best_doc


def ask_llm(context):
    import ollama
    prompt = (
        "Answer using ONLY the context. If the context doesn't contain the answer, say so.\n\n"
        f"Context: {context}\n\nQuestion: {QUESTION}"
    )
    start = time.time()
    resp = ollama.chat(
        model=settings.ollama_model,
        messages=[{"role": "user", "content": prompt}],
        options={"temperature": 0},
    )
    log.info("LLM answer (%.1fs): %s", time.time() - start, resp.message.content)


if __name__ == "__main__":
    log.info("Smoke test starting...")
    try:
        check_ollama()
        model, vectors = embed(DOCS)
        context = store_and_search(model, vectors)
        ask_llm(context)
        log.info("ALL CHECKS PASSED")
    except Exception:
        log.exception("Smoke test failed")
        sys.exit(1)