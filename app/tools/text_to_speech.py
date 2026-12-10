from __future__ import annotations

from pathlib import Path

from gtts import gTTS

MAX_TTS_CHARS = 5000

# Subset aligned with SNPro_System speech_helpers.SUPPORTED_LANGUAGES.
SUPPORTED_LANGUAGES: dict[str, str] = {
    "en": "English",
    "km": "Khmer",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "zh": "Chinese",
    "ja": "Japanese",
    "ko": "Korean",
    "vi": "Vietnamese",
    "th": "Thai",
    "pt": "Portuguese",
    "it": "Italian",
}

# Subset aligned with SNPro_System TTS_ACCENTS.
TTS_ACCENTS: dict[str, str] = {
    "com": "US English",
    "co.uk": "British English",
    "com.au": "Australian English",
}


def generate_tts_mp3(text: str, lang: str, out_dir: Path, *, slow: bool = False, tld: str = "com") -> Path:
    text = (text or "").strip()
    if not text:
        raise ValueError("Text is required")
    if len(text) > MAX_TTS_CHARS:
        raise ValueError(f"Text is too long (max {MAX_TTS_CHARS} characters)")
    if lang not in SUPPORTED_LANGUAGES:
        lang = "en"
    if tld not in TTS_ACCENTS:
        tld = "com"

    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "speech.mp3"
    tts = gTTS(text=text, lang=lang, slow=slow, tld=tld)
    tts.save(str(out_file))
    return out_file
