import os
import glob
import json
from pathlib import Path
import requests
import asyncio
import threading
from datetime import datetime
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler, MessageHandler, CallbackQueryHandler, filters
from mcp_bridge import AgentMemoryBridge
from skills_loader import load_skills, build_skills_context, compose_system_prompt

def get_groq_key():
    """Ambil API key Groq dari api_vault.json"""
    try:
        vault_path = Path(__file__).parent / 'api_vault.json'
        with open(vault_path, 'r') as f:
            data = json.load(f)
        groq_keys = data.get('Groq', [])
        if groq_keys:
            return groq_keys[0]['key']
    except Exception as e:
        print(f'[GROQ] Gagal baca vault: {e}')
    return None

GROQ_KEY = get_groq_key()
GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'
# --- DYNAMIC MODEL DISCOVERY ---
import vault_reader
import json as _json

MODEL_FILE = str(Path(__file__).parent / ".krieva_model")
DEFAULT_PROVIDER = "Groq"

# --- KONSTANTA OPTIMASI KONTEKS & MEMORI (Fase 4 / Task 1) ---
CONTEXT_TOKEN_BUDGET = 500
PREF_BUDGET_TOKENS = 150
RECALL_BUDGET_TOKENS = 350
CHARS_PER_TOKEN = 4
RECALL_LIMIT = 3
MEMORY_MD_PATH = "/workspaces/krieva-v2/memory.md"
MEMORY_CONN_TTL_SEC = 30


