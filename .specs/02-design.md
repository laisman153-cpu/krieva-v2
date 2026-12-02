# Fase 2 — Design (Desain Teknis)

> Status: **DRAFT (menunggu persetujuan user)**. Fase 3 (Tasks) & Fase 4 (Execution) belum dimulai. Dokumen ini **tidak** mengubah/membuat/menghapus file kode apa pun. Cakupan file yang akan disentuh pada Fase 4 dibatasi pada: `bot/krieva_bot.py`, `bot/mcp_bridge.py`, `memory_server/memory_server.py` (plus modul terkait seperlunya bila tak terhindarkan). Perintah `/project`, `/list`, `/ingest`, `/manual` **harus tetap berjalan**.

Referensi: `.specs/01-requirements.md` (E1–E9, R1–R13, AC1–AC6) yang telah disetujui dengan 6 jawaban user.

---

## 1. Ringkasan Keputusan (menjawab 6 pertanyaan terbuka)

| # | Pertanyaan | Keputusan Desain |
|---|-----------|------------------|
| 1 | Anggaran token | `CONTEXT_TOKEN_BUDGET = 500` token (estimasi `chars/4`) untuk **gabungan preferensi + memori**. Bagi jadi `PREF_BUDGET_TOKENS = 150` dan `RECALL_BUDGET_TOKENS = 350`. Ambil item paling relevan, pangkas teks berlebih sebelum masuk `system_prompt`. |
| 2 | Lokasi `memory.md` | Kanonik: `/workspaces/krieva-v2/memory.md` (root repo). Fallback aman: bila tidak ada/kosong → preferensi = `""`. Muat hanya **ringkasan/preferensi inti** (dipangkas ke `PREF_BUDGET_TOKENS`). |
| 3 | `fast_recall` | Sediakan **jalur recall cepat internal** di `memory_server.py` (BM25-lite) + **fallback aman** ke pencarian standar bila kosong/error. Tidak lagi bergantung pada file `fast_recall.py` yang hilang. |
| 4 | Bug & integrasi | Selaraskan key/endpoint (satu sumber `resolve_provider_config`), `memory_ok = False` default, dan bungkus operasi memori dengan `try/except` agar kegagalan tidak menjatuhkan balasan Telegram. |
| 5 | Adaptasi REA/OpenClaw/AgentMemory | Terapkan alur respons terstruktur (pahami maksud → jawab/tindak langsung → verifikasi/langkah lanjutan seperlunya) + memori selektif ala AgentMemory + gaya agen efisien tanpa membebani prompt. |
| 6 | Cakupan | Hanya 3 file inti + modul terkait seperlunya; jaga perintah lain tetap berfungsi. |

---

## 2. Arsitektur & Alur `proses_sintesis` (target)

```
Pesan Telegram
   │
   ▼
proses_sintesis(update, context, teks_user)
   │  1. deteksi #eksekusi → clean_text
   │  2. ensure koneksi memori (cache TTL, tidak selalu health-check)
   │  3. konteks_memory = bridge.recall(clean_text, limit=3, max_chars=…)  [try/except → ""]
   │  4. preferensi = load_core_preferences(MEMORY_MD_PATH)  [fallback ""]
   │  5. memory_context = build_memory_context(preferensi, konteks_memory)  (≤500 token)
   │  6. system_prompt = KRIEVA_PERSONA.format(memory_context=…) + instruksi alur terstruktur
   │  7. (key, model, endpoint) = resolve_provider_config()  ← konsisten
   │  8. POST endpoint (headers pakai key tsb)  [try/except → pesan error ringkas]
   │  9. remember user (foreground, dict) + remember assistant (thread)  [try/except]
   │ 10. balas via kirim_pesan_panjang (selalu, apa pun status memori)
```

Prinsip: **penyusunan konteks (langkah 3–5) dan penyimpanan (langkah 9) tidak boleh menggagalkan balasan**. Hanya kegagalan API model (langkah 8) yang menghasilkan pesan error eksplisit.

---

## 3. Komponen & Perubahan per File

### 3.1 `bot/krieva_bot.py`

#### 3.1.1 Konstanta baru (modul-level)
```text
CONTEXT_TOKEN_BUDGET   = 500      # total token memori (preferensi + recall)
PREF_BUDGET_TOKENS     = 150      # porsi preferensi
RECALL_BUDGET_TOKENS   = 350      # porsi recall (sisa = 500-150)
CHARS_PER_TOKEN        = 4        # estimasi kasar (Indonesia ~4 char/token)
RECALL_LIMIT           = 3
MEMORY_MD_PATH         = "/workspaces/krieva-v2/memory.md"   # kanonik (E9)
MEMORY_CONN_TTL_SEC    = 30       # cache status koneksi (E6/R10)
```

