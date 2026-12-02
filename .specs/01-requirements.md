# Fase 1 — Requirements

> Status: **DRAFT (menunggu persetujuan user)**. Fase 2 (Design) & Fase 3 (Tasks) belum boleh dimulai sebelum dokumen ini disetujui. Tidak ada kode sumber yang dibuat/diubah pada fase ini.

## 0. Tujuan (Goal)

Mengoptimalkan **kualitas respons** dan **efisiensi token** Krieva V2 yang sudah ada di `/workspaces/krieva-v2` (`/bot` dan `/memory_server`), dengan fokus pada:

1. Fungsi `proses_sintesis` di `bot/krieva_bot.py`.
2. Pemuatan konteks memori di `bot/mcp_bridge.py` dan `memory.md`.
3. Integrasi dengan `/memory_server`.

Analisis dibandingkan dengan pola dari:
- **REA** (`https://github.com/morluto/rea`) — dipakai sebagai **kerangka analisis**: setiap temuan wajib disertai *bukti* (file:baris) dan *batasan/ketidakpastian*, bukan asumsi.
- **OpenClaw** (`https://github.com/openclaw/openclaw`) — pola *memory plugin* + injeksi konteks ke model.
- **AgentMemory** (`https://github.com/rohitg00/agentmemory`) — pola *hybrid search dalam token budget* dan "pilih berapa banyak konteks yang sampai ke model".

## 1. Temuan Berbasis Bukti (Evidence)

Disusun menurut kerangka REA (bukti + batasan). Ini adalah kondisi sistem saat ini, bukan target.

| # | Temuan | Bukti (file:baris) | Dampak | Batasan/Ketidakpastian |
|---|--------|--------------------|--------|------------------------|
| E1 | Memory server **gagal impor**: `import fast_recall` padahal file `memory_server/fast_recall.py` tidak ada. | `memory_server/memory_server.py:8`, `:190` | Server crash saat start; `/recall` & `/remember` tidak jalan. | Diverifikasi via listing direktori (file tidak ada). Perlu konfirmasi apakah `fast_recall` memang belum dibuat. |
| E2 | `proses_sintesis` menyuntik **seluruh isi `memory.md`** ke system prompt tiap pesan tanpa batas token. | `bot/krieva_bot.py:239-241`, `:255-256` | Token bloat, biaya naik, respons melambat. | Ukuran `memory.md` saat runtime tidak diketahui (diambil dari `~/krieva/memory.md`, bukan repo root). |
| E3 | `recall` (limit 3) digabung tanpa pemotongan token/karakter. | `bot/mcp_bridge.py:44-58`, dipakai `krieva_bot.py:235` | Konteks tak terkendali + potensi prompt overflow. | `limit` default 3; isi per item tak dibatasi. |
| E4 | **Ketidakcocokan key vs endpoint**: header pakai `GROQ_KEY`/`GROQ_URL`, tetapi payload pakai `active_model`/`endpoint` dari `get_active_cfg()` (provider bisa non-Groq). | `bot/krieva_bot.py:244-245` vs `:265-266` | Bila provider aktif ≠ Groq → API error / respons gagal. | Bergantung isi `api_vault.json` (tidak dibaca pada fase ini). |
| E5 | `memory_ok` dipakai di luar blok yang mendefinisikannya → `NameError` saat memori tidak terhubung. | definisi `bot/krieva_bot.py:285-289`, pemakaian `:296` | Crash / respons "Memori ditunda" tak pernah tampil benar. | Hanya terjadi bila `memory_bridge.is_connected == False`. |
| E6 | `connect()` dipanggil ulang tiap pesan (health-check HTTP) → latensi tambah. | `bot/krieva_bot.py:234`, `bot/mcp_bridge.py:10-24` | +1 round-trip per pesan. | Timeout 3s; dampak latency kecil tapi nyata. |
| E7 | Penyimpanan memori menulis ulang seluruh `memories.json` tiap `remember`; `run_decay` ikut tiap kali. | `memory_server/memory_server.py:138-148`, komentar `:236-238` | I/O berat (komentar sebut ~10–14 dtk utk 447 memori). | Jumlah memori aktual tak diketahui. |
| E8 | Ambang relevansi `THRESHOLD_SEM = 0.65` pada cosine embedding. | `memory_server/memory_server.py:5`, `:226` | Bisa terlalu ketat/longgar → memori relevan hilang / sampah lolos. | Perlu evaluasi empiris; belum ada data recall saat ini. |
| E9 | `memory.md` yang dibaca bot adalah `~/krieva/memory.md` (`BASE_DIR`), **bukan** `memory.md` di root repo. | `bot/krieva_bot.py:129`, `:239` | File `memory.md` di repo tidak terpakai runtime. | Perlu konfirmasi lokasi kanonik yang diinginkan. |

## 2. Non-Goals (di luar cakupan fase ini)

- Tidak mengubah skema penyimpanan memori secara besar (mis. migrasi DB).
- Tidak menambah provider AI baru.
- Tidak mengubah antarmuka Telegram (tombol/perintah) selain yang diperlukan untuk kualitas/efisiensi.
- Tidak menulis kode apa pun sebelum Fase 2 & 3 disetujui.

## 3. User Stories

- **US1** — Sebagai Al Isman (pengguna), saya ingin respons Krieva ringkas dan relevan agar hemat token dan cepat.
- **US2** — Sebagai Al Isman, saya ingin konteks memori yang disuntik ke model dibatasi anggaran token agar tidak meledak dan tetap fokus.
- **US3** — Sebagai Al Isman, saya ingin Krieva tetap berfungsi (fallback) saat memory server mati agar chat tidak pernah crash.
- **US4** — Sebagai Al Isman, saya ingin memori relevan muncul dan sampah tersaring agar jawaban tidak halusinasi.
- **US5** — Sebagai pengembang, saya ingin setiap perubahan terukur (bukti sebelum/sesudah) agar optimasi dapat diverifikasi.

