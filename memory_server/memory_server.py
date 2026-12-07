from flask import Flask, request, jsonify, render_template
import json, os, uuid, math, re
from collections import Counter
from datetime import datetime

THRESHOLD_SEM = 0.65  # Ambang minimal cosine similarity (Gemini)
import prm_scorer
import vector_search
try:
    import fast_recall  # Jalur cepat opsional (bila tersedia).
except ImportError:
    fast_recall = None
import graph_extractor


def _tokenize(text):
    return re.findall(r"\w+", (text or "").lower())


def _bm25_filter_candidates(query, mem, top_k=50):
    """Filter kandidat BM25-lite (k1=1.5, b=0.75). Return list terurut atau []."""
    if not mem:
        return []
    q_terms = _tokenize(query)
    if not q_terms:
        return []
    docs = [_tokenize(m.get("content", "")) for m in mem]
    N = len(docs)
    avgdl = sum(len(d) for d in docs) / N if N else 0.0
    df = Counter()
    for d in docs:
        for t in set(d):
            df[t] += 1
    k1, b = 1.5, 0.75
    scored = []
    for m, d in zip(mem, docs):
        if not d:
            continue
        tf = Counter(d)
        dl = len(d)
        score = 0.0
        for t in q_terms:
            if t not in tf:
                continue
            idf = math.log(1 + (N - df[t] + 0.5) / (df[t] + 0.5))
            denom = tf[t] + k1 * (1 - b + b * (dl / avgdl if avgdl else 0))
            score += idf * (tf[t] * (k1 + 1)) / denom if denom else 0.0
        if score > 0:
            scored.append((score, m))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [m for _, m in scored[:top_k]]

app = Flask(__name__, template_folder='templates')
MEMORY_FILE = "data/memories.json"
KG_FILE = "data/knowledge_graph.json"
AUDIT_LOG = "logs/audit.log"

os.makedirs("data", exist_ok=True)
os.makedirs("logs", exist_ok=True)

def load_json(filepath, default):
    if not os.path.exists(filepath):
        return default
    with open(filepath, "r") as f:
        try: return json.load(f)
        except: return default

def save_json(filepath, data):
    with open(filepath, "w") as f:
        json.dump(data, f, indent=2)

def log_audit(action, details):
    with open(AUDIT_LOG, "a") as f:
        f.write(f"[{datetime.now().isoformat()}] {action} - {details}\n")

def dummy_score(text):
    score = 5
    if len(text) > 50: score += 2
    if "proyek" in text.lower() or "krieva" in text.lower(): score += 2
    if "jangan lupa" in text.lower(): score += 1
    return min(score, 10)


from datetime import datetime, timedelta

def run_decay():
    """Menghapus memori sampah yang sudah lama tidak relevan."""
    mem = load_json(MEMORY_FILE, [])
    now = datetime.now()
    kept = []
    deleted = 0
    
    for m in mem:
        try:
            age_days = (now - datetime.fromisoformat(m["timestamp"])).days
        except:
            age_days = 0
            
        score = m.get("score", 5)
        
        # Aturan 1: Skor <= 3 dan umur > 7 hari
        if score <= 3 and age_days > 7:
            deleted += 1
            continue
        # Aturan 2: Skor <= 5 dan umur > 30 hari
        if score <= 5 and age_days > 30:
            deleted += 1
            continue
            
        kept.append(m)
        
    if deleted > 0:
        save_json(MEMORY_FILE, kept)
        log_audit("DECAY", f"Menghapus {deleted} memori sampah.")


