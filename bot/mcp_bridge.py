import requests

# IP Server HP 8GB dan Port agentmemory
BASE_URL = "http://127.0.0.1:3111"

class AgentMemoryBridge:
    def __init__(self):
        self.is_connected = False

    def connect(self):
        """Mengecek apakah server agentmemory hidup."""
        try:
            # Cek endpoint health (jika ada) atau sekedar ping ke base URL
            response = requests.get(f"{BASE_URL}/health", timeout=3)
            if response.status_code == 200:
                print("✅ Berhasil terhubung ke AgentMemory Server di HP 8GB!")
                self.is_connected = True
            else:
                # Jika endpoint health tidak ada, asumsikan server hidup selama tidak error
                print("✅ Server merespons (status: {response.status_code}).")
                self.is_connected = True
        except Exception as e:
            print(f"❌ Gagal terhubung ke Server: {e}")
            self.is_connected = False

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

    def recall(self, query: str, limit: int = 3):
        """Mengambil konteks dari memori utama di HP Server."""
        if not self.is_connected: return ""
        try:
            params = {"query": query, "limit": limit}
            response = requests.get(f"{BASE_URL}/recall", params=params, timeout=30)
            if response.status_code == 200:
                data = response.json()
                # Jika server mengembalikan list atau string
                if isinstance(data, list):
                    return "\n".join([str(item.get('content', item)) for item in data])
                elif isinstance(data, dict):
                    return str(data.get("context", data.get("result", data)))
                return str(data)
            return ""
        except Exception as e:
            print(f"❌ Gagal mengambil memori: {e}")
            return ""
