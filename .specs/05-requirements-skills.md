# Fase 1 — Requirements: Skills Mode (Ringan)

> Status: **DRAFT (menunggu persetujuan user)**. Fase 2 (Design) & Fase 3 (Tasks) belum boleh dimulai sebelum dokumen ini disetujui. Tidak ada kode sumber yang dibuat/diubah pada fase ini (`bot/krieva_bot.py`, `bot/mcp_bridge.py`, `memory_server/*` **tidak** disentuh).

## 0. Tujuan (Goal)

Mengadopsi konsep **"Skills Mode"** yang ringan dari **MetaClaw** untuk membuat respons Krieva lebih **profesional** dan **kontekstual**, **tanpa** menginstal seluruh framework MetaClaw.

Inti idenya: menyimpan instruksi gaya bahasa / perilaku (*skill*) dalam file-file **Markdown** sederhana di repositori, lalu menyuntikkan skill yang relevan ke dalam **system prompt** secara otomatis saat memproses pesan. Pendekatan ini ringan, transparan (skill = teks yang bisa dibaca/diedit manual), dan tidak memerlukan layanan eksternal.

Cakupan dokumen ini adalah **Fase 1 (Requirements) saja**. Instruksi sumber yang eksplisit:
- **Tidak** memakai proxy eksternal (mis. port `30000` milik MetaClaw).
- **Harus** ringan dan berjalan di dalam environment **Termux** (HP kedua).
- **Tidak boleh** merusak alur `memory_server` dan `mcp_bridge` yang sudah berjalan.

## 1. Konteks & Kondisi Eksisting (Evidence)

Kondisi sistem saat ini (bukan target), dengan bukti file:baris:

| # | Temuan | Bukti (file:baris) | Relevansi untuk Skills Mode |
|---|--------|--------------------|-----------------------------|
| S1 | System prompt dibangun di `proses_sintesis` dari persona + konteks memori (preferensi + recall) dengan anggaran token. | `bot/krieva_bot.py` (`proses_sintesis`, pemakaian `KRIEVA_PERSONA`, `build_memory_context`) | Titik injeksi skill yang paling natural: tambahkan blok skill ke system prompt sebelum memanggil model. |
| S2 | Preferensi dibaca dari `memory.md` via `load_core_preferences(MEMORY_MD_PATH)`. | `bot/krieva_bot.py` (`load_core_preferences`, konstanta `MEMORY_MD_PATH`) | Pola pembacaan file teks lokal sudah ada; skill dapat mengikuti pola serupa (baca folder `skills/`). |
| S3 | `mcp_bridge` menghubungkan bot ke `memory_server` untuk `recall`/`remember`. | `bot/mcp_bridge.py` | Alur ini **tidak boleh** berubah perilakunya; skill bersifat additive (hanya menambah teks prompt). |
| S4 | `memory_server` melayani `/recall`, `/remember`, `/project`, dll. | `memory_server/memory_server.py` | Tidak boleh terganggu; skill tidak menyentuh server. |
| S5 | Verifikasi otomatis via `.hooks/post-check.sh` (cek spec + `py_compile`). | `.hooks/post-check.sh` | Acuan AC "lolos post-check". |

> Catatan struktur: user menyebut path `src/bot/*` & `src/memory_server/*`, namun struktur aktual repo adalah `bot/` dan `memory_server/` (tanpa `src/`). Dokumen ini memakai path aktual. Bila user ingin struktur `src/`, itu menjadi perubahan terpisah di luar cakupan.

## 2. User Stories

- **US1** — Sebagai pengguna, saya ingin Krieva memiliki akses ke **instruksi gaya bahasa (skill)** yang tersimpan dalam file **Markdown**, agar perilaku/gaya respons mudah diatur tanpa mengubah kode.
- **US2** — Sebagai pengguna, saya ingin Krieva **secara otomatis menyuntikkan skill yang relevan** ke dalam system prompt saat memproses pesan, agar respons lebih profesional dan kontekstual tanpa campur tangan manual.
- **US3** — Sebagai pengguna (di HP kedua/Termux), saya ingin mekanisme skill **ringan** (tanpa dependensi berat / server tambahan) agar tidak membebani perangkat.
- **US4** — Sebagai pengembang, saya ingin skill dapat **ditambah/diedit/dihapus** hanya dengan mengubah file Markdown, tanpa restart layanan yang rumit.

## 3. Functional Requirements (format EARS)

### 3.1 Penyimpanan & Pembacaan Skill
- **R1 (EARS)** — The sistem shall menyimpan skill sebagai file berekstensi `.md` di dalam folder `skills/` pada root repositori.
- **R2 (EARS)** — When bot memproses pesan, the sistem shall membaca isi folder `skills/` (seluruh file `.md`) dan menggabungkannya menjadi satu blok teks skill.
- **R3 (EARS)** — If folder `skills/` tidak ada atau kosong, then the sistem shall melanjutkan pemrosesan dengan blok skill kosong (tanpa error/crash).