@app.route('/remember', methods=['POST'])
def remember():
    data = request.json
    mem = load_json(MEMORY_FILE, [])
    kg = load_json(KG_FILE, {"nodes": [], "edges": []})

    content = data.get("content", "")
    role = data.get("role", "unknown")

    # ─── 1. PRM (WAJIB) ───
    prm_result = prm_scorer.score_memory(content, role)
    score = prm_result.get("score")
    category = prm_result.get("category", "unknown")
    reason = prm_result.get("reason", "")

    if score is None or reason in ("API Fallback", "Fallback: API error", "Fallback: no API key"):
        log_audit("REJECT_PRM", f"PRM gagal: {content[:50]}")
        return jsonify({"status": "rejected", "reason": "PRM failed (limit/error)"}), 503

    # ─── 2. Embedding (WAJIB) ───
    vector = vector_search.get_embedding(content, "RETRIEVAL_DOCUMENT")

    if vector is None:
        log_audit("REJECT_EMB", f"Embedding gagal: {content[:50]}")
        return jsonify({"status": "rejected", "reason": "Embedding failed (limit/error)"}), 503

    new_id = str(uuid.uuid4())[:8]

    # ─── 3. Graph Extraction (OPSIONAL) ───
    # Bersihkan prefix [Catatan ...] SEBELUM ekstraksi
    import re as _re
    content_for_graph = _re.sub(r'^\[[^\]]+\]\s*', '', content)

    has_graph = False
    relations = []
    try:
        relations = graph_extractor.extract_entities(content_for_graph)
        has_graph = bool(relations) and len(relations) > 0
    except Exception as e:
        print(f"[GRAPH] Exception: {e}")

    # Update graph dengan relasi baru
    for rel in relations:
        if rel['source'] not in kg['nodes']: kg['nodes'].append(rel['source'])
        if rel['target'] not in kg['nodes']: kg['nodes'].append(rel['target'])
        edge = {'source': rel['source'], 'relation': rel['relation'], 'target': rel['target']}
        if edge not in kg['edges']: kg['edges'].append(edge)

    # ─── 4. Simpan Memori ───
    new_entry = {
        "id": new_id,
        "timestamp": datetime.now().isoformat(),
        "role": role,
        "content": content,
        "category": category,
        "score": score,
        "reason": reason,
        "version": 1,
        "embedding": vector,
        "has_graph": has_graph,
        "relations": [],
    }

    mem.append(new_entry)
    save_json(MEMORY_FILE, mem)

    # Tambah role & id ke graph
    if role not in kg["nodes"]:
        kg["nodes"].append(role)
    kg["nodes"].append(new_id)
    kg["edges"].append({"source": role, "target": new_id})
    save_json(KG_FILE, kg)

    run_decay()
    log_audit("REMEMBER", f"ID: {new_id}, Score: {score}, Cat: {category}, HasGraph: {has_graph}, Role: {role}")
    return jsonify({"status": "ok", "id": new_id, "score": score, "has_graph": has_graph})


def hitung_skor_efektif(m, now=None):
    """Menggabungkan PRM, recency (umur), dan akses (frekuensi)."""
    if now is None:
        from datetime import datetime
        now = datetime.now()
    try:
        from datetime import datetime as dt
        age_days = (now - dt.fromisoformat(m["timestamp"])).days
    except:
        age_days = 0
    
    # Recency: 1.0 (hari ini) turun ke 0.0 (~365 hari)
    recency = max(0.0, 1.0 - (age_days / 365.0))
    
    # Access frequency: dibatasi maksimal 1.0 (10x akses = penuh)
    access = min(1.0, m.get("access_count", 0) / 10.0)
    
    # PRM: skor 0-10 dinormalisasi jadi 0.0-1.0
    prm = m.get("score", 0) / 10.0
    
    # Formula: 40% PRM + 30% Recency + 30% Access
    return (prm * 0.4) + (recency * 0.3) + (access * 0.3)


