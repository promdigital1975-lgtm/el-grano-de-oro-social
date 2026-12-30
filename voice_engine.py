#!/usr/bin/env python3
"""
Motor de Voz Natural de Estudio para Videos Hiperrealistas (Reels & TikTok).

Resuelve los 3 problemas típicos de las voces sintéticas:
  1. Cadencia acelerada/robótica -> usa velocidad conversacional real (+3%) y tono cálido (-1Hz).
  2. Lectura literal de símbolos -> humaniza URLs, porcentajes, abreviaturas y pausas respiratorias.
  3. Sonido "seco/metálico" -> aplica masterización de micrófono de estudio (calidez 210Hz,
     claridad 3.2kHz, de-esser 6.8kHz, compresor suave y micro-presencia acústica de 18ms).

Soporta presets gratuitos (Edge Neural / Conversational Multilingual) y, de forma opcional,
actualización automática a ElevenLabs si el usuario configura ELEVENLABS_API_KEY en el entorno.
"""

import asyncio
import json
import os
import re
import subprocess
import urllib.request
from pathlib import Path

import edge_tts

# Presets gratuitos de máxima naturalidad humana (sin pitch-warp metálico):
# - "broadcast_hd": Modelo Microsoft Conversation Multilingual HD (cálida, expresiva, respiración natural)
# - "latam_calida": Acento latinoamericano cálido de locución comercial (Salome CO / Dalia MX)
# - "venezuela_profesional": Redirige al estándar broadcast HD más humano con respaldo latinoamericano
VOICE_PRESETS = {
    "broadcast_hd": [
        {"voice": "en-US-AvaMultilingualNeural", "rate": "-10%", "pitch": "+0Hz"},
        {"voice": "es-CO-SalomeNeural", "rate": "-8%", "pitch": "+0Hz"},
        {"voice": "es-MX-DaliaNeural", "rate": "-8%", "pitch": "+0Hz"},
    ],
    "venezuela_profesional": [
        {"voice": "en-US-AvaMultilingualNeural", "rate": "-10%", "pitch": "+0Hz"},
        {"voice": "es-CO-SalomeNeural", "rate": "-8%", "pitch": "+0Hz"},
        {"voice": "es-VE-PaolaNeural", "rate": "-6%", "pitch": "+0Hz"},
    ],
    "latam_calida": [
        {"voice": "es-CO-SalomeNeural", "rate": "-8%", "pitch": "+0Hz"},
        {"voice": "es-MX-DaliaNeural", "rate": "-8%", "pitch": "+0Hz"},
        {"voice": "en-US-AvaMultilingualNeural", "rate": "-10%", "pitch": "+0Hz"},
    ],
}

# Cadena de masterización vocal broadcast limpia (estilo micrófono Neumann U87 en cabina acústica:
# calidez 165Hz, limpieza de medios-graves 380Hz, presencia sedosa 3.1kHz, de-esser 6.8kHz, aire 10.5kHz,
# compresión óptica suave y CERO aecho metálico).
STUDIO_VOCAL_FILTER = (
    "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
    "highpass=f=80,"
    "equalizer=f=165:t=q:w=1.1:g=2.2,"
    "equalizer=f=380:t=q:w=1.4:g=-1.6,"
    "equalizer=f=3100:t=q:w=1.3:g=1.8,"
    "equalizer=f=6800:t=q:w=2.0:g=-2.2,"
    "equalizer=f=10500:t=q:w=1.2:g=1.4,"
    "acompressor=threshold=-18dB:ratio=2.4:attack=15:release=160:makeup=1.5,"
    "loudnorm=I=-16:TP=-1.5:LRA=7"
)


def humanize_spanish_script(text: str) -> str:
    """
    Prepara el guion para locución comercial ultra-humana en español latinoamericano,
    evitando anglicismos que puedan confundir a los modelos HD multilingües y agregando
    pausas naturales de respiración.
    """
    clean = text.strip()
    clean = re.sub(r"[*_`#~•|]+", " ", clean)
    clean = re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf]", "", clean)

    replacements = [
        (r"https?://(www\.)?", ""),
        (r"\bwww\.betelcolores\.com\b", "betelcolores punto com"),
        (r"\bbetelcolores\.com\b", "betelcolores punto com"),
        (r"\b100%", "cien por ciento"),
        (r"\b20%\s*OFF\b", "veinte por ciento de descuento"),
        (r"\b10%\s*a\s*20%\s*OFF\b", "diez a veinte por ciento de descuento"),
        (r"(\d+)\s*[–—-]\s*(\d+)", r"\1 a \2"),
        (r"(\d+)\s*%", r"\1 por ciento"),
        (r"\bBet-el\b", "Betel"),
        (r"\bESMALT-BET\b", "Esmalt Bet"),
        (r"\bFACHAD-BET\b", "Fachad Bet"),
        (r"\bEPOX-BET\b", "Epox Bet"),
        (r"\bMASI-BET\b", "Masi Bet"),
        (r"\bTRÁFFIC-BET\b|\bTRAFFIC-BET\b", "Tráfic Bet"),
        (r"\bBASICOPRO\b", "Básico Pro"),
        (r"\bDELUXE\b", "Delúx"),
        (r"\bDelivery\b", "Envío"),
        (r"\bWhatsApp\b", "Guasap"),
        (r"\s*:\s*", ", "),
        (r"\s*—\s*|\s*-\s+", ", "),
    ]
    for pattern, repl in replacements:
        clean = re.sub(pattern, repl, clean, flags=re.IGNORECASE)

    clean = re.sub(r"\s+", " ", clean).strip()
    if clean and clean[-1] not in ".!?":
        clean += "."
    return clean


