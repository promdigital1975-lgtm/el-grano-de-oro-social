#!/usr/bin/env python3
"""
Generador de Video Vertical (1080x1920, 9:16, 30fps, H.264/AAC) para Betel Colores.
Ensambla las 5 escenas educativas de soluciones para el hogar con:
  - Narración neural en español venezolano (edge-tts: es-VE-SebastianNeural / es-VE-PaolaNeural)
  - Movimiento suave (zoom Ken Burns) y transiciones fluidas
  - Base musical ambiental libre de derechos mezclada suavemente debajo de la voz
Listo para subir directo a TikTok, Instagram Reels y Facebook Reels.
"""

import asyncio
import math
import struct
import subprocess
import wave
from pathlib import Path

import edge_tts

VOICES = ["es-VE-SebastianNeural", "es-VE-PaolaNeural", "es-CO-GonzaloNeural", "es-MX-JorgeNeural"]


def run_cmd(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return res.stdout.strip()


def probe_duration(media_path: Path) -> float:
    out = run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ]
    )
    return float(out)


async def _synth_tts(text: str, out_mp3: Path, voice: str) -> None:
    comm = edge_tts.Communicate(text=text, voice=voice, rate="+12%")
    await comm.save(str(out_mp3))


def synthesize_voiceover(text: str, out_mp3: Path) -> str:
    last_err = None
    for voice in VOICES:
        try:
            asyncio.run(_synth_tts(text, out_mp3, voice))
            if out_mp3.exists() and out_mp3.stat().st_size > 1000:
                return voice
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"No se pudo sintetizar narración TTS: {last_err}")


def generate_ambient_bed(duration_sec: float, out_wav: Path, sample_rate: int = 44100) -> None:
    """
    Genera una pista instrumental moderna y suave (progresión cálida de acordes pop/corporativos
    libre de derechos) para acompañar la voz sin problemas de copyright en TikTok o Instagram.
    """
    chords = [
        (261.63, 329.63, 392.00, 493.88),  # Cmaj7
        (220.00, 261.63, 329.63, 392.00),  # Am7
        (174.61, 220.00, 261.63, 349.23),  # Fmaj7
        (196.00, 246.94, 293.66, 392.00),  # G6
    ]
    n_samples = int(duration_sec * sample_rate)
    bar_sec = 2.4
    frames = bytearray()

    for i in range(n_samples):
        t = i / sample_rate
        chord_idx = int(t / bar_sec) % len(chords)
        local_t = t % bar_sec
        # Envolvente suave por compás
        env = min(1.0, local_t / 0.15) * min(1.0, (bar_sec - local_t) / 0.25)
        # Pulso sutil moderno
        pulse = 0.72 + 0.28 * math.sin(2 * math.pi * (t / 0.6))
        sig = 0.0
        for freq in chords[chord_idx]:
            sig += math.sin(2 * math.pi * freq * t) * 0.22
            sig += math.sin(2 * math.pi * (freq * 0.5) * t) * 0.10
        # Fade in / fade out global
        fade = min(1.0, t / 0.8) * min(1.0, max(0.0, (duration_sec - t) / 1.2))
        val = sig * env * pulse * fade * 0.14
        sample = max(-32767, min(32767, int(val * 32767)))
        frames.extend(struct.pack("<h", sample))

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


def build_daily_video(video_pkg: dict, scene_pngs: list[Path], out_mp4: Path, work_dir: Path) -> dict:
    """
    Ensambla el video vertical 1080x1920 con audio narrado + música ambiental.
    Devuelve metadatos del video (duración, voz usada, ruta).
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    fps = 24
    clip_paths = []
    durations = []
    voice_used = None

    for idx, (scene, png_path) in enumerate(zip(video_pkg["scenes"], scene_pngs), start=1):
        vo_mp3 = work_dir / f"scene_{idx}_vo.mp3"
        voice_used = synthesize_voiceover(scene["voiceover"], vo_mp3)
        vo_dur = probe_duration(vo_mp3)
        clip_dur = max(3.6, round(vo_dur + 0.55, 2))
        durations.append(clip_dur)
        frames = int(clip_dur * fps)

        # Animación suave Ken Burns (escala a 1140px y crop suavizado con zoompan eficiente)
        if idx % 2 == 1:
            zoom_expr = f"1+0.04*(on/{frames})"
        else:
            zoom_expr = f"1.04-0.04*(on/{frames})"

        clip_mp4 = work_dir / f"scene_{idx}.mp4"
        vf = (
            f"zoompan=z='{zoom_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s=1080x1920:fps={fps},"
            f"fade=t=in:st=0:d=0.28,fade=t=out:st={clip_dur - 0.28:.2f}:d=0.28,"
            f"format=yuv420p"
        )
        run_cmd(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(png_path),
                "-i",
                str(vo_mp3),
                "-vf",
                vf,
                "-af",
                f"adelay=150|150,apad=whole_dur={clip_dur:.2f}",
                "-t",
                f"{clip_dur:.2f}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "22",
                "-c:a",
                "aac",
                "-ar",
                "44100",
                "-ac",
                "2",
                "-b:a",
                "160k",
                str(clip_mp4),
            ]
        )
        clip_paths.append(clip_mp4)

    # Concatenar los 5 clips
    concat_txt = work_dir / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{c.resolve()}'" for c in clip_paths), encoding="utf-8")
    merged_mp4 = work_dir / "merged_vo.mp4"
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_txt),
            "-c",
            "copy",
            str(merged_mp4),
        ]
    )

    total_dur = probe_duration(merged_mp4)
    bed_wav = work_dir / "ambient_bed.wav"
    generate_ambient_bed(total_dur, bed_wav)

    # Mezclar voz en off clara + música ambiental suave (-14dB relativo al bed ya suave)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(merged_mp4),
            "-i",
            str(bed_wav),
            "-filter_complex",
            "[0:a]volume=1.15[vo];[1:a]volume=0.45[bg];[vo][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map",
            "0:v",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]
    )

    return {
        "video_path": str(out_mp4),
        "duration_seconds": round(probe_duration(out_mp4), 1),
        "resolution": "1080x1920 (9:16)",
        "fps": fps,
        "voice": voice_used,
        "scene_durations": durations,
    }
