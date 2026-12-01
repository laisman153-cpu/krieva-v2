import json, requests
from vault_reader import get_config, get_gemini_keys, get_groq_key

def _try_groq(prompt, cfg):
    """Coba Groq untuk Graph. Return list of relations atau None."""
    groq_key = cfg.get("groq_graph_key")
    groq_model = cfg.get("groq_graph_model", "openai/gpt-oss-120b")
    if not groq_key:
        return None
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"}
    payload = {
        "model": groq_model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 4000,
        "temperature": 0.1
    }
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=40)
        if r.status_code == 200:
            resp = r.json()["choices"][0]["message"]["content"]
            resp = resp.replace("```json", "").replace("```", "").strip()
            try:
                data = json.loads(resp)
                if isinstance(data, list):
                    print(f"[GRAPH] ✅ Groq berhasil ({len(data)} relasi)")
                    return data
            except json.JSONDecodeError:
                print(f"[GRAPH] Groq: parse JSON gagal, fallback ke Gemini")
        elif r.status_code == 429:
            print(f"[GRAPH] Groq: 429 (limit), fallback ke Gemini")
        else:
            print(f"[GRAPH] Groq: HTTP {r.status_code}, fallback ke Gemini")
    except Exception as e:
        print(f"[GRAPH] Groq error: {e}, fallback ke Gemini")
    return None


def extract_entities(text):
    """
    Menggunakan LLM untuk mengekstrak entitas dan relasi.
    Return: list of dict [{"source": "...", "relation": "...", "target": "..."}]
    """
    cfg = get_config()
    keys = get_gemini_keys("graph")
    if not keys:
        return []

    model = cfg.get("graph_model", "gemini-3.5-flash")

    prompt = f"""Ekstrak SEMUA relasi sebagai fakta ATOMIK (1 fakta = 1 relasi).
Pecah relasi kompleks menjadi beberapa relasi sederhana yang terhubung.

CONTOH CARA KERJA:
Teks: "Al Isman adalah lead developer di proyek Krieva, dan tinggal di Bandung."
SALAH (digabung): "Al Isman --[adalah lead developer di]--> proyek Krieva"
BENAR (dipecah):
  "Al Isman --[jabatan]--> lead developer"
  "Al Isman --[bekerja_di]--> proyek Krieva"
  "Al Isman --[tinggal_di]--> Bandung"

ATURAN WAJIB:
- Setiap fakta HARUS dipecah jadi relasi atomik.
- Untuk setiap ORANG: ekstrak jabatan, tempat kerja, lokasi, relasi lain secara terpisah.
- relation HARUS snake_case (bekerja_di, jabatan, berbasis_di, dst).
- source & target HARUS entitas spesifik (bukan kata ganti).
- Minimal 10 relasi. Jangan ada entitas terlewat.

TEKS YANG HARUS DIEKSTRAK:
"{text}"

Output HANYA JSON list valid. Tidak ada teks lain.
[{{"source": "...", "relation": "...", "target": "..."}}]"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 8192}
    }

    # ─── COBA GROQ DULU ───
    groq_result = _try_groq(prompt, cfg)
    if groq_result is not None:
        return groq_result

    # ─── FALLBACK KE GEMINI ───
    for key in keys:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        try:
            r = requests.post(url, json=payload, timeout=40)
            if r.status_code == 200:
                resp = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                resp = resp.replace("```json", "").replace("```", "").strip()
                try:
                    data = json.loads(resp)
                    if isinstance(data, list):
                        return data
                except json.JSONDecodeError:
                    print(f"[GRAPH] Gagal parse JSON, coba key berikutnya...")
                    continue
            elif r.status_code == 429:
                print(f"[GRAPH] Key limit (429), mencoba key cadangan...")
                continue
        except Exception as e:
            print(f"[GRAPH] Error: {e}")
            continue
    return []
