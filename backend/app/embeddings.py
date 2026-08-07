"""
Embedding computation for test_case dedup (Phase 4). Local model
(sentence-transformers/all-MiniLM-L6-v2, 384-dim) rather than an API --
decision made back in Phase 1 when the embedding column was first added,
to avoid a second rate-limited external dependency alongside the Groq judge
calls, and to keep the project genuinely self-hostable.

Lazy-loaded singleton per process: loading the model is expensive (reads
weights from disk/downloads on first use), so it happens once and is reused
across calls within a process, same pattern as the Groq client singleton in
app/tasks.py.
"""
import threading

_model = None
_model_lock = threading.Lock()

EMBEDDING_DIM = 384  # must match migration 0003's vector(384) column


def get_embedding_model():
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                # Imported lazily -- sentence-transformers is a heavy import
                # (pulls in torch), no reason to pay that cost for code paths
                # that never touch embeddings (e.g. the FastAPI process,
                # which never computes embeddings itself).
                from sentence_transformers import SentenceTransformer

                _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model


def compute_embedding(text: str) -> list[float]:
    """Returns a normalized 384-dim embedding. Normalized specifically so
    pgvector's `<=>` cosine-distance operator behaves as expected against it
    -- an un-normalized embedding would make cosine distance comparisons
    against other normalized vectors meaningless."""
    model = get_embedding_model()
    vector = model.encode(text, normalize_embeddings=True)
    return vector.tolist()


def embedding_text_for_test_case(prompt: str, response: str) -> str:
    """Canonical text to embed for dedup purposes: prompt + response
    combined, not response alone -- two failures with the same wrong answer
    to two different questions are NOT the same failure, and should not be
    deduped against each other."""
    return f"{prompt}\n---\n{response}"