#!/usr/bin/env python3
"""
Generador de locución sincronizada palabra por palabra para Reels 3D de Betel Colores.
Usa es-VE-PaolaNeural (misma voz comercial de voice_engine.py) + masterización de estudio
y extrae timestamps exactos por escena y por palabra para subtítulos cinéticos a 0 ms.
"""

import asyncio
import json
import subprocess
import sys
from pathlib import Path

import edge_tts

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
from voice_engine import STUDIO_VOCAL_FILTER, humanize_spanish_script


def _probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


DEFAULT_HD_VOICES = [
    "en-US-AvaMultilingualNeural",
    "es-CO-SalomeNeural",
    "es-MX-DaliaNeural",
]

CAPTION_WORD_MAP = {
    "guasap": "WhatsApp",
    "delúx": "Deluxe",
    "delux": "Deluxe",
    "tráfic": "Traffic",
}


def _pretty_caption_word(word: str) -> str:
    low = word.lower().strip(".,;:¡!¿?")
    if low in CAPTION_WORD_MAP:
        return CAPTION_WORD_MAP[low]
    return word


async def _synth_segment_with_words(
    text: str,
    out_mp3: Path,
    voice: str = "en-US-AvaMultilingualNeural",
    rate: str = "-10%",
    pitch: str = "+0Hz",
) -> list[dict]:
    comm = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate,
        pitch=pitch,
        boundary="WordBoundary",
    )
    words: list[dict] = []
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    with open(out_mp3, "wb") as f:
        async for chunk in comm.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                f.write(chunk["data"])
            elif ctype == "WordBoundary":
                start = chunk["offset"] / 1e7
                dur = chunk["duration"] / 1e7
                words.append(
                    {
                        "word": _pretty_caption_word(chunk["text"]),
                        "start": round(start, 4),
                        "end": round(start + dur, 4),
                    }
                )
    return words


