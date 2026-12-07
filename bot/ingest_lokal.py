#!/usr/bin/env python3
"""
INGEST LOKAL KETIKAN
Membaca file .txt dari wadah_ketikan/, memotong per timestamp [HH:MM:SS],
memfilter sampah, lalu mengirimkannya ke memory server (/remember).
"""
import os
import time
import sys
import re
import glob
import shutil
import requests
from datetime import datetime
from pathlib import Path

# ─── KONFIGURASI ───
BASE_DIR = Path.home() / "krieva"
WADAH_DIR = Path("/storage/emulated/0/Documents/Wadah_ketikan")
HP2_DIR = Path.home() / "krieva" / "wadah_ketikan" / "_hp2"
PROCESSED_DIR = WADAH_DIR / ".processed"
MEMORY_URL = "http://127.0.0.1:3111/remember"
OTAK2_DIR = Path(os.environ.get("OTAK2_DIR", str(Path.home() / "hp-termux" / "otak2")))
OTAK2_INBOX = OTAK2_DIR / "inbox"
OTAK2_PROJECTS = OTAK2_DIR / "projects"
OTAK2_ARCHIVE = OTAK2_DIR / "archive"
for d in (OTAK2_INBOX, OTAK2_PROJECTS, OTAK2_ARCHIVE):
    d.mkdir(parents=True, exist_ok=True)
DATA_URL = "http://127.0.0.1:3111/api/data"

# ─── KONFIGURASI 3 LAPIS ───
LOCK_FILE = Path.home() / "krieva" / ".ingest.lock"
DAILY_COUNT_FILE = Path.home() / "krieva" / ".ingest_daily_count"
DAILY_DATE_FILE = Path.home() / "krieva" / ".ingest_daily_date"
MAX_ITEMS_PER_RUN = 10
MAX_DURATION_SECONDS = 240
MAX_DAILY_ITEMS = 800

def check_daily_limit():
    """Cek apakah sudah melewati batas harian."""
    today = datetime.now().strftime("%Y-%m-%d")
    if DAILY_DATE_FILE.exists():
        last_date = DAILY_DATE_FILE.read_text().strip()
        if last_date != today:
            DAILY_COUNT_FILE.write_text("0")
            DAILY_DATE_FILE.write_text(today)
            return 0
    else:
        DAILY_COUNT_FILE.write_text("0")
        DAILY_DATE_FILE.write_text(today)
        return 0
    if DAILY_COUNT_FILE.exists():
        return int(DAILY_COUNT_FILE.read_text().strip() or "0")
    return 0

def increment_daily_count():
    """Tambah counter harian."""
    current = check_daily_limit()
    DAILY_COUNT_FILE.write_text(str(current + 1))

def acquire_lock():
    """Coba ambil lock. Return True jika berhasil."""
    if LOCK_FILE.exists():
        try:
            pid = int(LOCK_FILE.read_text().strip())
            os.kill(pid, 0)
            return False
        except (OSError, ValueError):
            LOCK_FILE.unlink(missing_ok=True)
    LOCK_FILE.write_text(str(os.getpid()))
    return True

def release_lock():
    """Lepas lock."""
    LOCK_FILE.unlink(missing_ok=True)

def load_existing_contents():
    """Ambil semua content dari memories.json (untuk cek duplikat)."""
    try:
        r = requests.get(DATA_URL, timeout=30)
        if r.status_code != 200:
            return set()
        data = r.json()
        mems = data.get("memories", [])
        contents = set()
        for m in mems:
            c = normalize_text(m.get("content", ""))
            if c:
                contents.add(c)
        return contents
    except Exception as e:
        print(f"⚠️ Gagal load memori lama: {e}")
        return set()


# ─── ATURAN FILTER ───
PLACEHOLDERS = ["Ketik pesan", "Ok opsi", "Ok", "Halo", "Test"]
MIN_WORDS = 5  # Minimal 5 kata agar tidak butuh konteks

