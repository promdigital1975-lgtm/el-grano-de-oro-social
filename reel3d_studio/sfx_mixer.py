#!/usr/bin/env python3
"""
Mezclador de audio cinematográfico para Reels 3D de Betel Colores.
Genera efectos de sonido sutiles (lluvia atmosférica, whoosh de transición,
sellado elástico y campanilla armónica) + música del repositorio con auto-ducking
profesional bajo la voz masterizada.
"""

import json
import subprocess
import wave
from pathlib import Path

import numpy as np


SR = 48000


def _write_stereo_wav(path: Path, left: np.ndarray, right: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-6)
    if peak > 0.92:
        scale = 0.92 / peak
        left = left * scale
        right = right * scale
    interleaved = np.empty((left.size * 2,), dtype=np.int16)
    interleaved[0::2] = np.clip(left * 32767.0, -32768, 32767).astype(np.int16)
    interleaved[1::2] = np.clip(right * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(interleaved.tobytes())


def _pinkish_noise(n: int, rng: np.random.Generator) -> np.ndarray:
    white = rng.standard_normal(n)
    # 1/f spectral shaping via FFT
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, d=1.0 / SR)
    freqs[0] = 1.0
    # Rain band: roll off rumble below 350Hz and harsh hiss above 6500Hz
    band = (1.0 / np.sqrt(freqs)) * (1.0 / (1.0 + (350.0 / freqs) ** 2)) * (1.0 / (1.0 + (freqs / 6200.0) ** 2))
    out = np.fft.irfft(spec * band, n=n)
    std = np.std(out) + 1e-9
    return out / std


def _add_whoosh(buf_l: np.ndarray, buf_r: np.ndarray, t_center: float, dur: float = 0.42, gain: float = 0.22, pan: float = 0.0) -> None:
    n = int(dur * SR)
    i0 = int((t_center - dur * 0.5) * SR)
    t = np.linspace(0.0, dur, n, endpoint=False)
    env = np.sin(np.pi * t / dur) ** 1.8
    # Low sub-body + silky air sweep
    freq = 65.0 + 180.0 * np.sin(np.pi * t / dur)
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    sub = np.sin(phase) * 0.65
    rng = np.random.default_rng(int(t_center * 1000) + 17)
    air = _pinkish_noise(n, rng) * 0.45
    sig = (sub + air) * env * gain
    gl = np.sqrt(max(0.0, 0.5 * (1.0 - pan)))
    gr = np.sqrt(max(0.0, 0.5 * (1.0 + pan)))
    s0 = max(0, i0)
    s1 = min(buf_l.size, i0 + n)
    if s1 > s0:
        b0 = s0 - i0
        b1 = b0 + (s1 - s0)
        buf_l[s0:s1] += sig[b0:b1] * gl
        buf_r[s0:s1] += sig[b0:b1] * gr


def _add_chime(buf_l: np.ndarray, buf_r: np.ndarray, t_start: float, gain: float = 0.14) -> None:
    dur = 1.15
    n = int(dur * SR)
    i0 = int(t_start * SR)
    t = np.linspace(0.0, dur, n, endpoint=False)
    env = (1.0 - np.exp(-t * 95.0)) * np.exp(-t * 3.8)
    # Warm emerald major-9th triad (E5, B5, F#6)
    sig = (
        0.55 * np.sin(2.0 * np.pi * 659.25 * t)
        + 0.30 * np.sin(2.0 * np.pi * 987.77 * t)
        + 0.15 * np.sin(2.0 * np.pi * 1479.98 * t)
    ) * env * gain
    s0 = max(0, i0)
    s1 = min(buf_l.size, i0 + n)
    if s1 > s0:
        b0 = s0 - i0
        b1 = b0 + (s1 - s0)
        buf_l[s0:s1] += sig[b0:b1] * 0.95
        buf_r[s0:s1] += sig[b0:b1] * 1.05


def _add_droplets(buf_l: np.ndarray, buf_r: np.ndarray, t0: float, t1: float, rate: float = 4.5, gain: float = 0.08) -> None:
    rng = np.random.default_rng(int(t0 * 100) + 99)
    count = max(2, int((t1 - t0) * rate))
    times = np.sort(rng.uniform(t0 + 0.1, max(t0 + 0.2, t1 - 0.1), count))
    for td in times:
        dur = 0.085
        n = int(dur * SR)
        t = np.linspace(0.0, dur, n, endpoint=False)
        f0 = rng.uniform(720.0, 1450.0)
        # Water drop upward pitch chirp
        freq = f0 * (1.0 + 0.55 * (t / dur))
        phase = 2.0 * np.pi * np.cumsum(freq) / SR
        env = np.sin(np.pi * np.minimum(1.0, t / 0.012)) * np.exp(-t * 48.0)
        sig = np.sin(phase) * env * gain * rng.uniform(0.6, 1.0)
        pan = rng.uniform(-0.45, 0.45)
        i0 = int(td * SR)
        s0 = max(0, i0)
        s1 = min(buf_l.size, i0 + n)
        if s1 > s0:
            b0 = s0 - i0
            b1 = b0 + (s1 - s0)
            buf_l[s0:s1] += sig[b0:b1] * (0.5 * (1.0 - pan))
            buf_r[s0:s1] += sig[b0:b1] * (0.5 * (1.0 + pan))


def build_audio_mix(timeline_path: Path, music_path: Path, out_m4a: Path, include_sfx: bool = False) -> Path:
    """Mezcla limpia por defecto: voz masterizada + música con auto-ducking (cero barridos mecánicos)."""
    tl = json.loads(timeline_path.read_text(encoding="utf-8"))
    duration = float(tl["duration"])
    voice_mp3 = Path(tl["audio_path"])

    out_m4a.parent.mkdir(parents=True, exist_ok=True)
    fade_out_start = max(0.0, duration - 1.0)
    filter_complex = (
        f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
        f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"equalizer=f=1400:t=q:w=1.2:g=-4.5,"
        f"volume=0.25,afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out_start:.3f}:d=0.95[mus];"
        f"[0:a]asplit=2[v_main][v_sc];"
        f"[mus][v_sc]sidechaincompress=threshold=0.03:ratio=4.5:attack=25:release=350:makeup=1[mus_duck];"
        f"[v_main][mus_duck]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        f"alimiter=limit=0.94:attack=3:release=40[mix]"
    )
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(voice_mp3),
            "-i", str(music_path),
            "-filter_complex", filter_complex,
            "-map", "[mix]",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            str(out_m4a),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return out_m4a


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    out = build_audio_mix(
        root / "output/reel3d_blinda_grietas/timeline.json",
        root / "assets/music/03_energetic_commercial_beat.mp3",
        root / "output/reel3d_blinda_grietas/audio_mix.m4a",
    )
    print("Audio mix ready:", out, out.stat().st_size, "bytes")