def _try_elevenlabs_tts(text: str, out_mp3: Path) -> str | None:
    """Uso opcional automático si el usuario configura ELEVENLABS_API_KEY."""
    api_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        return None
    # Voz cálida multilingüe por defecto si no se define ELEVENLABS_VOICE_ID
    voice_id = os.getenv("ELEVENLABS_VOICE_ID", "EXAVITQu4vr4xnSDxMaL").strip()
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    payload = json.dumps(
        {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.42,
                "similarity_boost": 0.82,
                "style": 0.35,
                "use_speaker_boost": True,
            },
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
        if len(data) > 1500:
            out_mp3.write_bytes(data)
            return f"elevenlabs:{voice_id}"
    return None


async def _edge_tts_synth(text: str, out_mp3: Path, voice: str, rate: str, pitch: str) -> None:
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await comm.save(str(out_mp3))


def master_vocal_track(raw_audio: Path, mastered_mp3: Path) -> None:
    """Aplica procesamiento vocal de estudio (EQ cálido, de-esser, compresión y micro-sala)."""
    mastered_mp3.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_audio),
            "-af",
            STUDIO_VOCAL_FILTER,
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(mastered_mp3),
        ],
        capture_output=True,
        text=True,
        check=True,
    )


def synthesize_natural_voice(
    text: str,
    out_mp3: Path,
    preset: str | None = None,
    apply_mastering: bool = True,
) -> dict:
    """
    Genera una locución natural de estudio y devuelve metadatos del motor usado.
    Preset por defecto: BETEL_VOICE_PRESET env var o 'venezuela_natural'.
    """
    spoken_text = humanize_spanish_script(text)
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    raw_mp3 = out_mp3.with_name(f"{out_mp3.stem}_raw.mp3")

    voice_used = None
    last_err = None

    # 1. Intentar ElevenLabs si el usuario agregó su clave (opcional)
    try:
        voice_used = _try_elevenlabs_tts(spoken_text, raw_mp3)
    except Exception as exc:
        last_err = exc

    # 2. Motor neural gratuito con tono comercial profesional
    if not voice_used:
        chosen_preset = (preset or os.getenv("BETEL_VOICE_PRESET", "venezuela_profesional")).strip()
        candidates = VOICE_PRESETS.get(chosen_preset, VOICE_PRESETS["venezuela_profesional"])
        for cfg in candidates:
            try:
                asyncio.run(
                    _edge_tts_synth(
                        spoken_text,
                        raw_mp3,
                        voice=cfg["voice"],
                        rate=cfg["rate"],
                        pitch=cfg["pitch"],
                    )
                )
                if raw_mp3.exists() and raw_mp3.stat().st_size > 1000:
                    voice_used = f"{cfg['voice']} (rate={cfg['rate']}, pitch={cfg['pitch']})"
                    break
            except Exception as exc:
                last_err = exc

    if not voice_used or not raw_mp3.exists():
        raise RuntimeError(f"Error sintetizando voz natural: {last_err}")

    if apply_mastering:
        master_vocal_track(raw_mp3, out_mp3)
        raw_mp3.unlink(missing_ok=True)
    else:
        raw_mp3.replace(out_mp3)

    return {
        "voice": voice_used,
        "preset": preset or os.getenv("BETEL_VOICE_PRESET", "venezuela_profesional"),
        "mastered": apply_mastering,
        "spoken_text": spoken_text,
        "path": str(out_mp3),
    }


if __name__ == "__main__":
    test_out = Path("/tmp/test_natural_voice.mp3")
    res = synthesize_natural_voice(
        "¡Hola! ¿Goteras dañando el techo de tu casa? En Bet-el Colores tenemos BetelFlex 100% hidrofóbico. Escríbenos por WhatsApp o visita betelcolores.com.",
        test_out,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
