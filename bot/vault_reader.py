"""Pembaca api_vault.json dengan model yang sudah diverifikasi."""
import json
from pathlib import Path

import os
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VAULT_PATH = os.path.join(BASE_DIR, 'api_vault.json')

# Model final (sudah diverifikasi bisa dipanggil)
CHAT_MODEL      = "gemini-3.5-flash"
PRM_MODEL       = "gemini-3-flash-preview"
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

def get_chat_providers():
    """Mengembalikan daftar provider yang punya API key chat."""
    with open(VAULT_PATH, 'r') as f:
        data = json.load(f)
    providers = []
    for provider, keys in data.items():
        for k in keys:
            if k.get('use_for') == 'chat' or ('use_for' not in k and k.get('key')):
                if 'model' in k and 'endpoint' in k:
                    providers.append(provider)
                    break
    return providers

def get_chat_config(provider):
    """Mengembalikan (api_key, model, endpoint) untuk provider tertentu."""
    with open(VAULT_PATH, 'r') as f:
        data = json.load(f)
    # Case-insensitive provider lookup
    actual_provider = None
    for key in data.keys():
        if key.lower() == provider.lower():
            actual_provider = key
            break
    if not actual_provider:
        return None, None, None
    for k in data.get(actual_provider, []):
        if k.get('use_for') == 'chat' or ('use_for' not in k and k.get('key')):
            return k.get('key'), k.get('model'), k.get('endpoint')
    return None, None, None
