"""
VECTOR SEARCH — dengan optimasi:
1. Cache embedding query (dict global) — hemat ~2-3 detik
2. Cosine similarity pakai numpy (jika tersedia) — hemat ~0.3 detik
3. Model diambil dari vault_reader.get_config() — fleksibel ganti model
"""
import json, requests, math
from vault_reader import get_config, get_gemini_keys

# ─── CACHE EMBEDDING QUERY ───
_query_cache = {}
_MAX_CACHE = 200

def get_embedding(text, task_type="RETRIEVAL_DOCUMENT"):
    # Cache hanya untuk query
    if task_type == "RETRIEVAL_QUERY" and text in _query_cache:
        return _query_cache[text]

    keys = get_gemini_keys("embedding")
    if not keys: return None

    cfg = get_config()
    model = cfg.get("embedding_model", "gemini-embedding-001")
    payload = {
        "model": f"models/{model}",
        "content": {"parts": [{"text": text}]},
        "taskType": task_type
    }

    for key in keys:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:embedContent?key={key}"
        try:
            r = requests.post(url, json=payload, timeout=15)
            if r.status_code == 200:
                vec = r.json()["embedding"]["values"]
                if task_type == "RETRIEVAL_QUERY":
                    _query_cache[text] = vec
                    if len(_query_cache) > _MAX_CACHE:
                        _query_cache.pop(next(iter(_query_cache)))
                return vec
            elif r.status_code == 429:
                continue
        except Exception:
            continue
    return None

def cosine_similarity(v1, v2):
    if not v1 or not v2: return 0.0
    try:
        import numpy as np
        a = np.array(v1, dtype=np.float32)
        b = np.array(v2, dtype=np.float32)
        na = np.linalg.norm(a)
        nb = np.linalg.norm(b)
        if na == 0 or nb == 0: return 0.0
        return float(np.dot(a, b) / (na * nb))
    except ImportError:
        dot = sum(x * y for x, y in zip(v1, v2))
        na = math.sqrt(sum(x * x for x in v1))
        nb = math.sqrt(sum(y * y for y in v2))
        if na == 0 or nb == 0: return 0.0
        return dot / (na * nb)

def get_cache_size():
    return len(_query_cache)

def clear_cache():
    _query_cache.clear()
