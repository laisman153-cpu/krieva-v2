# Fase 3 — Tasks: Skills Mode (Ringan)

> Status: **DRAFT → DIEKSEKUSI**. Dokumen ini **tidak** mengubah/membuat/menghapus file kode apa pun. Cakupan file pada Fase 4: **baru** `bot/skills_loader.py`, **baru** `skills/professional_tone.md`, modifikasi `bot/krieva_bot.py` (import + ganti `:336`–`:337`). `bot/mcp_bridge.py` & `memory_server/*` **tidak** disentuh.
>
> Aturan eksekusi (AGENTS.md §2.4 & §3): kerjakan **satu tugas per giliran**, urut. Setiap tugas wajib diverifikasi (dan `bash .hooks/post-check.sh` dijalankan) sebelum `- [ ]` diubah menjadi `- [x]`. Jangan jalankan perintah destruktif tanpa konfirmasi.
>
> Referensi: `.specs/05-requirements-skills.md` (R1–R8, AC1–AC6) & `.specs/06-design-skills.md` (keputusan #1–#5 disetujui; default: `skills_loader.py` mandiri, header `"SKILLS (gaya & keterampilan — ikuti):"`).

---

## A. Modul Skill (`bot/skills_loader.py`)

- [x] Task 1: Buat `bot/skills_loader.py` (stdlib-only: `glob`, `pathlib`) berisi:
  - Konstanta: `SKILLS_DIR = str(Path(__file__).resolve().parent.parent / "skills")`, `SKILLS_BUDGET_TOKENS = 200`, `CHARS_PER_TOKEN = 4`.
  - Duplikasi mandiri `estimate_tokens(text)` & `trim_to_budget(text, budget_tokens)` (sama semantik dengan `krieva_bot.py`).
  - `load_skills(skills_dir=SKILLS_DIR)` — glob `*.md` urut nama, baca UTF-8 per-file `try/except` (lewati yang gagal), gabung `"\n\n"`, `""` bila kosong/tidak ada.
  - `build_skills_context(skills_text)` — `""` bila kosong; else bungkus header `"SKILLS (gaya & keterampilan — ikuti):\n"` + `trim_to_budget(..., SKILLS_BUDGET_TOKENS)`.
  - `compose_system_prompt(persona, memory_context, skills_context)` — `persona.format(memory_context=...)` + append skill bila ada.
  - Verifikasi: `python3 -m py_compile bot/skills_loader.py` sukses.

## B. Aset Skill (`skills/`)

- [x] Task 2: Buat folder `skills/` (root repo) dan file `skills/professional_tone.md` (teks bebas, UTF-8) berisi instruksi gaya bahasa profesional-berteman. Verifikasi: file ada & tidak kosong (`test -s skills/professional_tone.md`).

## C. Integrasi `bot/krieva_bot.py`

- [x] Task 3: Di `bot/krieva_bot.py`:
  - Tambah impor (dekat `:11`): `from skills_loader import load_skills, build_skills_context, compose_system_prompt`.
  - Ganti `:336`–`:337` menjadi:
    `skills_context = build_skills_context(load_skills())` dan
    `system_prompt = compose_system_prompt(KRIEVA_PERSONA, memory_context, skills_context)`.
  - Verifikasi: `python3 -m py_compile bot/krieva_bot.py` sukses; `grep` memastikan `compose_system_prompt` dipakai & `KRIEVA_PERSONA.format` langsung tidak lagi di `:337`.

## D. Verifikasi

- [x] Task 4: Uji regresi — `compose_system_prompt(persona, "MEM", "")` **identik** dengan `persona.format(memory_context="MEM")`; dan `compose_system_prompt(persona, "MEM", "SKILL")` memuat `"SKILL"` & `"MEM"`; `estimate_tokens(build_skills_context(teks_panjang)) <= 200`; `load_skills` pada folder kosong → `""`. Verifikasi: skrip `python3 -c` (via `skills_loader`) lulus semua assert.
- [x] Task 5: Jalankan `bash .hooks/post-check.sh` — sukses tanpa peringatan. Verifikasi: output hook bersih.

---

> Urutan wajib: 1→5. Task 3 bergantung pada Task 1; Task 4 bergantung pada Task 1–2; Task 5 bergantung pada 1–4. Ubah `- [ ]` → `- [x]` hanya setelah verifikasi lulus.