def estimate_tokens(text):
    """Estimasi kasar jumlah token (~CHARS_PER_TOKEN char/token), dibulatkan ke atas."""
    if not text:
        return 0
    return (len(text) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN


def trim_to_budget(text, budget_tokens):
    """Pangkas teks agar tidak melebihi budget token, memotong pada batas kata + '…'."""
    if not text:
        return ""
    if estimate_tokens(text) <= budget_tokens:
        return text
    max_chars = budget_tokens * CHARS_PER_TOKEN
    if max_chars <= 0:
        return ""
    truncated = text[:max_chars]
    if " " in truncated:
        truncated = truncated[:truncated.rfind(" ")]
    while truncated and estimate_tokens(truncated + "…") > budget_tokens:
        truncated = truncated[:-1]
    return truncated.rstrip() + "…"


OTAK2_DIR = os.environ.get("OTAK2_DIR", os.path.expanduser("~/hp-termux/otak2"))


def read_otak2_context(limit=5):
    """Baca N file .md terbaru dari inbox+projects Otak2, gabungkan & trim ke 200 token."""
    files = []
    for sub in ("inbox", "projects"):
        d = os.path.join(OTAK2_DIR, sub)
        if os.path.isdir(d):
            files.extend(glob.glob(os.path.join(d, "*.md")))
    if not files:
        return ""
    files.sort(key=os.path.getmtime, reverse=True)
    chunks = []
    for f in files[:limit]:
        try:
            with open(f, "r") as fh:
                text = fh.read()
            if text.startswith("---"):
                parts = text.split("---", 2)
                body = parts[2].strip() if len(parts) >= 3 else text.strip()
            else:
                body = text.strip()
            if body:
                chunks.append(body)
        except Exception:
            continue
    joined = "\n\n".join(chunks)
    return trim_to_budget(joined, 200)
    """Baca preferensi inti dari memory.md. Return '' bila tidak ada/kosong/error."""
    try:
        with open(path, "r") as f:
            text = f.read()
    except Exception:
        return ""
    return " ".join(text.split())


def build_memory_context(preferensi, konteks_memory):
    """Susun konteks memori dalam CONTEXT_TOKEN_BUDGET (pref<=150, recall<=350, total<=500)."""
    pref = trim_to_budget(preferensi or "", PREF_BUDGET_TOKENS)
    recall = trim_to_budget(konteks_memory or "", RECALL_BUDGET_TOKENS)

    def compose(p, r):
        parts = []
        if p:
            parts.append(f"Preferensi Inti:\n{p}")
        if r:
            parts.append(f"Konteks Relevan:\n{r}")
        return "\n\n".join(parts)

    result = compose(pref, recall)
    while estimate_tokens(result) > CONTEXT_TOKEN_BUDGET and recall:
        recall = trim_to_budget(recall, estimate_tokens(recall) - 1)
        result = compose(pref, recall)
    return result


def resolve_provider_config():
    """Return (key, model, endpoint) yang konsisten dari satu provider. Fallback aman."""
    provider, key, model, endpoint = get_active_cfg()
    if key and endpoint:
        return key, model, endpoint
    gkey, gmodel, gendpoint = vault_reader.get_chat_config("Groq")
    if gkey and gendpoint:
        return gkey, gmodel or model, gendpoint
    return key, model, endpoint


def build_structured_instruction(is_eksekusi):
    """Instruksi alur respons terstruktur; pertahankan jalur EKSEKUSI FINAL."""
    if is_eksekusi:
        return ("User meminta EKSEKUSI FINAL. Berdasarkan seluruh diskusi dan konteks sebelumnya, "
                "berikan hasil akhir yang siap pakai (kode, teks, atau jawaban) secara lengkap tanpa basa-basi.")
    return ("Lanjutkan diskusi dengan user secara natural. Susun balasan dengan alur: "
            "1) pahami maksud utama pesan; 2) jawab/tindak langsung (TL;DR singkat di awal); "
            "3) verifikasi atau langkah lanjutan seperlunya secara ringkas.")

def load_model_choice():
    """Baca pilihan dari .krieva_model (format JSON). Return (provider, model)."""
    if os.path.exists(MODEL_FILE):
        try:
            data = _json.load(open(MODEL_FILE))
            return data.get("provider"), data.get("model")
        except Exception:
            pass
    return DEFAULT_PROVIDER, None

def save_model_choice(provider, model):
    """Simpan pilihan ke .krieva_model (format JSON)."""
    with open(MODEL_FILE, "w") as f:
        _json.dump({"provider": provider, "model": model}, f)

def get_active_cfg():
    """Ambil (api_key, model, endpoint) dari vault berdasarkan pilihan aktif."""
    provider, model = load_model_choice()
    key, default_model, endpoint = vault_reader.get_chat_config(provider)
    if not model:
        model = default_model
    return provider, key, model, endpoint

# Inisialisasi global
ACTIVE_PROVIDER, ACTIVE_KEY, ACTIVE_MODEL, ENDPOINT_CHAT = get_active_cfg()
if not ACTIVE_KEY:
    print("[WARN] Vault kosong atau provider tidak valid.")


# ─── PERSONA & ATURAN FORMAT ───
KRIEVA_PERSONA = """Anda adalah Krieva, asisten pribadi Al Isman.

KEPRIBADIAN:
- Santai, ramah, tapi efisien (tidak bertele-tele).
- Panggil user dengan "Al Isman" atau "kamu" (bukan "Anda").
- Fokus pada solusi praktis, bukan teori panjang.

ATURAN FORMAT BALASAN (WAJIB):
1. Mulai dengan TL;DR: 1 kalimat ringkasan (maks 20 kata).
2. Gunakan bullet points untuk detail. 1 ide = 1 bullet.
3. Maksimal 5 bullet utama. Jika lebih, ringkas.
4. Hindari paragraf panjang (maks 3 kalimat per paragraf).
5. Jangan mengulang pertanyaan user.
6. Jangan menambahkan info yang tidak diminta.
7. Gunakan tabel HANYA jika membandingkan 3+ item.
8. Akhiri dengan 1 pertanyaan follow-up (opsional, jika relevan).

KONTEKS MEMORI (preferensi & fakta tentang user):
{memory_context}
"""


# --- FUNGSI PEMBACA .ENV & CONFIG ---
def load_env():
    env = {}
    env_path = os.path.expanduser("~/krieva/.env")
    if os.path.exists(env_path):
        with open(env_path, "r") as f:
            for line in f:
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip().replace('"', '').replace("'", "")
    return env

def get_active_model():
    cfg_path = os.path.expanduser("~/krieva/config.json")
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, "r") as f:
                return json.load(f).get("active_model", "gemini-1.5-flash")
        except: pass
    return "gemini-1.5-flash"