#### 3.1.2 Fungsi helper baru (modular, tanggung jawab tunggal)
- `estimate_tokens(text: str) -> int` → `len(text) // CHARS_PER_TOKEN` (ceiling).
- `trim_to_budget(text: str, budget_tokens: int) -> str` → potong pada batas kata, tambah `…` bila terpotong; jaga ≤ budget.
- `load_core_preferences(path: str) -> str` → baca `memory.md`; bila tidak ada/kosong/exception → `""`; normalisasi spasi; kembalikan mentah (pemangkasan dilakukan di `build_memory_context`).
- `build_memory_context(preferensi: str, konteks_memory: str) -> str` → susun dalam `CONTEXT_TOKEN_BUDGET`:
  1. Alokasi preferensi ≤ `PREF_BUDGET_TOKENS` (trim).
  2. Sisa budget untuk recall ≤ `RECALL_BUDGET_TOKENS` (trim).
  3. Format: `Preferensi Inti:\n<preferensi>\n\nKonteks Relevan:\n<recall>`; bila salah satu kosong, hilangkan bagiannya.
- `resolve_provider_config() -> tuple[key, model, endpoint]` → baca `get_active_cfg()` sekali; **key, model, endpoint berasal dari provider yang sama** (fix E4). Bila kosong → fallback ke Groq default yang valid.
- `build_structured_instruction(is_eksekusi: bool) -> str` → instruksi alur terstruktur (lihat §5).

#### 3.1.3 Perubahan `proses_sintesis`
- Inisialisasi aman: `memory_ok = False` di awal (fix E5).
- `memory_bridge.connect()` diganti `memory_bridge.connect(force=False)` (cache TTL).
- `konteks_memory` dibungkus `try/except Exception → ""`.
- `preferensi` via `load_core_preferences(MEMORY_MD_PATH)` (bukan `open(BASE_DIR/memory.md)`).
- `memory_context = build_memory_context(preferensi, konteks_memory)`.
- `system_prompt = KRIEVA_PERSONA.format(memory_context=memory_context)` + instruksi terstruktur.
- `key, model, endpoint = resolve_provider_config()`; `headers` dan `payload` **keduanya** memakai `key`/`model`/`endpoint` tsb.
- Blok `remember` dibungkus `try/except`; `remember_result` selalu terdefinisi; `memory_ok = remember_result.get("ok", False)`.
- Path balasan: bila `memory_ok` → prefix `🏮`; bila gagal → prefix `🏮 ⚠️ [Memori ditunda…]`; **tetap balas** (fix E5/R12).
- Pertahankan penanganan error API non-200/JSON invalid (R11) yang sudah ada di `:273-280`.

#### 3.1.4 Yang TIDAK diubah
- `KRIEVA_PERSONA` (teks persona) dipertahankan; hanya `memory_context` yang dibatasi.
- Handler `/project`, `/list`, `/ingest`, `/manual`, `/model`, `model_callback`, `main` tidak diubah perilakunya.

### 3.2 `bot/mcp_bridge.py`

- Tambah cache koneksi: atribut `_last_ok_ts`, `_conn_ttl`; `connect(force=False)` hanya health-check bila `now - _last_ok_ts > TTL` atau `force`. Tetap set `is_connected` akurat (fix E6/R10).
- `recall(query, limit=RECALL_LIMIT, max_chars=…)`:
  - `limit` default 3; `max_chars` diturunkan dari `RECALL_BUDGET_TOKENS * CHARS_PER_TOKEN`.
  - Gabung item lalu `trim` ke `max_chars` (R9).
  - Bungkus `try/except → ""` (jangan pernah lempar exception ke pemanggil).
- `remember(role, content)` tetap mengembalikan dict `{ok,status,reason}` (dipakai `memory_ok`).
- Timeout tetap 3s (connect) / 30s (remember/recall); tidak menambah dependensi.

### 3.3 `memory_server/memory_server.py`

#### 3.3.1 Hilangkan ketergantungan `fast_recall` (fix E1/R8/AC4)
- Ganti `import fast_recall` menjadi:
  - `try: import fast_recall` (bila suatu saat ada) `except ImportError: fast_recall = None`.
- Tambah fungsi internal modular `_bm25_filter_candidates(query, mem, top_k=50) -> list`:
  - Tokenisasi sederhana (`re.findall(r"\w+", lower)`), hitung IDF, skor BM25 (k1=1.5, b=0.75) atas `content`.
  - Urutkan turun, ambil `top_k`.
  - Bila hasil kosong → kembalikan `[]` (pemanggil punya fallback).
- Di `/recall`:
  - `candidates = fast_recall.filter_candidates(...) if fast_recall else _bm25_filter_candidates(...)`.
  - Bungkus dengan `try/except → candidates = mem[:top_k]` (fallback ke memori mentah) + `log_audit`.
  - Pertahankan logika RRF + threshold + `results[:5]` yang ada (tidak mengubah skema).
- `/remember`, `/dashboard`, `/api/data`, `run_decay`, `hitung_skor_efektif` dipertahankan.

#### 3.3.2 Catatan E7/E8 (di luar perubahan wajib)
- E7 (rewrite `memories.json`) & E8 (`THRESHOLD_SEM=0.65`) **tidak diubah** pada desain ini (butuh evaluasi empiris). Dicatat sebagai risiko/iterasi lanjutan.

---

## 4. Skema Data & Dependensi