## 4. Functional Requirements (format EARS)

### 4.1 Kualitas Respons
- **R1 (EARS)** — When pengguna mengirim pesan, the `proses_sintesis` shall menyusun system prompt yang memuat persona + preferensi + konteks memori **dalam batas token yang telah ditetapkan** ( anggaran token konteks, lihat R6).
- **R2 (EARS)** — If konteks memori melebihi anggaran token, then the sistem shall memotong/meringkas konteks (prioritaskan memori skor tertinggi) sebelum mengirim ke model.
- **R3 (EARS)** — While memory server tidak terhubung, the sistem shall tetap memproses pesan dengan persona + preferensi lokal (tanpa konteks memori server) dan tidak boleh melempar `NameError`/crash (perbaiki E5).
- **R4 (EARS)** — When provider aktif dipilih via `/model`, the sistem shall memakai **key dan endpoint yang konsisten** dengan provider tersebut (perbaiki E4).

### 4.2 Efisiensi Token
- **R5 (EARS)** — The sistem shall membatasi jumlah item memori yang di-recall (default ≤ 3) dan membatasi panjang tiap item (mis. ≤ N karakter/token, nilai final di Fase 2).
- **R6 (EARS)** — The sistem shall mendefinisikan **anggaran token konteks** (mis. `CONTEXT_TOKEN_BUDGET`) yang membatasi total token preferensi + memori yang masuk system prompt.
- **R7 (EARS)** — The sistem shall menghindari pembacaan/pengiriman `memory.md` secara penuh bila isinya melampaui anggaran (ringkas/ambil yang relevan).

### 4.3 Integrasi Memory Server
- **R8 (EARS)** — If `memory_server/fast_recall.py` tidak tersedia, then the sistem shall menyediakan implementasi BM25/fallback kandidat agar `/recall` tetap berjalan (perbaiki E1) — **detail algoritma di Fase 2**.
- **R9 (EARS)** — The `mcp_bridge.recall` shall mengembalikan teks yang sudah dibatasi panjangnya dan ramah token.
- **R10 (EARS)** — The sistem shall mengurangi health-check berulang (mis. cache status koneksi dengan TTL) tanpa mengorbankan deteksi server mati (E6).

### 4.4 Penanganan Error
- **R11 (EARS)** — If pemanggilan API model gagal (non-200 / JSON tak valid), then the sistem shall membalas pesan error ringkas ke pengguna tanpa crash (pertahankan perilaku `krieva_bot.py:273-280`).
- **R12 (EARS)** — If `remember` gagal, then the sistem shall memberi tahu pengguna bahwa memori ditunda namun chat tetap lanjut (perbaiki E5 agar path ini benar-benar tercapai).
- **R13 (EARS)** — The sistem shall tidak pernah menulis/ membocorkan `api_vault.json`, `.env`, `memories.json`, `knowledge_graph.json` ke log/respons.

## 5. Batasan Input/Output

- **Input**: pesan teks Telegram (perintah `/sintesis`, `/start`, atau teks biasa), argumen `/model`, status koneksi memory server.
- **Output**: balasan teks Telegram (maks 4000 char/pesan, sudah ditangani `kirim_pesan_panjang`), log audit di `memory_server/logs/audit.log`.
- **Konfigurasi**: `api_vault.json` (multi-provider), `~/krieva/.env` (token), `~/krieva/memory.md` (preferensi), `memory_server/data/*.json`.

## 6. Acceptance Criteria (EARS-style, dapat diuji)

- **AC1** — When memory server mati, the sistem shall tetap membalas pesan tanpa error 500/NameError (uji: matikan server, kirim pesan).
- **AC2** — When provider non-Groq dipilih, the sistem shall berhasil memanggil endpoint provider tsb dengan key yang cocok (uji: `/model` → provider lain → kirim pesan).
- **AC3** — The total token konteks (preferensi + memori) shall ≤ `CONTEXT_TOKEN_BUDGET` yang ditetapkan (uji: ukur prompt sebelum dikirim).
- **AC4** — When `fast_recall` hilang, the `/recall` shall tetap mengembalikan hasil (uji: start server tanpa `fast_recall.py`).
- **AC5** — The sistem shall menampilkan penanda "Memori ditunda" hanya ketika `remember` benar-benar gagal, dan tidak crash saat server tidak terhubung.
- **AC6** — Setiap perubahan disertai bukti before/after (mis. estimasi token prompt, waktu respons) sesuai kerangka REA.

## 7. Pertanyaan Terbuka / Ketidakpastian (Zero Implicit Intent)

1. **Anggaran token** `CONTEXT_TOKEN_BUDGET` berapa? (mis. 1500/3000 token) — belum ditentukan.
2. **Lokasi kanonik `memory.md`**: repo root atau `~/krieva/memory.md`? (E9)
3. **Perilaku `fast_recall`**: apakah dibuat baru (BM25 murni) atau cukup fallback kandidat sederhana? (E1/R8)
4. **Strategi pemotongan konteks**: truncate per item, atau ringkas via LLM (biaya tambahan)? (R2/R7)
5. **Apakah `THRESHOLD_SEM` 0.65 diubah?** butuh data evaluasi (E8).
6. **Target efisiensi terukur**: berapa % penghematan token yang diharapkan? (US5/AC6)

> Catatan: Butuh jawaban atas 6 pertanyaan di atas (atau persetujuan memakai default yang akan diusulkan di Fase 2) sebelum Fase 2 (Design) dimulai.