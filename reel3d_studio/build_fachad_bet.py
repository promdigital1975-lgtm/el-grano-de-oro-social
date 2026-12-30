#!/usr/bin/env python3
"""
Genera timeline sincronizado + mezcla de audio cinematográfica para el Reel 3D
de FACHAD-BET EXTERIORES (Betel Colores).
"""

import json
import subprocess
from pathlib import Path

import numpy as np

from voice_sync import build_synced_narration
from sfx_mixer import SR, _add_chime, _add_droplets, _add_whoosh, _pinkish_noise, _write_stereo_wav

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "output/reel3d_fachad_bet"

BEATS = [
    {
        "id": "hook",
        "badge": "RAYOS X 3D • FACHADA",
        "spoken": "¿Por qué tu fachada se decolora y se descascara a los pocos meses?",
        "pad_after": 0.22,
    },
    {
        "id": "uv_damage",
        "badge": "DAÑO SOLAR UV",
        "spoken": "El sol intenso y la lluvia queman las pinturas comunes, abriendo poros donde entra la humedad.",
        "pad_after": 0.25,
    },
    {
        "id": "hero",
        "badge": "FACHAD-BET EXTERIORES",
        "spoken": "Dale vida y blindaje real con Fachad-Bet Exteriores de Bet-el Colores.",
        "pad_after": 0.22,
    },
    {
        "id": "roller",
        "badge": "ALTO CUBRIMIENTO",
        "spoken": "Su fórmula acrovinílica Tipo A Deluxe cubre en menos manos con un acabado elegante y parejo.",
        "pad_after": 0.25,
    },
    {
        "id": "uv_shield",
        "badge": "ESCUDO UV + LLUVIA",
        "spoken": "Crea un escudo hidrorepelente contra el sol, hongos y lluvia, rindiendo hasta treinta metros cuadrados por galón.",
        "pad_after": 0.25,
    },
    {
        "id": "cta",
        "badge": "BETEL COLORES",
        "spoken": "Renueva tu fachada hoy con delivery gratis en Maracay. Escríbenos por WhatsApp o visita betelcolores.com.",
        "pad_after": 1.05,
    },
]


def _add_roller_stroke(buf_l: np.ndarray, buf_r: np.ndarray, t_start: float, dur: float = 0.72, gain: float = 0.13, pan: float = 0.0) -> None:
    """Soft silky paint-roller brush sweep sound."""
    n = int(dur * SR)
    i0 = int(t_start * SR)
    t = np.linspace(0.0, dur, n, endpoint=False)
    env = np.sin(np.pi * t / dur) ** 1.2
    rng = np.random.default_rng(int(t_start * 1000) + 73)
    noise = _pinkish_noise(n, rng)
    # Gentle rhythmic roller texture modulation
    tex = 0.75 + 0.25 * np.sin(2.0 * np.pi * 11.0 * t)
    sig = noise * env * tex * gain
    gl = np.sqrt(max(0.0, 0.5 * (1.0 - pan)))
    gr = np.sqrt(max(0.0, 0.5 * (1.0 + pan)))
    s0 = max(0, i0)
    s1 = min(buf_l.size, i0 + n)
    if s1 > s0:
        b0 = s0 - i0
        b1 = b0 + (s1 - s0)
        buf_l[s0:s1] += sig[b0:b1] * gl
        buf_r[s0:s1] += sig[b0:b1] * gr


def build_fachad_audio(timeline_path: Path, music_path: Path, out_m4a: Path) -> Path:
    from sfx_mixer import build_audio_mix
    return build_audio_mix(timeline_path, music_path, out_m4a, include_sfx=False)


if __name__ == "__main__":
    tl = build_synced_narration(BEATS, OUT_DIR)
    print(f"Duration: {tl['duration']}s | Beats: {len(tl['beats'])} | Chunks: {len(tl['caption_chunks'])}")
    for b in tl["beats"]:
        print(f"  {b['id']:12s}: {b['start']:5.2f}s -> {b['end']:5.2f}s ({len(b['words'])} words)")
    mix = build_fachad_audio(
        OUT_DIR / "timeline.json",
        REPO_ROOT / "assets/music/01_modern_afro_pop_upbeat.mp3",
        OUT_DIR / "audio_mix.m4a",
    )
    print("Audio mix ready:", mix, mix.stat().st_size, "bytes")
