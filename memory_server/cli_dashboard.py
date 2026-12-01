import json
import os
from datetime import datetime

MEM_FILE = "data/memories.json"
KG_FILE = "data/knowledge_graph.json"
THRESHOLD_SEM = 0.65 # Harus sama dengan di memory_server.py

def load(file):
    if not os.path.exists(file): return []
    try:
        with open(file, "r") as f: return json.load(f)
    except: return []

def show():
    mem = load(MEM_FILE)
    kg = load(KG_FILE)
    edges = kg.get("edges", []) if isinstance(kg, dict) else []
    
    print("="*70)
    print("🏥 KRIEVA CLI DASHBOARD V3 (HEALTH METRICS)")
    print("="*70)
    
    if not mem:
        print("❌ Belum ada memori.")
        return

    # --- 1. Statistik Dasar ---
    high_score = len([m for m in mem if m.get('score', 0) >= 8])
    low_score = len([m for m in mem if m.get('score', 0) <= 3])
    has_vec = len([m for m in mem if m.get('embedding')])
    rel_count = len([e for e in edges if isinstance(e, dict) and 'relation' in e])
    
    # --- 2. Metrik Time-Decay (Prediksi) ---
    now = datetime.now()
    will_be_deleted = 0
    for m in mem:
        try:
            age = (now - datetime.fromisoformat(m["timestamp"])).days
            score = m.get("score", 5)
            if (score <= 3 and age > 7) or (score <= 5 and age > 30):
                will_be_deleted += 1
        except: pass

    print(f"📊 Total Memori      : {len(mem)}")
    print(f"🏆 Prioritas (≥8)    : {high_score}")
    print(f"🔻 Sampah (≤3)       : {low_score}")
    print(f"🧬 Ber-Vektor        : {has_vec} (Siap Semantic Search)")
    print(f"🕸️  Graph Relasi      : {rel_count}")
    print(f"⚙️  Threshold Aktif   : {THRESHOLD_SEM} (Anti-Halusinasi)")
    print(f"🗑️  Prediksi Decay    : {will_be_deleted} memori akan dihapus otomatis")
    print("-" * 70)
    
    # --- 3. Tabel Memori Terbaru ---
    print(f"{'ID':<10} | {'SCORE':<5} | {'ACCESS':<6} | {'CATEGORY':<12} | {'CONTENT'}")
    print("-" * 70)
    for m in reversed(mem[-8:]):
        c = m.get('content', '').replace('\n', ' ')
        c = c[:25] + "..." if len(c) > 25 else c
        print(f"{m.get('id', '-'):<10} | {m.get('score', 0):<5} | {m.get('access_count', 0):<6} | {m.get('category', '-'):<12} | {c}")
    
    print("-" * 70)
    print("🕸️  RELASI GRAPH TERBARU")
    found = 0
    for e in reversed(edges):
        if isinstance(e, dict) and "relation" in e:
            print(f"   {e['source']} --[{e['relation']}]--> {e['target']}")
            found += 1
            if found >= 3: break
    if found == 0:
        print("   (Belum ada relasi)")
    print("="*70)

if __name__ == '__main__':
    show()
