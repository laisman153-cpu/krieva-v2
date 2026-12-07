# KILO CLI WORKFLOW — CLARIFY FIRST -> ATOMIC YOLO (GREEN-TEST GATED)

## 1. ATURAN UTAMA
- DILARANG menulis atau mengubah kode sebelum konsep dan mekanisme inti diklarifikasi serta disepakati user.
- Selalu kerja modular (pisahkan tanggung jawab ke fungsi/file jelas) dan hindari tebakan implisit.
- DILARANG menjalankan perintah destruktif (seperti `rm -rf`) tanpa persetujuan eksplisit.

## 2. ALUR KERJA
1. **Fase 1 — Klarifikasi Konsep (Discovery):**
   Ajukan 3–5 pertanyaan terarah untuk mengunci tujuan, alur data, target file/port (`bot/`, `memory_server/`, dll.), dan penanganan error. Tunggu konfirmasi user sebelum lanjut.
2. **Fase 2 — Spesifikasi & Rencana Atomik (`PRD.md` & `PLAN.md`):**
   Buat/perbarui `PRD.md` (konsep & mekanisme inti) dan `PLAN.md` berisi daftar *atomic task* berurutan (`- [ ] Task N: ...`), masing-masing dengan cakupan kecil dan **perintah verifikasi ("Tes Hijau")** yang jelas.
3. **Fase 3 — Eksekusi Mode YOLO + Gerbang Tes Hijau:**
   Jalankan *atomic task* secara berurutan tanpa meminta persetujuan per langkah kecil.
   - Setelah tiap task, jalankan perintah verifikasi ("Tes Hijau") serta cek lanjutan (termasuk `.hooks/post-check.sh` bila tersedia atau cek di terminal kedua/sisi Termux).
   - **Hijau (Lulus):** tandai `- [x]` lalu lanjut ke task berikutnya.
   - **Gagal / Tidak Hijau:** berhenti di task tersebut, perbaiki hingga lulus ("hijau"), baru lanjut.