### 4.1 Skema
- **Memory entry** (tidak berubah): `{id, timestamp, role, content, category, score, reason, version, embedding, has_graph, relations}`.
- **Konfigurasi baru** (konstanta kode, bukan file): `CONTEXT_TOKEN_BUDGET`, `PREF_BUDGET_TOKENS`, `RECALL_BUDGET_TOKENS`, `CHARS_PER_TOKEN`, `RECALL_LIMIT`, `MEMORY_MD_PATH`, `MEMORY_CONN_TTL_SEC`.
- **Preferensi inti**: substring `memory.md` yang telah dipangkas (bukan file baru).

### 4.2 Dependensi
- **Tanpa dependensi eksternal baru.** Hanya stdlib: `re`, `math`, `collections`, `datetime`, `pathlib`, `requests` (sudah ada). `numpy` tetap opsional di `vector_search.py`.
- Tidak ada migrasi DB, tidak ada file `.py` baru (kecuali Fase 4 menemukan kebutuhan tak terhindarkan — akan dilaporkan).

---

## 5. Adaptasi Alur Respons (REA + OpenClaw + AgentMemory)

`build_structured_instruction(is_eksekusi)` menghasilkan instruksi yang menuntut model membalas dengan alur:

1. **Pahami maksud** (implisit, tidak perlu ditulis panjang): tangkap maksud utama pesan.
2. **Jawab/tindak langsung**: beri jawaban atau tindakan konkret lebih dulu (TL;DR ≤ 1 kalimat, sesuai persona).
3. **Verifikasi / langkah lanjutan seperlunya**: hanya bila relevan (mis. cek hasil, langkah berikutnya), ringkas.

Bila `is_eksekusi` → instruksi "EKSEKUSI FINAL" yang ada dipertahankan (hasil siap pakai, lengkap, tanpa basa-basi).

Pola memori selektif (AgentMemory): hanya item recall skor tertinggi yang masuk, dalam budget ketat — bukan seluruh memori. Gaya agen efisien (OpenClaw): satu alur padat tanpa instruksi berulang yang membebani prompt.

---

## 6. Matriks Penanganan Error

| Kondisi | Perilaku | Requirement |
|--------|----------|-------------|
| `memory.md` tidak ada/kosong | `preferensi=""`, lanjut | R7, jawaban #2 |
| `recall` exception / server mati | `konteks_memory=""`, lanjut | R3, R9 |
| `connect` gagal | `is_connected=False`, cache TTL cegah retry tiap pesan | R10 |
| `remember` gagal | `memory_ok=False` → prefix "Memori ditunda", tetap balas | R12, E5 |
| API model non-200 / JSON invalid | pesan error ringkas, tidak crash | R11 |
| `fast_recall` hilang | BM25-lite internal / fallback memori mentah | R8, E1 |
| Provider non-Groq dipilih | key+endpoint konsisten | R4, E4 |
| Konteks > budget | trim per item + total | R1, R2, R5, R6 |

---

## 7. Traceability (Requirement → Desain)

| Req | Bagian Desain |
|-----|---------------|
| R1, R2, R6 | §3.1.1–3.1.2 (`build_memory_context`, budget) |
| R3, R12 | §3.1.3 (memory_ok default, try/except) |
| R4 | §3.1.2 `resolve_provider_config`, §3.1.3 |
| R5, R9 | §3.1.1 (`RECALL_LIMIT`), §3.2 `recall(max_chars)` |
| R7 | §3.1.2 `load_core_preferences` + trim |
| R8 | §3.3.1 `_bm25_filter_candidates` + fallback |
| R10 | §3.2 cache TTL |
| R11 | §3.1.3 (pertahankan `:273-280`) |
| R13 | tidak ada logging rahasia; konsisten |
| AC1–AC6 | §6, §3.3.1, §3.1.2 |

---

## 8. Rencana Verifikasi (untuk Fase 4, tidak dijalankan sekarang)

- **Hook**: `bash .hooks/post-check.sh` setiap selesai tugas (AGENTS.md §3).
- **Uji manual** (setelah implementasi): matikan server → kirim pesan (AC1); `/model` provider lain → kirim pesan (AC2); ukur `estimate_tokens(memory_context) ≤ 500` (AC3); start server tanpa `fast_recall.py` → `/recall` tetap hasil (AC4); server mati → tidak crash + penanda "Memori ditunda" hanya saat gagal nyata (AC5); catat before/after token & waktu (AC6).
- **Regresi**: pastikan `/project`, `/list`, `/ingest`, `/manual` tetap berjalan.

## 9. Risiko & Iterasi Lanjutan (di luar cakupan)

- **E7** (I/O rewrite `memories.json`) & **E8** (`THRESHOLD_SEM`) memerlukan evaluasi data; belum diubah.
- Estimasi token `chars/4` bersifat kasar; bila akurasi lebih dibutuhkan, iterasi berikutnya bisa memakai tokenizer (dependensi baru) — di luar cakupan saat ini.
- Perilaku `fast_recall` eksternal (bila kelak tersedia) akan dipakai bila impor berhasil; desain tetap aman tanpanya.

> Butuh persetujuan atas desain ini sebelum Fase 3 (Tasks) disusun.