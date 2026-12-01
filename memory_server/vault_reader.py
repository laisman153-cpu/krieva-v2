"""Pembaca api_vault.json dengan model yang sudah diverifikasi."""
import json
from pathlib import Path

VAULT_PATH = Path(__file__).resolve().parent.parent / "api_vault.json"

# Model final (sudah diverifikasi bisa dipanggil)
CHAT_MODEL      = "gemini-3.5-flash"
PRM_MODEL       = "gemini-3.5-flash-lite"
GRAPH_MODEL     = "gemini-3.5-flash"
GROQ_GRAPH_MODEL = "openai/gpt-oss-120b"
EMBEDDING_MODEL = "gemini-embedding-001"


def _load():
    if not VAULT_PATH.exists():
        return {}
    try:
        return json.loads(VAULT_PATH.read_text())
    except Exception:
        return {}


def get_gemini_key():
    """Ambil key Gemini pertama yang ada."""
    vault = _load()
    gemini = vault.get("Gemini", [])
    if not gemini:
        return None
    return gemini[0]["key"]


def get_config():
    """Return dict berisi provider, key, dan 3 model final."""
    return {
        "provider": "Gemini",
        "key": get_gemini_key(),
        "chat_model": CHAT_MODEL,
        "prm_model": PRM_MODEL,
        "graph_model": GRAPH_MODEL,
        "groq_graph_model": GROQ_GRAPH_MODEL,
        "groq_graph_key": get_groq_key("graph"),
        "gemini_graph_keys": get_gemini_keys("graph"),
        "embedding_model": EMBEDDING_MODEL,
    }


if __name__ == "__main__":
    cfg = get_config()
    if cfg["key"]:
        print(f"✅ Provider : {cfg['provider']}")
        print(f"✅ Key      : {cfg['key'][:15]}...")
        print(f"✅ Chat     : {cfg['chat_model']}")
        print(f"✅ PRM      : {cfg['prm_model']}")
        print(f"✅ Embedding: {cfg['embedding_model']}")
    else:
        print("❌ Key Gemini tidak ditemukan di vault")


def get_groq_key(category="graph"):
    """Ambil key Groq berdasarkan kategori (use_for='chat' atau 'graph')."""
    vault = _load()
    groq = vault.get("Groq", [])
    for k in groq:
        if k.get("use_for") == category:
            return k["key"]
    # Fallback: key pertama Groq
    return groq[0]["key"] if groq else None


def get_gemini_keys(category="chat"):
    """
    Mengambil key Gemini berdasarkan kategori ('prm', 'embedding', 'chat').
    Key tanpa tag use_for dianggap berlaku untuk semua (both).
    """
    vault = _load()
    result = []
    for k in vault.get("Gemini", []):
        use_for = k.get("use_for")
        # Jika tidak ada tag, atau tag 'both', atau tag sesuai kategori
        if use_for is None or use_for == "both" or use_for == category:
            result.append(k["key"])
    return result
