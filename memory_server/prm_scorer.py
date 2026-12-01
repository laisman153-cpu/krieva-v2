import json, requests
from vault_reader import get_config, get_gemini_keys

def score_memory(content, role="user"):
    keys = get_gemini_keys("prm")
    if not keys:
        return {"score": 5, "category": "general", "reason": "No API key"}

    model = get_config()["prm_model"]
    
    prompt = f"""
    Anda adalah sistem evaluator memori (Preference Reward Model).
    Evaluasi teks berikut berdasarkan perannya: '{role}'.
    
    TEKS: "{content}"
    
    Berikan skor 1-10. 
    - 1-3: Basa-basi, sapaan, informasi sampah.
    - 4-7: Informasi berguna tapi tidak krusial.
    - 8-10: Fakta penting, instruksi krusial, preferensi user.
    
    Output HANYA JSON valid tanpa markdown:
    {{"score": <int>, "category": "<personal|technical|instruction|smalltalk>", "reason": "<alasan>"}}
    """
    payload = {"contents": [{"parts": [{"text": prompt}]}]}

    for key in keys:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        try:
            r = requests.post(url, json=payload, timeout=15)
            if r.status_code == 200:
                text_resp = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                text_resp = text_resp.replace("```json", "").replace("```", "").strip()
                data = json.loads(text_resp)
                return {
                    "score": int(data.get("score", 5)),
                    "category": data.get("category", "general"),
                    "reason": data.get("reason", "No reason")
                }
            elif r.status_code == 429:
                print(f"[PRM] Key limit (429), mencoba key cadangan...")
                continue
        except Exception as e:
            print(f"[PRM] Error: {e}")
            continue
    
    print("[PRM] Semua key gagal. Memakai skor default.")
    return {"score": 5, "category": "unknown", "reason": "API Fallback"}

if __name__ == "__main__":
    print(score_memory("Test anti-gagal", "user"))
