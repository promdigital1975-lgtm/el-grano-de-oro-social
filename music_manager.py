#!/usr/bin/env python3
"""
Gestor de Música de Tendencia del Repositorio (assets/music/).
- Escanea automáticamente cualquier pista .mp3 / .wav / .m4a dentro de assets/music/
  (si el usuario sube audios de tendencia propios al repositorio, los prioriza y rota sin repetir).
- Incluye 4 pistas comerciales rítmicas multi-capa libres de derechos (pop afro-groove,
  luxury house arquitectónico, comercial dinámico y navideño cálido) generadas limpiamente
  a 48 kHz estéreo para Reels, TikTok y Facebook sin bloqueos de copyright.
"""

import json
import math
import random
import struct
import subprocess
import wave
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MUSIC_DIR = BASE_DIR / "assets" / "music"
MUSIC_STATE_FILE = BASE_DIR / "data" / "music_rotation.json"
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".ogg"}


def _synth_layered_track(
    out_mp3: Path,
    bpm: float,
    chords: list[tuple[float, ...]],
    bass_notes: list[float],
    style: str = "pop_groove",
    duration_sec: float = 65.0,
    sr: int = 48000,
) -> None:
    """Sintetiza una pista instrumental rica multi-capa (kick + hi-hat + bajo cálido + pad/pluck) libre de derechos."""
    n = int(duration_sec * sr)
    beat_sec = 60.0 / bpm
    bar_sec = beat_sec * 4.0
    rng = random.Random(hash(style) & 0xFFFF)

    # Pre-calcular tabla corta de ruido filtrado para hi-hat/shaker limpio
    noise_len = 2048
    noise_tbl = [rng.uniform(-1.0, 1.0) for _ in range(noise_len)]

    wav_tmp = out_mp3.with_suffix(".wav")
    frames = bytearray()
    for i in range(n):
        t = i / sr
        bar_idx = int(t / bar_sec) % len(chords)
        beat_pos = (t % beat_sec) / beat_sec
        half_beat = (t % (beat_sec * 0.5)) / (beat_sec * 0.5)
        bar_pos = (t % bar_sec) / bar_sec

        # 1. Kick moderno profundo (pitch drop 120Hz -> 48Hz en 90ms)
        kick = 0.0
        if style != "holiday_warm" or (int(t / beat_sec) % 2 == 0):
            k_t = t % beat_sec
            if k_t < 0.12:
                k_freq = 48.0 + 82.0 * math.exp(-k_t * 32.0)
                k_env = math.exp(-k_t * 24.0)
                kick = math.sin(2.0 * math.pi * k_freq * k_t) * k_env * 0.34

        # 2. Hi-hat / shaker rítmico sutil en contratiempos
        hat = 0.0
        h_t = (t + beat_sec * 0.25) % (beat_sec * 0.5)
        if h_t < 0.032:
            hat = noise_tbl[i % noise_len] * math.exp(-h_t * 110.0) * (0.08 if style != "luxury_chill" else 0.05)

        # 3. Bajo cálido sincopado
        b_freq = bass_notes[bar_idx]
        b_env = math.exp(-half_beat * (2.6 if style == "energetic_ad" else 1.8))
        bass = (
            math.sin(2.0 * math.pi * b_freq * t) * 0.24
            + math.sin(2.0 * math.pi * b_freq * 2.0 * t) * 0.06
        ) * b_env

        # 4. Acordes cálidos Rhodes / Pluck con pulso comercial
        chord = chords[bar_idx]
        pad_env = min(1.0, bar_pos / 0.06) * min(1.0, (1.0 - bar_pos) / 0.12)
        pluck_env = math.exp(-half_beat * 4.5)
        pad = 0.0
        for f in chord:
            pad += math.sin(2.0 * math.pi * f * t) * 0.095
            pad += math.sin(2.0 * math.pi * f * 2.0 * t) * 0.025 * pluck_env

        # 5. Toque melódico suave (arpegio / campana navideña)
        mel = 0.0
        arp_step = int(t / (beat_sec * 0.5)) % len(chord)
        arp_t = t % (beat_sec * 0.5)
        arp_freq = chord[arp_step] * (2.0 if style == "holiday_warm" else 1.0)
        arp_env = math.exp(-arp_t * (6.0 if style == "holiday_warm" else 8.5))
        mel = math.sin(2.0 * math.pi * arp_freq * t) * arp_env * (0.11 if style == "holiday_warm" else 0.07)

        # Fade in / Fade out global
        g_fade = min(1.0, t / 0.6) * min(1.0, max(0.0, (duration_sec - t) / 1.5))
        mix = (kick + hat + bass + pad * pad_env + mel) * g_fade * 0.72
        # Soft limiter para evitar clipping
        mix = math.tanh(mix)
        s16 = max(-32767, min(32767, int(mix * 32767)))
        frames.extend(struct.pack("<hh", s16, s16))

    wav_tmp.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav_tmp), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames))

    subprocess.run(
        ["ffmpeg", "-y", "-i", str(wav_tmp), "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "48000", str(out_mp3)],
        capture_output=True,
        check=True,
    )
    wav_tmp.unlink(missing_ok=True)


def ensure_default_library() -> list[Path]:
    """Crea la biblioteca base de 4 pistas de tendencia en assets/music/ si aún no existen."""
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    presets = [
        (
            "01_modern_afro_pop_upbeat.mp3",
            112.0,
            [(261.63, 329.63, 392.00, 493.88), (220.00, 261.63, 329.63, 392.00), (174.61, 220.00, 261.63, 349.23), (196.00, 246.94, 293.66, 392.00)],
            [65.41, 55.00, 87.31, 98.00],
            "pop_groove",
            "Pop Afro-Groove comercial moderno (112 BPM) — ideal para remodelación, pinturas y Reels virales",
        ),
        (
            "02_luxury_architectural_chill.mp3",
            104.0,
            [(293.66, 349.23, 440.00, 523.25), (246.94, 293.66, 392.00, 493.88), (261.63, 329.63, 392.00, 493.88), (220.00, 261.63, 329.63, 392.00)],
            [73.42, 61.74, 65.41, 55.00],
            "luxury_chill",
            "Luxury Architectural House (104 BPM) — ideal para acabados satinados, microcemento y diseño interior",
        ),
        (
            "03_energetic_commercial_beat.mp3",
            122.0,
            [(220.00, 261.63, 329.63, 392.00), (174.61, 220.00, 261.63, 349.23), (261.63, 329.63, 392.00, 493.88), (196.00, 246.94, 293.66, 392.00)],
            [55.00, 87.31, 65.41, 98.00],
            "energetic_ad",
            "Energetic Commercial Beat (122 BPM) — ideal para tutoriales dinámicos, impermeabilizantes y antes/después",
        ),
        (
            "04_festive_holiday_warm.mp3",
            108.0,
            [(261.63, 329.63, 392.00, 523.25), (196.00, 246.94, 293.66, 440.00), (220.00, 261.63, 329.63, 440.00), (174.61, 220.00, 261.63, 392.00)],
            [65.41, 98.00, 55.00, 87.31],
            "holiday_warm",
            "Festive Warm Holiday (108 BPM) — ideal para campañas de Navidad y Fin de Año en el hogar",
        ),
    ]

    manifest = []
    for fname, bpm, chords, bass, style, desc in presets:
        fpath = MUSIC_DIR / fname
        if not fpath.exists():
            _synth_layered_track(fpath, bpm, chords, bass, style=style)
        manifest.append({"file": fname, "bpm": bpm, "style": style, "description": desc})

    (MUSIC_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    readme = MUSIC_DIR / "README.md"
    if not readme.exists():
        readme.write_text(
            "# 🎵 Biblioteca de Música de Tendencia (`assets/music/`)\n\n"
            "Sube aquí cualquier archivo `.mp3`, `.wav` o `.m4a` libre de derechos que quieras usar en tus Reels y TikToks.\n"
            "`music_manager.py` detecta automáticamente tus pistas nuevas, las prioriza, las rota sin repetir en videos consecutivos\n"
            "y aplica **Auto-Ducking profesional (`sidechaincompress`)** para que la música baje suavemente cuando habla la Influencer Virtual.\n",
            encoding="utf-8",
        )
    return sorted(p for p in MUSIC_DIR.iterdir() if p.suffix.lower() in AUDIO_EXTS)


def pick_trending_track(mood: str | None = None) -> Path:
    """Elige una pista de assets/music/ sin repetir la usada en el video anterior (priorizando pistas personalizadas subidas por el usuario)."""
    tracks = ensure_default_library()
    default_names = {
        "01_modern_afro_pop_upbeat.mp3",
        "02_luxury_architectural_chill.mp3",
        "03_energetic_commercial_beat.mp3",
        "04_festive_holiday_warm.mp3",
    }
    custom_tracks = [t for t in tracks if t.name not in default_names]
    pool = custom_tracks if custom_tracks else tracks

    if mood and not custom_tracks:
        matched = [t for t in pool if mood.lower() in t.name.lower()]
        if matched:
            pool = matched

    state = {}
    if MUSIC_STATE_FILE.exists():
        state = json.loads(MUSIC_STATE_FILE.read_text(encoding="utf-8"))
    last_track = state.get("last_track")

    candidates = [t for t in pool if t.name != last_track] or pool
    chosen = random.choice(candidates)

    MUSIC_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    MUSIC_STATE_FILE.write_text(json.dumps({"last_track": chosen.name}, indent=2), encoding="utf-8")
    return chosen


if __name__ == "__main__":
    tracks = ensure_default_library()
    print(f"Biblioteca de música lista ({len(tracks)} pistas):")
    for t in tracks:
        print(f"  - {t.name} ({round(t.stat().st_size / 1024)} KB)")
