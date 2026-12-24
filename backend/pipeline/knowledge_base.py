import os
import re

import chromadb
from openai import OpenAI
from sentence_transformers import SentenceTransformer

from . import prompts, usage_store

_MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"

_model = None
_collection = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(_MODEL_NAME)
    return _model


def _get_collection():
    global _collection
    if _collection is None:
        client = chromadb.PersistentClient(path=os.getenv("CHROMA_DIR", "chroma_data"))
        _collection = client.get_or_create_collection("notulis_kb", metadata={"hnsw:space": "cosine"})
    return _collection


_KIND_PREFIX = {
    "executive_summary": "Ringkasan rapat",
    "key_decision": "Keputusan rapat",
}
_META_WORDS = {w for label in _KIND_PREFIX.values() for w in re.findall(r"[\w]+", label.lower())}


def _chunks_for(summary: dict) -> list[tuple[str, str]]:
    chunks = []
    for paragraph in (summary.get("executive_summary") or "").split("\n\n"):
        if paragraph.strip():
            chunks.append(("executive_summary", paragraph.strip()))
    for decision in summary.get("key_decisions") or []:
        chunks.append(("key_decision", decision))
    return chunks


def remove_meeting(meeting_id: str) -> None:
    _get_collection().delete(where={"meeting_id": meeting_id})


def index_meeting(meeting_id: str, summary: dict) -> None:
    chunks = _chunks_for(summary)
    collection = _get_collection()
    collection.delete(where={"meeting_id": meeting_id})
    if not chunks:
        return

    ids = [f"{meeting_id}:{kind}:{i}" for i, (kind, _) in enumerate(chunks)]
    texts = [text for _, text in chunks]
    metadatas = [{"meeting_id": meeting_id, "kind": kind} for kind, _ in chunks]
    to_embed = [f"{_KIND_PREFIX.get(kind, kind)}: {text}" for kind, text in chunks]
    embeddings = _get_model().encode(to_embed).tolist()
    collection.upsert(ids=ids, embeddings=embeddings, documents=texts, metadatas=metadatas)


_STOPWORDS = {
    "yang", "akan", "dengan", "untuk", "dari", "pada", "adalah", "dan", "atau",
    "ini", "itu", "dia", "ia", "saya", "kami", "kita", "kamu", "anda", "mereka",
    "juga", "saat", "karena", "oleh", "para", "tidak", "bisa", "dapat", "sudah",
    "belum", "masih", "agar", "jika", "kalau", "tanpa", "dalam", "atas", "bagi",
    "tentang", "sebagai", "seperti", "lebih", "sangat", "hanya", "saja", "ada",
    "bukan", "semua", "setiap", "antara", "sebelum", "sesudah", "setelah",
    "hingga", "sampai", "mulai", "terus", "lain", "baru", "lama", "banyak",
}


def _lexical_boost(query: str, text: str) -> float:
    words = {w for w in re.findall(r"[\w]+", query.lower()) if len(w) >= 4 and w not in _STOPWORDS and w not in _META_WORDS}
    matched = sum(1 for w in words if re.search(rf"\b{re.escape(w)}\b", text.lower()))
    return min(0.3, matched * 0.15)


def search(query: str, meeting_ids: list[str], top_k: int = 5) -> list[dict]:
    collection = _get_collection()
    if not meeting_ids or collection.count() == 0:
        return []
    query_embedding = _get_model().encode([query]).tolist()
    candidate_k = min(top_k * 4, collection.count())
    result = collection.query(
        query_embeddings=query_embedding,
        n_results=candidate_k,
        where={"meeting_id": {"$in": meeting_ids}},
    )

    _FLOOR, _CEIL = 0.2, 0.6

    matches = []
    for i in range(len(result["ids"][0])):
        distance = result["distances"][0][i]
        text = result["documents"][0][i]
        raw = max(0.0, 1.0 - distance)
        blended = min(1.0, raw + _lexical_boost(query, text))
        if blended < _FLOOR:
            continue
        similarity = min(1.0, (blended - _FLOOR) / (_CEIL - _FLOOR))
        matches.append(
            {
                "meeting_id": result["metadatas"][0][i]["meeting_id"],
                "kind": result["metadatas"][0][i]["kind"],
                "text": text,
                "distance": distance,
                "similarity": similarity,
            }
        )
    matches.sort(key=lambda m: m["similarity"], reverse=True)
    return matches[:top_k]


def answer(query: str, results: list[dict]) -> str | None:
    if not results:
        return None
    context = "\n".join(f"[{r['meeting_title']}] {r['text']}" for r in results)
    try:
        client = OpenAI()
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": prompts.KB_ANSWER},
                {"role": "user", "content": f"Excerpts:\n{context}\n\nQuestion: {query}"},
            ],
        )
        try:
            usage_store.log_usage(None, "kb_answer", "gpt-4o-mini", response.usage)
        except Exception as e:
            print(f"[usage_store] failed to log kb_answer usage: {e}")
        return response.choices[0].message.content
    except Exception as e:
        print(f"[knowledge_base] failed to synthesize answer: {e}")
        return None
