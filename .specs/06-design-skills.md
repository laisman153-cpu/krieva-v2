# Fase 2 — Design: Skills Mode (Ringan)

> Status: **DRAFT (menunggu persetujuan user)**. Fase 3 (Tasks) & Fase 4 (Execution) belum dimulai. Dokumen ini **tidak** mengubah/membuat/menghapus file kode apa pun. Cakupan file yang **akan** disentuh pada Fase 4 dibatasi pada: **file baru** `bot/skills_loader.py`, `bot/krieva_bot.py` (hanya wiring di `proses_sintesis`), dan folder baru `skills/` (minimal satu `.md`). `bot/mcp_bridge.py` & `memory_server/*` **tidak** disentuh. Perintah `/project`, `/list`, `/ingest`, `/manual`, `/model` **harus tetap berjalan**.

Referensi: `.specs/05-requirements-skills.md` (US1–US4, R1–R8, AC1–AC6) yang telah disetujui dengan 5 jawaban user.

---

## 1. Ringkasan Keputusan (menjawab 5 pertanyaan terbuka)

| # | Pertanyaan | Keputusan Desain |
|---|-----------|------------------|
| 1 | Strategi pemilihan skill | **Suntik SEMUA skill** (gabungan seluruh file `.md`) untuk MVP. **Tanpa** filter kata kunci. |
| 2 | Anggaran token skill | **Anggaran terpisah** `SKILLS_BUDGET_TOKENS = 200` token, **di luar** `CONTEXT_TOKEN_BUDGET = 500` (blok skill tidak memakan jatah memori). |
| 3 | Struktur file skill | **Banyak file kecil per topik** (mis. `professional_tone.md`, `technical_depth.md`) di folder `skills/`. |
| 4 | Format metadata | **Teks bebas** Markdown biasa, **tanpa** front-matter. |
| 5 | Reload | **Baca ulang** folder `skills/` **setiap** `proses_sintesis` dipanggil (tanpa cache; file kecil). |

---

## 2. Arsitektur Teknis

### 2.1 Prinsip Modular (AGENTS.md §1)

Agar logika skill **ringan** dan **dapat diuji tanpa** impor berat (`telegram`, `requests`, jaringan), logika murni skill dipisah ke modul baru:

- **File baru** `bot/skills_loader.py` — hanya stdlib (`glob`, `pathlib`), tanpa efek samping jaringan. Berisi:
  - Konstanta: `SKILLS_DIR`, `SKILLS_BUDGET_TOKENS`.
  - `load_skills(skills_dir=SKILLS_DIR)` — baca isi folder `skills/`.
  - `build_skills_context(skills_text)` — bungkus + pangkas ke anggaran.
  - `compose_system_prompt(persona, memory_context, skills_context)` — gabungkan persona + memori + skill (pure, tanpa `KRIEVA_PERSONA` global).
- `bot/krieva_bot.py` — **hanya wiring**: `from skills_loader import load_skills, build_skills_context, compose_system_prompt` lalu panggil di `proses_sintesis`. (Dengan impor ini, `krieva_bot.load_skills` tetap tersedia → memenuhi AC2 secara harfiah.)

> Alasan: `skills_loader.py` dapat diuji via `python3 -c "import skills_loader"` tanpa mengimpor `telegram`/`requests` dan tanpa memanggil `memory_bridge.connect()` (yang ada di top-level `krieva_bot.py:223`).

### 2.2 Alur `proses_sintesis` (target, setelah perubahan)

```
proses_sintesis(update, context, teks_user)   # bot/krieva_bot.py:312
   ...
   3. preferensi     = load_core_preferences(MEMORY_MD_PATH)          # :330 (tetap)
   4. memory_context = build_memory_context(preferensi, konteks_memory)  # :336 (tetap, ≤500 token)
   4b. skills_text   = load_skills()                                # BARU  (baca ulang tiap pesan)
   4c. skills_context= build_skills_context(skills_text)            # BARU  (≤200 token)
   4d. system_prompt = compose_system_prompt(KRIEVA_PERSONA, memory_context, skills_context)  # BARU (ganti :337)
   ...
   8. POST endpoint (messages[0] = system_prompt)                    # :340-351 (tetap)
```

Prinsip: skill bersifat **additive pada system prompt**; kegagalan baca skill → blok kosong, alur tetap lanjut (fail-safe, R3/R7).

---

## 3. Skema Data