### 3.2 Injeksi ke System Prompt
- **R4 (EARS)** — When menyusun system prompt untuk LLM, the sistem shall menyertakan konten skill (blok skill) sebagai bagian dari system prompt, **sebelum** memanggil model.
- **R5 (EARS)** — The sistem shall menjaga agar penambahan blok skill **tidak melampaui** anggaran token konteks yang sudah ditetapkan (skill dipangkas/ringkas bila perlu; detail anggaran di Fase 2).
- **R6 (EARS)** — While menyuntikkan skill, the sistem shall **tidak mengubah** perilaku `mcp_bridge` (`recall`/`remember`) maupun `memory_server` (skill bersifat additive pada prompt saja).

### 3.3 Penanganan Error
- **R7 (EARS)** — If pembacaan file skill gagal (I/O error / encoding tak valid), then the sistem shall melewati file tersebut dan tetap memproses pesan (fail-safe, tidak crash).
- **R8 (EARS)** — The sistem shall tidak pernah membocorkan kredensial (`api_vault.json`, `.env`, token) melalui konten skill maupun log.

## 4. Batasan (Constraints)

- **C1** — **Tidak** menggunakan proxy/layanan eksternal (mis. port `30000` MetaClaw). Semua berjalan lokal/in-process.
- **C2** — **Ringan** dan murni Python stdlib untuk pembacaan file; **tanpa** dependensi baru yang berat; cocok untuk **Termux (HP kedua)**.
- **C3** — **Tidak boleh** merusak/mengubah alur `memory_server` dan `mcp_bridge` yang sudah berjalan (perilaku mereka tetap).
- **C4** — **Tidak** menulis/mengubah kode sumber pada fase ini (Fase 1). Implementasi baru dilakukan pada Fase 4 setelah Design & Tasks disetujui.
- **C5** — Skill adalah **teks Markdown** yang dapat dibaca/diedit manual (transparan, tanpa format biner/proprietary).

## 5. Batasan Input/Output

- **Input**: folder `skills/` berisi satu atau lebih file `*.md` (teks instruksi gaya bahasa); pesan pengguna yang diproses seperti biasa.
- **Output**: system prompt yang diperkaya blok skill (internal, dikirim ke LLM); balasan Telegram tetap seperti perilaku eksisting.
- **Konfigurasi**: root repo `skills/`; tidak ada konfigurasi server baru.

## 6. Acceptance Criteria (EARS-style, dapat diuji)

- **AC1** — The sistem shall memiliki folder `skills/` di root repositori dengan **minimal satu** file `.md`.
- **AC2** — When bot memproses pesan, `bot/krieva_bot.py` shall memiliki fungsi yang **membaca isi folder `skills/`** (mengembalikan teks gabungan; `""` bila kosong/tidak ada).
- **AC3** — The prompt yang dikirim ke LLM shall **menyertakan konten skill** tersebut (uji: periksa system prompt sebelum pemanggilan model memuat blok skill).
- **AC4** — When `skills/` kosong/tidak ada atau salah satu file gagal dibaca, the sistem shall tetap membalas pesan tanpa crash (fail-safe).
- **AC5** — The sistem shall **tidak** mengganggu `memory_server`/`mcp_bridge` (uji: `/recall`, `/remember`, `/project` tetap berjalan seperti sebelum perubahan).
- **AC6** — `bash .hooks/post-check.sh` shall selesai **sukses tanpa peringatan**.

## 7. Non-Goals (di luar cakupan)

- Tidak menginstal atau menjalankan framework MetaClaw secara utuh.
- Tidak memakai proxy eksternal / port `30000`.
- Tidak mengubah skema memori, provider AI, atau antarmuka Telegram.
- Tidak membuat UI/tooling pengelolaan skill yang berat (cukup edit file Markdown manual).

## 8. Pertanyaan Terbuka / Ketidakpastian (Zero Implicit Intent)

1. **Strategi pemilihan skill**: suntik **semua** skill (gabungan) atau pilih **relevan** berdasarkan kata kunci pesan? (US2 menyebut "relevan"; perlu konfirmasi mekanisme seleksi.)
2. **Anggaran token skill**: apakah skill ikut dibatasi oleh `CONTEXT_TOKEN_BUDGET` yang ada, atau punya anggaran terpisah? (R5)
3. **Struktur file skill**: satu file besar atau banyak file kecil per topik? (mempengaruhi R2.)
4. **Format metadata**: apakah file `.md` perlu front-matter (mis. nama/trigger) atau cukup teks bebas? (memengaruhi US2 & R1.)
5. **Reload**: apakah perubahan skill langsung berlaku tiap pesan (baca ulang) atau perlu cache/reload? (US4.)

> Catatan: Butuh jawaban atas 5 pertanyaan di atas (atau persetujuan memakai default yang akan diusulkan di Fase 2) sebelum Fase 2 (Design) dimulai.