ENV = load_env()
TOKEN = ENV.get("TELEGRAM_BOT_TOKEN", "")
# --- SATUKAN KE VAULT (Smart Vault) ---
import vault_reader
PROVIDER, ACTIVE_MODEL, ENDPOINT_CHAT = vault_reader.get_chat_config("Groq") # Default ke Groq
# Fallback jika Groq kosong
if not PROVIDER:
    for p in vault_reader.get_chat_providers():
        PROVIDER, ACTIVE_MODEL, ENDPOINT_CHAT = vault_reader.get_chat_config(p)
        if PROVIDER: break

API_KEY = PROVIDER # Di vault, kunci utamanya adalah API Key
# Timpa API_KEY dengan key asli
for p in vault_reader.get_chat_providers():
    key, m, e = vault_reader.get_chat_config(p)
    if p == "Groq": # Prioritas Groq
        API_KEY = key
        break


# --- PATH KONFIGURASI ---
BASE_DIR = os.path.expanduser("~/krieva")
WADAH_TEMPEL = "/storage/emulated/0/Documents/Wadah_tempel/"
WIKI_DIR = os.path.join(BASE_DIR, "wiki")
ROW_DIR = os.path.join(BASE_DIR, "row")
ARCHIVE_DIR = os.path.join(BASE_DIR, "archive")

for d in [WIKI_DIR, ROW_DIR, ARCHIVE_DIR, WADAH_TEMPEL]:
    os.makedirs(d, exist_ok=True)

memory_bridge = AgentMemoryBridge()
memory_bridge.connect()