def parse_file(filepath):
    """Membaca file, memotong per timestamp [HH:MM:SS]."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    # Regex untuk memisahkan berdasarkan timestamp [HH:MM:SS]
    # Hasilnya: list of tuples (timestamp, isi)
    pattern = re.compile(r'\[(\d{2}:\d{2}:\d{2})\]\s*(.*?)(?=\[\d{2}:\d{2}:\d{2}\]|$)', re.DOTALL)
    matches = pattern.findall(content)
    
    entries = []
    for ts, text in matches:
        text = text.strip()
        if text:
            entries.append((ts, text))
    return entries

def is_terminal_output(text):
    """Deteksi apakah teks adalah output terminal (kode, path, error)."""
    patterns = [
        r'➜\s',                            # Prompt zsh
        r'\$\s+\w+',                     # Prompt shell: $ command
        r'/workspaces/',                   # Path Codespaces
        r'/data/data/com\.termux/',       # Path Termux
        r'^\s*\d+\s+\S+\s*$',           # Output wc: "84 file.txt"
        r'Traceback \(most recent call last\)',
        r'^\s+File ".*", line \d+',
        r'^\s+[A-Z][a-zA-Z]+Error:',      # Exception class
        r'\bkg\.edges\b',
        r'\bkg\.nodes\b',
        r'\brel\.target\b',
        r'\brel\.relation\b',
        r'\brel\.source\b',
        r'^\s*def \w+\(',
        r'^\s*class \w+',
        r'^\s*import \w+',
        r'^\s*from \w+ import',
        r'^\s*@app\.route',
        r'^\s*if __name__',
    ]
    import re
    for pattern in patterns:
        if re.search(pattern, text, re.MULTILINE):
            return True
    return False


def is_placeholder(text):
    """Cek apakah teks ini placeholder/sampah."""
    text_lower = text.lower().strip()
    if not text_lower:
        return True
    # Jika teks persis ada di daftar placeholder
    if text_lower in [p.lower() for p in PLACEHOLDERS]:
        return True
    # Jika hanya berisi simbol/karakter non-alfanumerik
    if not re.search(r'[a-zA-Z0-9]', text):
        return True
    return False

def normalize_text(text):
    """Normalisasi teks untuk dedup: strip prefix [..], lowercase, collapse whitespace."""
    text = re.sub(r'^\[[^\]]+\]\s*', '', text or "")
    return " ".join(text.lower().split())
    """Buat slug dari 4 kata pertama teks."""
    words = re.sub(r'[^a-zA-Z0-9\s]', '', text).split()[:4]
    slug = "-".join(w.lower() for w in words) if words else "entry"
    return slug[:40]


def write_otak2_entry(source_label, ts, text, date_str):
    """Tulis satu entri valid sebagai .md ke inbox/ Otak2. Return path file."""
    OTAK2_INBOX.mkdir(parents=True, exist_ok=True)
    word_count = len(text.split())
    now = datetime.now().strftime("%Y%m%d-%H%M%S")
    slug = slugify(text)
    filename = f"{now}-{slug}.md"
    path = OTAK2_INBOX / filename
    frontmatter = (
        "---\n"
        f"source: {source_label}\n"
        f"timestamp: {ts}\n"
        f"date: {date_str}\n"
        f"words: {word_count}\n"
        "---\n"
    )
    path.write_text(frontmatter + text + "\n", encoding="utf-8")
    return path
def load_otak2_contents():
    """Ambil semua body text dari file .md Otak2 untuk cek duplikat."""
    contents = set()
    for sub in (OTAK2_INBOX, OTAK2_PROJECTS, OTAK2_ARCHIVE):
        if not sub.exists():
            continue
        for p in sub.glob("*.md"):
            try:
                text = p.read_text(encoding="utf-8")
                if text.startswith("---"):
                    parts = text.split("---", 2)
                    body = parts[2].strip() if len(parts) >= 3 else text.strip()
                else:
                    body = text.strip()
                if body:
                    contents.add(normalize_text(body))
            except Exception:
                continue
    return contents


def ingest_file(filepath, source_label, existing_contents, counter):
    """Proses 1 file dan kirim ke memory server."""
    print(f"\n📄 Memproses: {filepath.name}")
    entries = parse_file(filepath)
    
    if not entries:
        print("   ⚠️ Tidak ada entri valid.")
        return 0, 0, False

    sent_count = 0
    skipped_count = 0
    previous_context = None
    seen_texts = set()  # Filter duplikat

    for ts, text in entries:
        # Cek batching & timeout
        if counter["processed"] >= MAX_ITEMS_PER_RUN:
            print(f"   ⏸️ Batas {MAX_ITEMS_PER_RUN} ketikan/run tercapai, stop.")
            return sent_count, skipped_count, True
        if time.time() - counter["start"] > MAX_DURATION_SECONDS:
            print(f"   ⏰ Timeout {MAX_DURATION_SECONDS}s tercapai, stop.")
            return sent_count, skipped_count, True

        # Cek duplikat
        if text in seen_texts:
            print(f'   🔁 Skip duplikat: [{ts}] {text[:30]}...')
            skipped_count += 1
            continue
        seen_texts.add(text)

        # Cek duplikat global (memory server + Otak2)
        if normalize_text(text) in existing_contents:
            print(f'   🔁 Skip sudah ada: [{ts}] {text[:30]}...')
            skipped_count += 1
            continue
        if is_terminal_output(text):
            print(f"   🖥️ Skip output terminal: [{ts}] {text[:30]}...")
            skipped_count += 1
            continue

        # Cek placeholder
        if is_placeholder(text):
            print(f"   🗑️ Skip placeholder: [{ts}] {text[:30]}...")
            skipped_count += 1
            continue

        # Cek jumlah kata
        word_count = len(text.split())
        date_str = datetime.now().strftime("%Y-%m-%d")
        
        # Format content
        if word_count < MIN_WORDS and previous_context:
            # Gabung dengan konteks sebelumnya
            prev_ts, prev_text = previous_context
            content = f"[Catatan {source_label} {date_str} {ts}] {text}\n(Konteks sebelumnya [{prev_ts}]: {prev_text})"
        else:
            content = f"[Catatan {source_label} {date_str} {ts}] {text}"

        # Tulis ke Otak2 (bukan memory server)
        try:
            otak_path = write_otak2_entry(source_label, ts, text, date_str)
            sent_count += 1
            increment_daily_count()
            print(f"   ✅ Otak2: [{ts}] {text[:40]}... -> {otak_path.name}")
        except Exception as e:
            print(f"   ❌ Gagal tulis Otak2 [{ts}]: {e}")

        # Simpan sebagai konteks untuk iterasi berikutnya
        previous_context = (ts, text)

        # Simpan sebagai konteks untuk iterasi berikutnya
        previous_context = (ts, text)

    return sent_count, skipped_count, False

def main():
    print("=" * 60)
    print("🚀 INGEST LOKAL KETIKAN (HP UTAMA)")
    print("=" * 60)

    # ─── LAPIS 1: Cek daily limit ───
    daily_count = check_daily_limit()
    if daily_count >= MAX_DAILY_ITEMS:
        print(f"⏸️ Daily limit ({MAX_DAILY_ITEMS}) tercapai. Skip sampai besok.")
        return

    # ─── LAPIS 2: Cek lock ───
    if not acquire_lock():
        print("⏭️ Ingest lain sedang berjalan. Skip.")
        return

    try:
        if not WADAH_DIR.exists():
            print(f"❌ Folder {WADAH_DIR} tidak ditemukan.")
            return

        # Cari file dari DUA lokasi
        files_utama = list(WADAH_DIR.glob("*.txt"))
        files_hp2 = list(HP2_DIR.glob("*.txt")) if HP2_DIR.exists() else []

        if not files_utama and not files_hp2:
            print("ℹ️ Tidak ada file .txt di wadah_ketikan/ atau _hp2/")
            return

        print(f"📂 File HP Utama: {len(files_utama)}")
        print(f"📂 File HP Kedua: {len(files_hp2)}")
        print()

        # Load memori lama (untuk cek duplikat)
        print("🔍 Mengambil daftar memori lama untuk cek duplikat...")
        existing_contents = load_existing_contents()
        otak_contents = load_otak2_contents()
        existing_contents = existing_contents | otak_contents
        print(f"   ✅ {len(existing_contents)} memori lama terdeteksi (incl Otak2)")
        print()

        # Init counter
        counter = {"processed": 0, "start": time.time(), "files_processed": 0}

        total_sent = 0
        total_skipped = 0
        stopped = False

        # ─── Proses file HP Utama ───
        for f in files_utama:
            if stopped: break
            sent, skipped, stopped = ingest_file(f, "HP-Utama", existing_contents, counter)
            total_sent += sent
            total_skipped += skipped
            counter["files_processed"] += 1
            if not stopped:
                PROCESSED_DIR.mkdir(exist_ok=True)
                target = PROCESSED_DIR / f.name
                shutil.move(str(f), str(target))
                print(f"   📦 File dipindah ke .processed/{f.name}")

        # ─── Proses file HP Kedua ───
        for f in files_hp2:
            if stopped: break
            sent, skipped, stopped = ingest_file(f, "HP-Kedua", existing_contents, counter)
            total_sent += sent
            total_skipped += skipped
            counter["files_processed"] += 1
            if not stopped:
                hp2_processed = HP2_DIR / ".processed"
                hp2_processed.mkdir(exist_ok=True)
                target = hp2_processed / f.name
                shutil.move(str(f), str(target))
                print(f"   📦 File dipindah ke _hp2/.processed/{f.name}")

        print("\n" + "=" * 60)
        print(f"📊 RINGKASAN: {total_sent} dikirim, {total_skipped} dibuang")
        if stopped:
            print("⏸️ Dihentikan (batching/timeout). Sisa file diproses run berikutnya.")
        print("=" * 60)
    finally:
        release_lock()


if __name__ == "__main__":
    main()