def build_synced_narration(
    beats: list[dict],
    out_dir: Path,
    voice: str = "en-US-AvaMultilingualNeural",
    rate: str = "-10%",
    pitch: str = "+0Hz",
) -> dict:
    """
    beats: list of {"id": str, "badge": str, "spoken": str, "caption": str, "pad_after": float}
    Produces:
      - out_dir/voice_master.mp3
      - out_dir/timeline.json
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    seg_dir = out_dir / "_voice_segs"
    seg_dir.mkdir(parents=True, exist_ok=True)

    timeline_beats = []
    all_words = []
    concat_parts = []
    cursor = 0.25  # tiny 250ms breath on Frame 0 so the hook hits cleanly right after visual punch

    # Leading silence
    lead_wav = seg_dir / "00_lead.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
            "-t", f"{cursor:.3f}", "-c:a", "pcm_s16le", str(lead_wav),
        ],
        capture_output=True,
        check=True,
    )
    concat_parts.append(lead_wav)

    voice_candidates = [voice] + [v for v in DEFAULT_HD_VOICES if v != voice]
    active_voice = voice

    for idx, beat in enumerate(beats, start=1):
        raw_mp3 = seg_dir / f"{idx:02d}_raw.mp3"
        seg_wav = seg_dir / f"{idx:02d}_seg.wav"
        spoken = humanize_spanish_script(beat["spoken"])
        words: list[dict] = []
        last_exc = None
        for v_cand in voice_candidates:
            try:
                words = asyncio.run(
                    _synth_segment_with_words(spoken, raw_mp3, voice=v_cand, rate=rate, pitch=pitch)
                )
                if raw_mp3.exists() and raw_mp3.stat().st_size > 1000:
                    active_voice = v_cand
                    break
            except Exception as exc:
                last_exc = exc
        else:
            raise RuntimeError(f"Error sintetizando beat {beat['id']}: {last_exc}")

        # Recorte suave de silencios extremos (-52dB) preservando respiraciones naturales y terminaciones vocales
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(raw_mp3),
                "-af",
                "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-52dB,"
                "areverse,silenceremove=start_periods=1:start_silence=0.08:start_threshold=-52dB,areverse",
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(seg_wav),
            ],
            capture_output=True,
            check=True,
        )
        seg_dur = _probe_duration(seg_wav)
        first_w = words[0]["start"] if words else 0.0
        trim_shift = max(0.0, min(first_w, 0.06))
        beat_start = cursor
        beat_speech_end = cursor + seg_dur

        beat_words = []
        for w in words:
            ws = max(beat_start, beat_start + w["start"] - trim_shift)
            we = max(ws + 0.08, min(beat_speech_end, beat_start + w["end"] - trim_shift))
            entry = {
                "word": w["word"],
                "start": round(ws, 3),
                "end": round(we, 3),
                "beat_id": beat["id"],
            }
            beat_words.append(entry)
            all_words.append(entry)

        concat_parts.append(seg_wav)
        pad = float(beat.get("pad_after", 0.35))
        if pad > 0:
            pad_wav = seg_dir / f"{idx:02d}_pad.wav"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                    "-t", f"{pad:.3f}", "-c:a", "pcm_s16le", str(pad_wav),
                ],
                capture_output=True,
                check=True,
            )
            concat_parts.append(pad_wav)

        beat_end = beat_speech_end + pad
        timeline_beats.append(
            {
                "id": beat["id"],
                "badge": beat["badge"],
                "start": round(beat_start if idx > 1 else 0.0, 3),
                "speech_start": round(beat_start, 3),
                "speech_end": round(beat_speech_end, 3),
                "end": round(beat_end, 3),
                "caption": beat.get("caption", beat["spoken"]),
                "spoken": beat["spoken"],
                "words": beat_words,
            }
        )
        cursor = beat_end

    # Concatenate WAVs
    list_file = seg_dir / "concat.txt"
    list_file.write_text(
        "\n".join(f"file '{p.resolve()}'" for p in concat_parts),
        encoding="utf-8",
    )
    full_raw_wav = seg_dir / "full_raw.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", str(list_file), "-c", "copy", str(full_raw_wav),
        ],
        capture_output=True,
        check=True,
    )

    # Apply Betel Colores studio vocal mastering
    master_mp3 = out_dir / "voice_master.mp3"
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(full_raw_wav),
            "-af", STUDIO_VOCAL_FILTER,
            "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            str(master_mp3),
        ],
        capture_output=True,
        check=True,
    )

    total_dur = _probe_duration(master_mp3)
    # Snap last beat end to exact audio duration
    if timeline_beats:
        timeline_beats[-1]["end"] = round(total_dur, 3)

    # Build viral 3-word caption chunks for kinetic subtitles
    chunks = []
    for beat in timeline_beats:
        bw = beat["words"]
        if not bw:
            continue
        # Group into punchy 2-4 word chunks (never exceeding ~22 chars)
        cur = []
        for w in bw:
            cur_len = sum(len(x["word"]) + 1 for x in cur)
            if cur and (len(cur) >= 3 or cur_len + len(w["word"]) > 22):
                chunks.append(
                    {
                        "beat_id": beat["id"],
                        "start": cur[0]["start"],
                        "end": cur[-1]["end"],
                        "words": cur,
                    }
                )
                cur = []
            cur.append(w)
        if cur:
            chunks.append(
                {
                    "beat_id": beat["id"],
                    "start": cur[0]["start"],
                    "end": cur[-1]["end"],
                    "words": cur,
                }
            )

    # Extend each chunk's visibility slightly until next chunk starts (max +0.28s) so no flicker
    for i in range(len(chunks) - 1):
        gap = chunks[i + 1]["start"] - chunks[i]["end"]
        if 0 < gap <= 0.30:
            chunks[i]["end"] = round(chunks[i + 1]["start"] - 0.02, 3)

    timeline = {
        "voice": active_voice,
        "duration": round(total_dur, 3),
        "beats": timeline_beats,
        "caption_chunks": chunks,
        "audio_path": str(master_mp3),
    }
    (out_dir / "timeline.json").write_text(
        json.dumps(timeline, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return timeline


if __name__ == "__main__":
    test_beats = [
        {
            "id": "hook",
            "badge": "RAYOS X 3D • TECHO",
            "spoken": "¿Sabes por qué las goteras siempre vuelven a tu techo?",
            "pad_after": 0.25,
        },
        {
            "id": "infiltration",
            "badge": "FILTRACIÓN INTERNA",
            "spoken": "Cuando el sol dilata el concreto, cualquier microgrieta se abre y el agua se filtra hasta tu sala.",
            "pad_after": 0.30,
        },
        {
            "id": "hero",
            "badge": "BLINDA-GRIETAS®",
            "spoken": "La solución definitiva es Blinda-Grietas de Bet-el Colores.",
            "pad_after": 0.25,
        },
        {
            "id": "seal",
            "badge": "MICROFIBRAS ELÁSTICAS",
            "spoken": "Su masilla fibrocelulosa rellena grietas profundas y se estira con el concreto sin romperse.",
            "pad_after": 0.30,
        },
        {
            "id": "hydrophobic",
            "badge": "100% HIDROFÓBICO",
            "spoken": "Cero filtraciones bajo tormenta. Rinde hasta setenta metros lineales por galón.",
            "pad_after": 0.30,
        },
        {
            "id": "cta",
            "badge": "BETEL COLORES",
            "spoken": "Pídelo hoy con delivery gratis en Maracay. Escríbenos por WhatsApp o entra a betelcolores.com.",
            "pad_after": 1.10,
        },
    ]
    tl = build_synced_narration(test_beats, REPO_ROOT / "output/reel3d_blinda_grietas")
    print(f"Duration: {tl['duration']}s | Beats: {len(tl['beats'])} | Chunks: {len(tl['caption_chunks'])}")
    for b in tl["beats"]:
        print(f"  {b['id']:14s}: {b['start']:5.2f}s -> {b['end']:5.2f}s ({len(b['words'])} words)")