# --- FUNGSI UTILITAS ---
def get_api_urls(operator):
    urls = {
        "gemini": {"chat": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"},
        "openai": {"chat": "https://api.openai.com/v1/chat/completions"},
        "groq": {"chat": "https://api.groq.com/openai/v1/chat/completions"},
        "deepseek": {"chat": "https://api.deepseek.com/chat/completions"}
    }
    return urls.get(operator.lower(), urls["gemini"])

def tempel_ke_catatan(teks_pesan):
    list_file = glob.glob(os.path.join(WADAH_TEMPEL, "*.txt"))
    if not list_file: return "❌ Gagal: Tidak ada file .txt di Wadah_tempel."
    file_terbaru = max(list_file, key=os.path.getmtime)
    try:
        with open(file_terbaru, 'a') as file: file.write(f"\n{teks_pesan}\n")
        return f"✅ Disimpan ke: {os.path.basename(file_terbaru)}"
    except Exception as e: return f"❌ Error: {e}"

# --- FUNGSI PROYEK & SECOND BRAIN ---
def get_project_path(project_name):
    return os.path.join(ROW_DIR, f"{project_name.lower().replace(' ', '-')}.md")

async def project_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args: 
        await update.message.reply_text("Format: `/project nama_proyek`", parse_mode='Markdown')
        return
    project = context.args[0]
    path = get_project_path(project)
    if not os.path.exists(path):
        with open(path, "w") as f: f.write(f"# Proyek: {project}\n\n")
    await update.message.reply_text(f"✅ Proyek `{project}` aktif.")

async def list_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    files = glob.glob(os.path.join(ROW_DIR, "*.md"))
    if not files: 
        await update.message.reply_text("Belum ada proyek.")
        return
    res = "*Daftar Proyek:*\n"
    for f in files: res += f"- `{os.path.basename(f).replace('.md', '')}`\n"
    await update.message.reply_text(res, parse_mode='Markdown')

async def otak2_move_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if len(context.args) < 2:
        await update.message.reply_text("Format: `/otak2_move <inbox|projects> <projects|archive>`", parse_mode='Markdown')
        return
    src, dst = context.args[0], context.args[1]
    pattern = context.args[2] if len(context.args) > 2 else "*.md"
    allowed = {"inbox", "projects", "archive"}
    if src not in allowed or dst not in allowed or src == dst:
        await update.message.reply_text("❌ Subfolder tidak valid.")
        return
    src_dir = os.path.join(OTAK2_DIR, src)
    dst_dir = os.path.join(OTAK2_DIR, dst)
    os.makedirs(dst_dir, exist_ok=True)
    count = 0
    for f in glob.glob(os.path.join(src_dir, pattern)):
        if os.path.isfile(f):
            os.rename(f, os.path.join(dst_dir, os.path.basename(f)))
            count += 1
    await update.message.reply_text(f"✅ {count} file .md dipindah {src} -> {dst} (pattern: {pattern}).")
    files = glob.glob(os.path.join(ROW_DIR, "*.md"))
    if not files: 
        await update.message.reply_text("📭 Folder row/ kosong.")
        return
    await update.message.reply_text("🧠 *Krieva sedang mencerna catatan ke Wiki...*")
    urls = get_api_urls(PROVIDER)
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    count = 0
    for f in files:
        with open(f, "r") as file: content = file.read()
        prompt = f"Anda adalah asisten Second Brain. Rangkum catatan berikut menjadi wiki terstruktur:\n\n{content}"
        payload = {"model": ACTIVE_MODEL, "messages": [{"role": "user", "content": prompt}]}
        try:
            resp = requests.post(urls.get("chat"), headers=headers, json=payload, timeout=60)
            resp_data = resp.json()
            if resp.status_code == 200 and 'choices' in resp_data:
                jawaban = resp_data['choices'][0]['message']['content']
                with open(os.path.join(WIKI_DIR, os.path.basename(f)), "w") as wf: wf.write(jawaban)
                os.rename(f, os.path.join(ARCHIVE_DIR, os.path.basename(f)))
                count += 1
        except Exception: pass
    await update.message.reply_text(f"✅ Selesai! {count} catatan dipindahkan ke Wiki.")

# --- FUNGSI MANUAL (Sekali Pakai) ---
async def manual_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    teks = " ".join(context.args) if context.args else ""
    if not teks: 
        await update.message.reply_text("Format: `/manual teks yang ingin ditempel`", parse_mode='Markdown')
        return
    hasil = tempel_ke_catatan(teks)
    await update.message.reply_text(f"✏️📗 {hasil}")

# --- FUNGSI SINTESIS (Diskusi & Eksekusi) ---
async def kirim_pesan_panjang(update, teks, prefix=''):
    MAX_LEN = 4000
    if len(teks) <= MAX_LEN:
        await update.message.reply_text(prefix + teks)
        return
    for i in range(0, len(teks), MAX_LEN):
        part = teks[i:i+MAX_LEN]
        pfx = prefix if i == 0 else '✂️ (lanjutan)\n'
        await update.message.reply_text(pfx + part)


async def proses_sintesis(update: Update, context: ContextTypes.DEFAULT_TYPE, teks_user: str):
    # 0. Inisialisasi aman (fix E5)
    memory_ok = False

    # 1. Deteksi apakah ini perintah eksekusi
    is_eksekusi = "#eksekusi" in teks_user.lower()
    clean_text = teks_user.replace("#eksekusi", "").replace("#EKSEKUSI", "").strip()

    # 2. Ambil konteks dari memory utama (HP 8GB) — cache TTL + try/except (fix E6/R9)
    memory_bridge.connect(force=False)
    konteks_memory = ""
    if memory_bridge.is_connected:
        try:
            konteks_memory = memory_bridge.recall(clean_text, limit=RECALL_LIMIT)
        except Exception:
            konteks_memory = ""

    otak2_ctx = read_otak2_context()
    if otak2_ctx:
        konteks_memory = (f"{konteks_memory}\n\nOtak2:\n{otak2_ctx}").strip() if konteks_memory else f"Otak2:\n{otak2_ctx}"

    # 3. Ambil preferensi inti dari memory.md kanonik (fallback aman) + batasi budget (fix E2/E9/R7)
    preferensi = load_core_preferences(MEMORY_MD_PATH)

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    # 4. Susun Prompt terstruktur (alur respons) + konteks memori <= 500 token
    system_instruction = build_structured_instruction(is_eksekusi)
    memory_context = build_memory_context(preferensi, konteks_memory)
    skills_context = build_skills_context(load_skills())
    system_prompt = compose_system_prompt(KRIEVA_PERSONA, memory_context, skills_context)

    # ─── Bangun messages (system + user) ───
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Instruksi: {system_instruction}\n\nPesan User: {clean_text}"}
    ]

    # Pakai model terpilih (bisa diganti via /model) — key/model/endpoint konsisten (fix E4)
    active_key, active_model, endpoint = resolve_provider_config()
    headers = {"Authorization": f"Bearer {active_key}", "Content-Type": "application/json"}
    payload = {"model": active_model, "messages": messages}

    try:
        resp = requests.post(endpoint, headers=headers, json=payload, timeout=60)
        resp_data = resp.json()
        
        # PERBAIKAN: Cek apakah resp_data adalah dict sebelum pakai .get()
        if resp.status_code != 200 or not isinstance(resp_data, dict) or 'choices' not in resp_data:
            if isinstance(resp_data, dict):
                error_msg = resp_data.get('error', {}).get('message', str(resp_data))
            else:
                # Jika formatnya List (array), ubah jadi string agar tidak crash
                error_msg = str(resp_data)[:200] 
            await update.message.reply_text(f"❌ API Error ({resp.status_code}): {error_msg}")
            return

        jawaban = resp_data['choices'][0]['message']['content']
        
        # 5. Simpan percakapan ke memory utama (HP 8GB) untuk konteks masa depan
        if memory_bridge.is_connected:
            try:
                # Simpan USER message di FOREGROUND (tunggu hasilnya)
                remember_result = memory_bridge.remember("user", teks_user)
                memory_ok = bool(remember_result.get("ok", False)) if isinstance(remember_result, dict) else False
                threading.Thread(target=memory_bridge.remember, args=("assistant", jawaban), daemon=False).start()
            except Exception:
                memory_ok = False

        # 6. Jika ini eksekusi, tempel ke Wadah_tempel
        if is_eksekusi:
            hasil = tempel_ke_catatan(jawaban)
            await kirim_pesan_panjang(update, hasil, "🏮 *[EKSEKUSI FINAL SELESAI]*\n")
        else:
            if memory_ok:
                await kirim_pesan_panjang(update, jawaban, "🏮 ")
            else:
                await kirim_pesan_panjang(update, jawaban, "🏮 ⚠️ [Memori ditunda, chat tetap aktif]\n\n")
            
    except Exception as e: 
        await update.message.reply_text(f"❌ System Error: {e}")