@app.route('/recall', methods=['GET'])
def recall():
    query_raw = request.args.get('query', '')
    query = query_raw.lower().strip()
    mem = load_json(MEMORY_FILE, [])

    if not query:
        return jsonify([])

    query_vec = vector_search.get_embedding(query, 'RETRIEVAL_QUERY')
    query_words = set(query.split())

    # 1. FILTER DULU dengan BM25 (dari 447 → ~50 kandidat)
    try:
        if fast_recall is not None:
            candidates = fast_recall.filter_candidates(query, mem, top_k=50)
        else:
            candidates = _bm25_filter_candidates(query, mem, top_k=50)
    except Exception as e:
        print(f"[RECALL] Filter error: {e}; fallback ke memori mentah.")
        candidates = mem[:50]
        log_audit('RECALL_FILTER_FALLBACK', f"Query: '{query}', Error: {e}")
    # Fallback: kalau kandidat terlalu sedikit, tambah memori penting (score >= 7)
    if len(candidates) < 10:
        candidate_ids = {m['id'] for m in candidates}
        important = [m for m in mem if m.get('score', 0) >= 7 and m['id'] not in candidate_ids]
        candidates.extend(important[:20])
    print(f"[RECALL] Query: '{query}' | Kandidat: {len(candidates)}/{len(mem)}")

    # 2. Hitung skor mentah untuk KANDIDAT saja
    for m in candidates:
        mem_vec = m.get('embedding')
        m['_sem'] = vector_search.cosine_similarity(query_vec, mem_vec) if (query_vec and mem_vec) else 0.0
        content_lower = m.get('content', '').lower()
        m['_kw'] = sum(1 for w in query_words if w in content_lower) / len(query_words) if query_words else 0.0
        m['_prm'] = m.get('score', 0) / 10.0

    # 2. Beri Peringkat (Rank) untuk masing-masing metode
    rank_sem = {m['id']: i for i, m in enumerate(sorted(candidates, key=lambda x: x['_sem'], reverse=True))}
    rank_kw  = {m['id']: i for i, m in enumerate(sorted(candidates, key=lambda x: x['_kw'], reverse=True))}
    rank_prm = {m['id']: i for i, m in enumerate(sorted(candidates, key=lambda x: x['_prm'], reverse=True))}

    # 3. Hitung Skor RRF (k=60) + Bobot PRM
    for m in candidates:
        mid = m['id']
        rrf_score = (1.0 / (60 + rank_sem[mid])) + (1.0 / (60 + rank_kw[mid])) + (0.5 * (1.0 / (60 + rank_prm[mid])))
        m['_rrf'] = rrf_score
        m['_effective'] = (rrf_score * 10 * 0.7) + (hitung_skor_efektif(m) * 0.3)

    # 4. Urutkan berdasarkan skor RRF
    # 4. Urutkan berdasarkan skor efektif
    sorted_mem = sorted(candidates, key=lambda x: x.get('_effective', 0), reverse=True)

    # 5. Cek Threshold Relevansi (Anti-Halusinasi)
    top_sem = sorted_mem[0].get('_sem', 0) if sorted_mem else 0.0
    print(f"[RECALL] Query: '{query}' | Top SEM: {top_sem:.4f} | Threshold: {THRESHOLD_SEM}")

    if top_sem < THRESHOLD_SEM:
        log_audit('RECALL_REJECTED', f"Query: '{query}', TopSEM: {top_sem:.4f}")
        return jsonify([])

    results = sorted_mem[:5]

    # 5. Bersihkan field sementara
    for r in results:
        for k in ['_sem', '_kw', '_prm', '_rrf', '_effective']: r.pop(k, None)

    # ─── NOTE: access_count update DIPINDAH ke cron job terpisah ───
    # Alasan: save_json (tulis ulang 447 memori) butuh ~10-14 detik.
    # access_count akan di-update berkala oleh cron, bukan setiap recall.

    log_audit('RECALL_EFFECTIVE', f"Query: '{query}', Found: {len(results)}")
    return jsonify(results)

@app.route('/api/data')
def api_data():
    return jsonify({
        "memories": load_json(MEMORY_FILE, []),
        "graph": load_json(KG_FILE, {"nodes": [], "edges": []})
    })


@app.route('/dashboard')
def dashboard():
    mem = load_json(MEMORY_FILE, [])
    kg = load_json(KG_FILE, {"nodes": [], "edges": []})
    return render_template('dashboard.html', memories=mem, graph=kg)

@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "ok"})


if __name__ == '__main__':

    app.run(host='0.0.0.0', port=3111, debug=True)