### 3.1 Format File Skill

- Lokasi: folder `skills/` di root repo → `SKILLS_DIR = /workspaces/krieva-v2/skills` (diturunkan dari `Path(__file__).resolve().parent.parent / "skills"` di `skills_loader.py`, sehingga absolut & portabel).
- Setiap file: `*.md`, **teks bebas** (tanpa front-matter), encoding **UTF-8**.
- Contoh isi `skills/professional_tone.md`:
  ```text
  Gunakan bahasa Indonesia profesional namun tetap ramah. Hindari jargon yang tidak perlu. Sapa pengguna dengan "kamu".
  ```

### 3.2 Penggabungan Teks

- `load_skills()`:
  1. `glob` semua `*.md` di `SKILLS_DIR`, **urutkan nama file** (deterministik).
  2. Baca tiap file dengan `encoding="utf-8"`; **per file** dibungkus `try/except` → file gagal (I/O/encoding) **dilewati** (R7).
  3. Gabungkan dengan pemisah `"\n\n"` (setiap file = satu blok).
  4. Bila folder tidak ada / kosong / semua gagal → kembalikan `""` (R3).
- `build_skills_context(skills_text)`:
  1. Bila kosong → `""`.
  2. Bungkus dengan header: `"SKILLS (gaya & keterampilan — ikuti):\n" + body`.
  3. `trim_to_budget(composed, SKILLS_BUDGET_TOKENS)` (lihat §5).

---

## 4. Integrasi Prompt (lokasi tepat)

### 4.1 Perubahan di `bot/krieva_bot.py`

- **Impor** (dekat impor `mcp_bridge` di `:11`):
  ```python
  from skills_loader import load_skills, build_skills_context, compose_system_prompt
  ```
- **Ganti** baris `:336`–`:337`:
  ```python
  # sebelum:
  memory_context = build_memory_context(preferensi, konteks_memory)
  system_prompt = KRIEVA_PERSONA.format(memory_context=memory_context)

  # sesudah:
  memory_context  = build_memory_context(preferensi, konteks_memory)
  skills_context  = build_skills_context(load_skills())
  system_prompt   = compose_system_prompt(KRIEVA_PERSONA, memory_context, skills_context)
  ```
- `messages` (`:340`–`:343`) **tidak berubah** — `system_prompt` sudah memuat blok skill.

### 4.2 `compose_system_prompt` (di `skills_loader.py`, pure)

```text
compose_system_prompt(persona, memory_context, skills_context):
    prompt = persona.format(memory_context=memory_context or "")
    if skills_context:
        prompt = prompt + "\n\n" + skills_context
    return prompt
```

- Memakai `persona` sebagai argumen (bukan global) → dapat diuji tanpa mengimpor `krieva_bot`.
- Bila `skills_context == ""` → output **identik** dengan perilaku lama (regresi aman).

### 4.3 Mengapa Bukan Memakai `build_memory_context`

