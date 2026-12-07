# PLAN — Otak2 Integration

- [x] Task 1: Tambah konfigurasi path Otak2 di `bot/ingest_lokal.py` (`OTAK2_DIR`, subfolder `inbox/projects/archive`) + buat folder jika belum ada. Verifikasi: `python -m py_compile bot/ingest_lokal.py` lulus.
- [x] Task 2: Implement `slugify()` dan `write_otak2_entry()` (frontmatter YAML + body) menulis satu `.md` per entri ke `inbox/`. Verifikasi: jalankan fungsi pada 1 teks contoh, file `.md` terbentuk dengan frontmatter valid; `python -m py_compile bot/ingest_lokal.py`.
- [x] Task 3: Implement `load_otak2_contents()` (scan semua subfolder, ekstrak body) untuk cek duplikat; gabungkan dengan `load_existing_contents()` (memory server) menjadi satu set. Verifikasi: `python -m py_compile bot/ingest_lokal.py`; cetak jumlah dedup set saat run.
- [x] Task 4: Ganti blok POST `/remember` di `ingest_file()` dengan panggilan `write_otak2_entry()`; pertahankan filter, batching, timeout, dan move `.txt` ke `.processed`. Verifikasi: jalankan `python bot/ingest_lokal.py` pada sample `.txt` (tanpa memory server aktif) -> file `.md` di inbox, `.txt` pindah ke `.processed`, tanpa error.
- [x] Task 5: Tambah `read_otak2_context(limit=5)` di `bot/krieva_bot.py` (glob terbaru dari inbox+projects, sort mtime desc, gabung, trim 350 token) dan sisipkan ke `konteks_memory` di `proses_sintesis()`. Verifikasi: `python -m py_compile bot/krieva_bot.py`.
- [x] Task 6: Tambah command bot `/otak2_move <inbox|projects> <archive|projects>` untuk memindah file `.md` manual antar subfolder. Verifikasi: `python -m py_compile bot/krieva_bot.py`; command terdaftar di `main()`.
## Audit Remediation Tasks
- [x] Task A1: Tambah route `/health` di `memory_server/memory_server.py`. Verifikasi: `python3 -m py_compile memory_server/memory_server.py`.
- [x] Task A2: Ubah `OTAK2_DIR` di `bot/ingest_lokal.py` & `bot/krieva_bot.py` untuk membaca env var `OTAK2_DIR`. Verifikasi: py_compile kedua file.
- [x] Task A3: Implement `normalize_text()` di ingest & gunakan untuk dedup existing/Otak2. Verifikasi: py_compile.
- [x] Task A4: Ubah `/otak2_move` agar menerima argumen opsional nama file/glob; default bulk tetap. Verifikasi: py_compile + handler terdaftar.
- [x] Task A5: Tes hijau post-check. Verifikasi: `.hooks/post-check.sh`.
