import requests
import time

# Format: (Query Pertanyaan, List ID Memori yang seharusnya muncul)
TEST_CASES = [
    ("Siapa nama bos saya?", ["b131604f"]),
    ("Di kota mana proyek Krieva berada?", ["b131604f"]),
    ("Apa kelebihan Python?", ["f843d99e", "125f75a4"])
]

SERVER_URL = "http://127.0.0.1:3111/recall"

def hitung_mrr(hasil_ids, kunci_jawaban_ids):
    """Menghitung Mean Reciprocal Rank (MRR)"""
    for i, mid in enumerate(hasil_ids):
        if mid in kunci_jawaban_ids:
            return 1.0 / (i + 1)
    return 0.0

def jalankan_evaluasi():
    print("="*60)
    print("📊 EVALUASI SISTEM MEMORI (BASELINE)")
    print("="*60)
    
    total_mrr = 0
    total_recall = 0
    
    for query, kunci in TEST_CASES:
        print(f"\n🔍 Query: '{query}'")
        print(f"   Kunci Jawaban ID: {kunci}")
        
        try:
            r = requests.get(SERVER_URL, params={"query": query}, timeout=10)
            hasil = r.json()
            
            if isinstance(hasil, list):
                hasil_ids = [m.get('id') for m in hasil]
                print(f"   Hasil Recall (Top {len(hasil_ids)}): {hasil_ids}")
                
                # Cek Recall (Apakah ada di Top 5?)
                recall = 1 if any(mid in kunci for mid in hasil_ids) else 0
                # Cek MRR
                mrr = hitung_mrr(hasil_ids, kunci)
                
                total_recall += recall
                total_mrr += mrr
                
                print(f"   Recall: {'✅ LULUS' if recall else '❌ GAGAL'}")
                print(f"   MRR   : {mrr:.2f} (Peringkat {1 if mrr == 1.0 else 'lebih dari 1' if mrr > 0 else 'Tidak ditemukan'})")
            else:
                print(f"   ❌ Gagal: Respons bukan list (mungkin error 500)")
        except Exception as e:
            print(f"   ❌ Error Koneksi: {e}")
            
    print("\n" + "="*60)
    print(f"📈 SKOR AKHIR (Baseline):")
    print(f"   Recall@5 : {total_recall}/{len(TEST_CASES)} ({(total_recall/len(TEST_CASES))*100:.1f}%)")
    print(f"   MRR@5    : {total_mrr/len(TEST_CASES):.2f}")
    print("="*60)

if __name__ == "__main__":
    jalankan_evaluasi()
