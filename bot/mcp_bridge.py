import time
import requests

# IP Server HP 8GB dan Port agentmemory
BASE_URL = "http://127.0.0.1:3111"

# Default pembatas (selaras dengan konstanta di krieva_bot.py)
DEFAULT_RECALL_LIMIT = 3
DEFAULT_RECALL_MAX_CHARS = 350 * 4  # RECALL_BUDGET_TOKENS * CHARS_PER_TOKEN
DEFAULT_CONN_TTL_SEC = 30


class AgentMemoryBridge:
    def __init__(self):
        self.is_connected = False
        self._last_ok_ts = 0.0
        self._conn_ttl = DEFAULT_CONN_TTL_SEC

    def connect(self, force=False):
        """Cek koneksi server dengan cache TTL. Health-check hanya bila TTL lewat/force."""
        now = time.monotonic()
        if not force and self.is_connected and (now - self._last_ok_ts) < self._conn_ttl:
            return
        try:
            response = requests.get(f"{BASE_URL}/health", timeout=3)
            # Asumsikan server hidup selama tidak error (endpoint health opsional).
            self.is_connected = True
            self._last_ok_ts = now
            print(f"✅ Terhubung ke AgentMemory Server (status: {response.status_code}).")
        except Exception as e:
            self.is_connected = False
            self._last_ok_ts = 0.0
            print(f"❌ Gagal terhubung ke Server: {e}")

    def remember(self, role: str, content: str):
        """Menyimpan percakapan ke memori utama.
        Return: dict {"ok": bool, "status": int, "reason": str}
        """
        if not self.is_connected:
            return {"ok": False, "status": 0, "reason": "Not connected"}
        try:
            payload = {"role": role, "content": content}
            response = requests.post(f"{BASE_URL}/remember", json=payload, timeout=30)
            return {
                "ok": response.status_code == 200,
                "status": response.status_code,
                "reason": "OK" if response.status_code == 200 else f"HTTP {response.status_code}"
            }
        except Exception as e:
            print(f"❌ Gagal menyimpan memori: {e}")
            return {"ok": False, "status": -1, "reason": str(e)}

    def recall(self, query: str, limit: int = DEFAULT_RECALL_LIMIT, max_chars: int = DEFAULT_RECALL_MAX_CHARS):
        """Ambil konteks memori, dibatasi jumlah item dan panjang (ramah token)."""
        if not self.is_connected:
            return ""
        try:
            params = {"query": query, "limit": limit}
            response = requests.get(f"{BASE_URL}/recall", params=params, timeout=30)
            if response.status_code != 200:
                return ""
            data = response.json()
            if isinstance(data, list):
                items = [str(item.get('content', item)) if isinstance(item, dict) else str(item) for item in data]
            elif isinstance(data, dict):
                items = [str(data.get("context", data.get("result", data)))]
            else:
                items = [str(data)]
            text = "\n".join(items[:limit])
            return self._trim(text, max_chars)
        except Exception as e:
            print(f"❌ Gagal mengambil memori: {e}")
            return ""

    @staticmethod
    def _trim(text, max_chars):
        """Pangkas teks ke max_chars pada batas kata + '…'."""
        if not text or max_chars <= 0:
            return ""
        if len(text) <= max_chars:
            return text
        truncated = text[:max_chars]
        if " " in truncated:
            truncated = truncated[:truncated.rfind(" ")]
        while truncated and len(truncated) + 1 > max_chars:
            truncated = truncated[:-1]
        return truncated.rstrip() + "…"