`build_memory_context` (`:79`–`:96`) khusus mengatur **preferensi + recall** dalam `CONTEXT_TOKEN_BUDGET=500`. Skill punya **anggaran terpisah 200** (keputusan #2) dan sumber berbeda (file `skills/`), sehingga **fungsi baru** `build_skills_context` lebih tepat dan tidak mengganggu alokasi memori.

---

## 5. Manajemen Token

- Konstanta baru di `skills_loader.py`:
  ```text
  SKILLS_BUDGET_TOKENS = 200     # di luar CONTEXT_TOKEN_BUDGET (500)
  CHARS_PER_TOKEN      = 4       # dipakai ulang dari konstanta yang ada
  ```
- `build_skills_context` memanggil **`trim_to_budget(composed, SKILLS_BUDGET_TOKENS)`** (fungsi sudah ada di `krieva_bot.py:52`; akan dipindah/ dipakai ulang — lihat catatan) sehingga blok skill **≤ 200 token** (estimasi `chars/4`, dipotong pada batas kata + `…`).
- Karena `trim_to_budget` adalah utilitas murni, ia dipindahkan ke `skills_loader.py` **atau** diimpor dari `krieva_bot` — **keputusan**: duplikasi kecil tidak diinginkan; `skills_loader.py` akan **memuat ulang** `estimate_tokens`/`trim_to_budget` (stdlib saja) agar mandiri & dapat diuji. `krieva_bot.py` tetap memakai versinya sendiri (tidak diubah). Total token prompt = 500 (memori) + 200 (skill) + persona/instruksi.
- Reload tanpa cache (keputusan #5): `load_skills()` dipanggil tiap `proses_sintesis` (`:312`), membaca file kecil → biaya I/O minim.

> Catatan: bila user lebih suka **satu sumber** `trim_to_budget`, alternatif adalah mengekspor utilitas ke modul kecil `bot/text_budget.py` yang diimpor keduanya. Default: `skills_loader.py` mandiri (zero coupling ke `krieva_bot`).

---

## 6. Rencana Verifikasi (tanpa memanggil API LLM asli)

Semua uji memakai **fungsi murni** di `skills_loader.py` (tanpa `telegram`/`requests`/jaringan):

1. **Kompatibilitas sintaks**
   - `python3 -m py_compile bot/skills_loader.py bot/krieva_bot.py` → sukses.
2. **Unit `load_skills`** (skrip sekali-pakai di `/tmp`, bukan commit):
   - Buat folder sementara berisi `a.md`="Teks A", `b.md`="Teks B" → hasil memuat **keduanya**, urutan deterministik (`a` sebelum `b`).
   - Folder tidak ada / kosong → `""`.
   - Satu file rusak (mis. byte non-UTF-8) → **dilewati**, file lain tetap termuat (R7).
3. **Unit `build_skills_context`**
   - Teks sangat panjang → `estimate_tokens(build_skills_context(teks)) <= 200`.
   - Teks kosong → `""`.
4. **Unit `compose_system_prompt`**
   - `compose_system_prompt(persona, "MEM", "SKILL")` → output memuat `"SKILL"` **dan** `"MEM"`.
   - `compose_system_prompt(persona, "MEM", "")` → **sama** dengan `persona.format(memory_context="MEM")` (regresi).
5. **Uji injeksi (opsional, di environment runtime ber-dependensi)**
   - Monkeypatch `skills_loader.SKILLS_DIR` ke folder sementara, jalankan `proses_sintesis` dengan `update`/`context` tiruan dan `requests.post` di-mock; assert `messages[0]["content"]` memuat teks skill (AC3) tanpa panggilan API nyata.
6. **Regresi & hook**
   - `bash .hooks/post-check.sh` → sukses tanpa peringatan (AC6).
   - Uji manual `/project`, `/list`, `/ingest`, `/manual`, `/model` tetap berjalan (AC5).

---

## 7. Pemetaan ke Acceptance Criteria

| AC | Cara Pemuhi |
|----|-------------|
| AC1 | Folder `skills/` + minimal satu `.md` (dibuat pada Fase 4). |
| AC2 | `krieva_bot.py` mengimpor `load_skills` (tersedia di namespace `krieva_bot`) → membaca isi `skills/`. |
| AC3 | `compose_system_prompt` menyisipkan `skills_context` ke `system_prompt` (messages[0]). |
| AC4 | `load_skills` fail-safe (`""` bila kosong/tidak ada/error per file). |
| AC5 | `mcp_bridge`/`memory_server` tidak disentuh; skill additive. |
| AC6 | `post-check.sh` hijau. |

---

## 8. Non-Goals & Risiko

- **Non-Goals**: tanpa MetaClaw utuh, tanpa proxy/port `30000`, tanpa filter kata kunci, tanpa front-matter, tanpa cache, tanpa perubahan memori/forbidden.
- **Risiko & Mitigasi**:
  - Skill melebihi 200 token → `trim_to_budget` (termitigasi).
  - File skill rusak → per-file `try/except` (termitigasi).
  - Impor `skills_loader` gagal → regresi; mitigasi: modul stdlib-only & uji `py_compile`.
  - Perilaku persona berubah → `compose_system_prompt` menghasilkan output identik saat skill kosong (termitigasi).

---

## 9. Pertanyaan Terbuka Sisa (Zero Implicit Intent)

Tidak ada pertanyaan blocking. Dua catatan keputusan yang dapat dioverride user:
1. **Utilitas `trim_to_budget`**: default diduplikasi mandiri di `skills_loader.py` (zero coupling). Alternatif: ekstrak ke `bot/text_budget.py`.
2. **Nama header blok skill**: default `"SKILLS (gaya & keterampilan — ikuti):"`.

> Bila kedua catatan di atas disetujui (atau user memilih default), Fase 3 (Tasks) dapat dimulai.