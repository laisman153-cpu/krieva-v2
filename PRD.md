# PRD — Otak2 (Personal Second Brain) Integration

## Tujuan
Pisahkan alur `bot/ingest_lokal.py` agar hasil ingest TIDAK langsung masuk ke memory server utama, melainkan disimpan sebagai Markdown di sistem "Otak2" (`~/hp-termux/otak2/` di Termux). Otak2 dibaca Krieva (`bot/krieva_bot.py`) sebagai konteks tambahan.

## Lokasi & Runtime
- Otak2 berada di Termux (HP): `~/hp-termux/otak2/` = `/data/data/com.termux/files/home/hp-termux/otak2/`.
- Sub-folder: `inbox/`, `projects/`, `archive/`.
- Krieva bot berjalan di Termux (HP), sehingga path dapat diakses langsung.

## Format Penyimpanan
- Tiap ketikan valid = satu file `.md` di `inbox/`.
- Nama file: `YYYYMMDD-HHMMSS-<slug>.md` (slug dari 4 kata pertama, lowercase, hyphen).
- Isi: frontmatter YAML minimal + body teks asli.
  ```
  ---
  source: HP-Utama|HP-Kedua
  timestamp: HH:MM:SS
  date: YYYY-MM-DD
  words: N
  ---
  <teks>
  ```
- Filter dari `ingest_lokal.py` dipertahankan: `is_terminal_output`, `is_placeholder`, dedup, `MIN_WORDS=5`, konteks gabungan jika < MIN_WORDS + previous_context.

## Deduplikasi
- Cek duplikat di Otak2 (scan `inbox/`+`projects/`+`archive/`) DAN memory server (`/api/data`).
- Tulis hanya jika belum ada di keduanya.

## Integrasi Baca (Krieva)
- Baca N file `.md` terbaru dari `inbox/` + `projects/` (gabung, sort by mtime desc, limit N=5).
- Gabungkan isinya, trim ke budget recall (350 token) via `trim_to_budget`.
- Disisipkan ke `konteks_memory` (sebagai "Otak2" section) selain recall memory server.

## Lifecycle File
- Sumber `.txt`: setelah ingest, pindah ke `.processed/` seperti sekarang.
- `inbox/` -> `projects/` / `archive/`: dipindah manual via command bot (tidak otomatis).

## Audit Remediation (Fase 2)

### Temuan & Keputusan
1. Health check: tambah endpoint `/health` di `memory_server/memory_server.py`.
2. Path dual-env: gunakan env var `OTAK2_DIR` (fallback `~/hp-termux/otak2`).
3. Dedup normalisasi: standarkan fungsi normalisasi (strip prefix `[...]`, lowercase, collapse whitespace) di `ingest_lokal.py` & `memory_server` (via body comparison).
4. Move selektif: `/otak2_move` mendukung nama file / glob pattern selain bulk.

### Non-goals
- Tidak mengubah algoritma recall.
- Tidak menghapus memory server.
