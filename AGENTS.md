# KILO CLI STEERING & SPEC-DRIVEN DEVELOPMENT (SDD) RULES

## 1. PRINSIP UTAMA (WAJIB DIPATUHI)
- DILARANG menulis atau mengubah file kode sumber (`src/`, dll.) sebelum fase **Requirements**, **Design**, dan **Tasks** disetujui oleh user.
- Selalu bekerja secara **modular**: pisahkan setiap tanggung jawab ke dalam fungsi atau file terpisah. Hindari file monolitik.
- Jika instruksi user kurang jelas, tanyakan klarifikasi atau catat batasannya di `.specs/01-requirements.md`. Jangan menebak-nebak (*zero implicit intent*).

## 2. ALUR KERJA 4 FASE SDD
1. **Fase 1 - Requirements (`.specs/01-requirements.md`):**
   Tulis User Stories, batasan input/output, penanganan error, dan Acceptance Criteria (gunakan format EARS jika memungkinkan).
2. **Fase 2 - Design (`.specs/02-design.md`):**
   Tentukan arsitektur teknis, struktur direktori/modul, skema data, dan dependensi yang dipakai.
3. **Fase 3 - Tasks (`.specs/03-tasks.md`):**
   Pecah desain menjadi daftar tugas kecil atomik dengan format checklist `- [ ] Task 1: ...`.
4. **Fase 4 - Execution:**
   Kerjakan HANYA SATU tugas per giliran sesuai urutan di `.specs/03-tasks.md`. Setelah selesai dan terverifikasi, ubah `- [ ]` menjadi `- [x]`.

## 3. STANDAR EKSEKUSI & KEAMANAN
- Selalu jalankan skrip verifikasi `.hooks/post-check.sh` setelah memodifikasi kode.
- Jangan pernah menjalankan perintah destruktif (seperti `rm -rf`) tanpa konfirmasi eksplisit.
