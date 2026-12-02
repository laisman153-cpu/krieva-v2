# Fase 3 — Tasks (Daftar Tugas Implementasi)

> Status: **DRAFT (menunggu persetujuan user)**. Fase 4 (Execution) belum dimulai. Dokumen ini **tidak** mengubah/membuat/menghapus file kode apa pun.
>
> Aturan eksekusi (AGENTS.md §2.4 & §3): kerjakan **satu tugas per giliran**, urut. Setiap tugas wajib diverifikasi (dan `bash .hooks/post-check.sh` dijalankan) sebelum `- [ ]` diubah menjadi `- [x]`. Jangan jalankan perintah destruktif tanpa konfirmasi.
>
> Cakupan file: `bot/krieva_bot.py`, `bot/mcp_bridge.py`, `memory_server/memory_server.py` (plus modul terkait seperlunya). E7/E8 **di luar cakupan**. Perintah `/project`, `/list`, `/ingest`, `/manual` harus tetap berjalan.

---

## A. `bot/krieva_bot.py` — Konstanta & Helper

- [x] Task 1: Tambahkan konstanta modul-level di `bot/krieva_bot.py`: `CONTEXT_TOKEN_BUDGET=500`, `PREF_BUDGET_TOKENS=150`, `RECALL_BUDGET_TOKENS=350`, `CHARS_PER_TOKEN=4`, `RECALL_LIMIT=3`, `MEMORY_MD_PATH="/workspaces/krieva-v2/memory.md"`, `MEMORY_CONN_TTL_SEC=30`. Verifikasi: `python3 -m py_compile bot/krieva_bot.py` sukses; konstanta terbaca tanpa mengubah handler lain.
- [x] Task 2: Tambahkan helper `estimate_tokens(text)` dan `trim_to_budget(text, budget_tokens)` (potong pada batas kata + `…`). Verifikasi: unit cek manual via interpreter — `estimate_tokens("abcd"*10)==10`; `trim_to_budget` tidak melebihi budget.
- [x] Task 3: Tambahkan `load_core_preferences(path)` — baca `memory.md`, fallback `""` bila tidak ada/kosong/exception, normalisasi spasi. Verifikasi: fungsi mengembalikan `""` untuk path tak ada dan teks ter-normalisasi untuk file valid.
- [x] Task 4: Tambahkan `build_memory_context(preferensi, konteks_memory)` — alokasi preferensi ≤150 token, recall ≤350 token, total ≤500 token, format ringkas. Verifikasi: `estimate_tokens(build_memory_context(...)) <= 500` untuk input besar.
- [x] Task 5: Tambahkan `resolve_provider_config()` — ambil `get_active_cfg()` sekali, kembalikan `(key, model, endpoint)` dari provider yang sama; fallback aman bila kosong. Verifikasi: tuple konsisten (key/model/endpoint satu provider).
- [x] Task 6: Tambahkan `build_structured_instruction(is_eksekusi)` — alur "pahami maksud → jawab/tindak langsung → verifikasi/langkah lanjutan seperlunya"; pertahankan jalur EKSEKUSI FINAL. Verifikasi: output string memuat ketiga tahap; `is_eksekusi=True` memuat instruksi final.

## B. `bot/krieva_bot.py` — Integrasi `proses_sintesis`

- [x] Task 7: Di `proses_sintesis`, inisialisasi `memory_ok = False` di awal (fix E5). Verifikasi: variabel selalu terdefinisi sebelum dipakai.
- [x] Task 8: Ganti `memory_bridge.connect()` → `memory_bridge.connect(force=False)`; bungkus `recall` dengan `try/except → ""`; pakai `RECALL_LIMIT`. Verifikasi: recall gagal tidak menghentikan alur.
- [x] Task 9: Ganti pembacaan preferensi menjadi `load_core_preferences(MEMORY_MD_PATH)` + `build_memory_context(...)`; `system_prompt = KRIEVA_PERSONA.format(memory_context=…)` + `build_structured_instruction(...)`. Verifikasi: prompt terbatas ≤500 token memori.
- [x] Task 10: Pakai `resolve_provider_config()` untuk `headers` **dan** `payload` (fix E4). Verifikasi: key/model/endpoint konsisten; tidak ada lagi `GROQ_KEY`/`GROQ_URL` yang dipakai terpisah.
- [x] Task 11: Bungkus blok `remember` dengan `try/except`; `remember_result` selalu terdefinisi; `memory_ok = remember_result.get("ok", False)`; pertahankan path balasan `🏮` / `🏮 ⚠️ [Memori ditunda…]` yang **selalu** membalas (fix E5/R12). Verifikasi: server mati → tetap balas, penanda muncul hanya saat gagal.
- [x] Task 12: Pertahankan penanganan error API non-200/JSON invalid (R11). Verifikasi: respons API buruk → pesan error ringkas, tanpa crash.

## C. `bot/mcp_bridge.py`

- [x] Task 13: Tambah cache koneksi TTL (`_last_ok_ts`, `_conn_ttl`); `connect(force=False)` hanya health-check bila TTL lewat/force (fix E6/R10). Verifikasi: panggilan berulang dalam TTL tidak memicu HTTP baru.
- [x] Task 14: Ubah `recall(query, limit=RECALL_LIMIT, max_chars=…)` — batasi item + trim ke `max_chars` (dari `RECALL_BUDGET_TOKENS*CHARS_PER_TOKEN`), `try/except → ""` (R9). Verifikasi: output ter-trim dan tidak pernah raise.

## D. `memory_server/memory_server.py`

- [x] Task 15: Ganti `import fast_recall` menjadi impor aman (`try/except ImportError → fast_recall=None`) (fix E1). Verifikasi: server dapat di-start tanpa `fast_recall.py`.
- [x] Task 16: Tambahkan `_bm25_filter_candidates(query, mem, top_k=50)` (tokenisasi + IDF + BM25 k1=1.5,b=0.75). Verifikasi: mengembalikan kandidat terurut; `[]` bila tak ada.
- [x] Task 17: Di `/recall`, gunakan `fast_recall` bila ada, else `_bm25_filter_candidates`; bungkus `try/except → mem[:top_k]` + `log_audit`; pertahankan RRF/threshold/`[:5]` (R8/AC4). Verifikasi: `/recall` tetap hasil tanpa `fast_recall.py`.

## E. Verifikasi Akhir

- [x] Task 18: Jalankan `bash .hooks/post-check.sh` — sukses tanpa peringatan. Verifikasi: output hook bersih.
- [x] Task 19: Uji manual AC1–AC5 (server mati, provider non-Groq, ukur token ≤500, tanpa `fast_recall.py`, penanda "Memori ditunda") + regresi `/project`,`/list`,`/ingest`,`/manual`. Verifikasi: semua AC lulus, perintah lain tetap jalan.
- [x] Task 20: Catat bukti before/after (estimasi token prompt & waktu respons) sesuai REA (AC6). Verifikasi: catatan bukti tersimpan (di luar kode, mis. `.specs/04-verification.md` bila diperlukan — dibuat hanya pada Fase 4 bila disetujui).

---

> Urutan wajib: 1→20. Tugas 7–12 bergantung pada 1–6; Tugas 14 bergantung pada konstanta Task 1; Tugas 17 bergantung pada 15–16. Setiap tugas: ubah `- [ ]` → `- [x]` hanya setelah verifikasi lulus.