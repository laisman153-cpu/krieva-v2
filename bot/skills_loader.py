import glob
import os
from pathlib import Path

SKILLS_DIR = str(Path(__file__).resolve().parent.parent / "skills")
SKILLS_BUDGET_TOKENS = 200
CHARS_PER_TOKEN = 4

SKILLS_HEADER = "SKILLS (gaya & keterampilan — ikuti):\n"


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


def load_skills(skills_dir=SKILLS_DIR):
    """Baca semua file *.md di skills/ (urut nama), gabungkan. '' bila kosong/tidak ada/error."""
    try:
        files = sorted(glob.glob(os.path.join(skills_dir, "*.md")))
    except Exception:
        return ""
    if not files:
        return ""
    parts = []
    for path in files:
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read().strip()
            if text:
                parts.append(text)
        except Exception:
            continue
    return "\n\n".join(parts)


def build_skills_context(skills_text):
    """Bungkus blok skill dengan header dan pangkas ke SKILLS_BUDGET_TOKENS. '' bila kosong."""
    body = (skills_text or "").strip()
    if not body:
        return ""
    composed = SKILLS_HEADER + body
    return trim_to_budget(composed, SKILLS_BUDGET_TOKENS)


def compose_system_prompt(persona, memory_context, skills_context):
    """Susun system prompt: persona + konteks memori + (opsional) blok skill."""
    prompt = persona.format(memory_context=memory_context or "")
    if skills_context:
        prompt = prompt + "\n\n" + skills_context
    return prompt