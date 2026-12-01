# 🧠 Krieva V2 - Personal AI Assistant & Memory Server

Sistem asisten AI pribadi dengan arsitektur **modular, offline-first, dan terminal-centric**. Terdiri dari dua komponen utama:

## 📁 Struktur Repositori
- **`/bot`**: Bot Telegram (Krieva) yang menangani interaksi user, multi-provider AI, dan integrasi dengan memory server.
- **`/memory_server`**: Server Flask (port 3111) yang menangani penyimpanan memori jangka panjang dengan **Hybrid Search (RRF)**, **Vector Embedding**, **Knowledge Graph**, dan **PRM Scoring**.

## 🚀 Fitur Utama
- **Multi-Provider AI:** Dukungan Groq, OpenAI, NVIDIA, OpenRouter via Smart Vault.
- **Memory Jangka Panjang:** Mengingat percakapan, instruksi, dan preferensi user.
- **Anti-Halusinasi:** PRM (Skor 1-10) dan Threshold 0.65 mencegah memori sampah.
- **Knowledge Graph:** Menghubungkan konsep (1.200+ relasi).
- **Time-Decay:** Melupakan memori sampah secara otomatis.

## 🛠️ Cara Menjalankan
1.  **Clone repositori ini:**
    ```bash
    git clone https://github.com/USERNAME/krieva-v2.git
    cd krieva-v2
    ```
2.  **Siapkan Environment:**
    - Buat file `api_vault.json` (lihat contoh di `api_vault.json.example` jika ada).
    - Buat file `.env` berisi `TELEGRAM_BOT_TOKEN=...`.
3.  **Jalankan Memory Server:**
    ```bash
    cd memory_server
    python memory_server.py
    ```
4.  **Jalankan Bot:**
    ```bash
    cd bot
    python krieva_bot.py
    ```

## 🔐 Keamanan
- **JANGAN** commit `api_vault.json`, `.env`, `memories.json`, atau `knowledge_graph.json`.
- File-file tersebut sudah masuk `.gitignore`.

## 📜 Lisensi
Private Project - Al Isman
