#!/usr/bin/env bash
echo "=== [Agent Hook] Memulai Pemeriksaan Otomatis ==="

# 1. Cek status file spesifikasi
if [ ! -s ".specs/01-requirements.md" ]; then
  echo "⚠️ Peringatan: .specs/01-requirements.md masih kosong!"
fi

# 2. Jalankan linter/test otomatis sesuai bahasa yang terdeteksi
if [ -f "package.json" ]; then
  echo "🔍 Menjalankan pengecekan Node.js..."
  npm test --if-present
elif [ -f "requirements.txt" ] || ls *.py 1> /dev/null 2>&1; then
  echo "🔍 Memeriksa sintaks Python..."
  python3 -m py_compile *.py 2>/dev/null || true
fi

echo "✅ [Agent Hook] Pemeriksaan selesai."