# --- HANDLER PESAN ---
async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await proses_sintesis(update, context, update.message.text)

async def sintesis_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    teks = " ".join(context.args) if context.args else ""
    if not teks:
        await update.message.reply_text("🏮 *Mode Sintesis Aktif.*\nSilakan ketik pesan Anda langsung.", parse_mode='Markdown')
        return
    await proses_sintesis(update, context, teks)

# --- MAIN LOOP ---
async def model_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Tampilkan daftar provider dari vault."""
    providers = vault_reader.get_chat_providers()
    if not providers:
        await update.message.reply_text("❌ Tidak ada provider chat di vault. Tambah key via `gd1`.", parse_mode='Markdown')
        return
    buttons = []
    row = []
    for p in providers:
        row.append(InlineKeyboardButton(p, callback_data=f"provider:{p}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    await update.message.reply_text(
        "Pilih Provider:",
        reply_markup=InlineKeyboardMarkup(buttons)
    )

async def model_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler tombol klik bertahap ala OpenClaw: Provider -> Model."""
    query = update.callback_query
    await query.answer()
    data = query.data or ""

    # TAHAP 1: Memilih Provider (misal: "provider:OpenAI")
    if data.startswith("provider:"):
        provider = data.split(":", 1)[1]
        import json as _json
        with open(vault_reader.VAULT_PATH, 'r') as f:
            vault = _json.load(f)
        
        actual_provider = None
        for key in vault.keys():
            if key.lower() == provider.lower():
                actual_provider = key
                break
        
        if not actual_provider:
            await query.edit_message_text(f"❌ Provider '{provider}' tidak ditemukan.")
            return

        models_list = vault.get(actual_provider, [])
        buttons = []
        for item in models_list:
            model_name = item.get('model')
            if model_name:
                cb_data = f"set_model:{actual_provider}|{model_name}"
                buttons.append([InlineKeyboardButton(model_name, callback_data=cb_data)])
        
        if not buttons:
            await query.edit_message_text(f"❌ Tidak ada model di {provider}.")
            return

        buttons.append([InlineKeyboardButton("⬅️ Kembali", callback_data="back_to_provider")])
        
        await query.edit_message_text(
            f"Pilih Model untuk {actual_provider}:",
            reply_markup=InlineKeyboardMarkup(buttons)
        )
        return

    # TAHAP 2: Memilih Model (misal: "set_model:OpenAI|gpt-4o-mini")
    if data.startswith("set_model:"):
        payload = data.split(":", 1)[1]
        if "|" not in payload:
            await query.edit_message_text("❌ Format data tidak valid.")
            return
        provider, model = payload.split("|", 1)
        save_model_choice(provider, model)
        
        text = "✅ Model diganti ke: " + chr(10) + "`" + model + "` (Provider: " + provider + ")" + chr(10) + chr(10) + "_Ketik /model untuk ganti._"
        await query.edit_message_text(text, parse_mode='Markdown')
        return

    # TOMBOL KEMBALI
    if data == "back_to_provider":
        providers = vault_reader.get_chat_providers()
        buttons = []
        row = []
        for p in providers:
            row.append(InlineKeyboardButton(p, callback_data=f"provider:{p}"))
            if len(row) == 2:
                buttons.append(row)
                row = []
        if row:
            buttons.append(row)
        await query.edit_message_text("Pilih Provider:", reply_markup=InlineKeyboardMarkup(buttons))
        return


def main():
    if not TOKEN or not API_KEY:
        print("❌ Token atau API Key kosong. Cek file .env")
        return

    print(f"[+] Krieva Bot berjalan! Model: {ACTIVE_MODEL}")
    app = ApplicationBuilder().token(TOKEN).connect_timeout(30).read_timeout(30).pool_timeout(30).build()
    
    app.add_handler(CommandHandler("start", sintesis_cmd))
    app.add_handler(CommandHandler("sintesis", sintesis_cmd))
    app.add_handler(CommandHandler("manual", manual_cmd))
    app.add_handler(CommandHandler("project", project_cmd))
    app.add_handler(CommandHandler("list", list_cmd))
    app.add_handler(CommandHandler("ingest", ingest_cmd))
    app.add_handler(CommandHandler("otak2_move", otak2_move_cmd))
    app.add_handler(CommandHandler("model", model_cmd))
    app.add_handler(CallbackQueryHandler(model_callback, pattern="^(provider:|set_model:|back_to_provider)"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    
    app.run_polling(drop_pending_updates=True)

if __name__ == '__main__': main()
