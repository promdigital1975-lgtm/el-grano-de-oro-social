#!/usr/bin/env python3
"""
Ensamblador Profesional de Clips Animados (Google Flow / Veo 3 o Google Colab EchoMimicV3) para Betel Colores.

Toma los clips .mp4 generados con movimiento corporal real y sincronización labial (sin costo extra):
  - Conserva el movimiento corporal, gestos naturales y lip-sync exacto a 0 ms.
  - Aplica masterización vocal broadcast (STUDIO_VOCAL_FILTER) a la voz hablada de los clips.
  - Coloca el logotipo de Bet-el Colores con borde blanco de 3 px arriba a la izquierda + subtítulos planos Inter 34 px opcionales.
  - Aplica Iluminación Volumétrica (Volumetric Lighting) en el resultado final (cero partículas circulares).
  - Une las escenas con transiciones comerciales xfade (zoomin, fadewhite, wiperight, dissolve) sin pantallas negras.
  - Mezcla música de tendencia del repositorio (assets/music/) con Sidechain Auto-Ducking profesional.
  - Agrega el outro oficial animado (outro_oficial_betel.mp4) + barra de WhatsApp Asesoría GRATIS y 10%-20% OFF.
  - Exporta en flujo uniforme 720x1280 @ 30fps (H.264 main/3.1 + AAC 48kHz, <=59.5s) 100% compatible con IG Reels, FB y TikTok.

Uso:
  python3 assemble_flow_video.py --clips s1.mp4 s2.mp4 s3.mp4 s4.mp4 s5.mp4 --out output/reel_flow_final.mp4
"""

import argparse
import base64
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

from influencer_video_builder import (
    LOGO_BORDER_PNG,
    OUTRO_MP4,
    generate_lens_flare_png,
    generate_volumetric_light_png,
    make_outro_cta_overlay,
    make_overlay_png,
    probe_duration,
    run_cmd,
)
from music_manager import pick_trending_track
from voice_engine import STUDIO_VOCAL_FILTER

BASE_DIR = Path(__file__).resolve().parent


def make_logo_only_overlay(out_png: Path) -> None:
    """Overlay limpio solo con el logo de Bet-el Colores (borde blanco 3 px) arriba a la izquierda."""
    logo_b64 = base64.b64encode(LOGO_BORDER_PNG.read_bytes()).decode("ascii")
    doc = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 1080px; height: 1920px; background: transparent;
      padding: 72px 52px;
    }}
    .logo-tl {{ height: 108px; width: auto; object-fit: contain; }}
    </style></head><body>
      <img class="logo-tl" src="data:image/png;base64,{logo_b64}" alt="Bet-el Colores">
    </body></html>"""
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1080, "height": 1920})
        pg.set_content(doc, wait_until="networkidle")
        pg.wait_for_timeout(120)
        out_png.parent.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(out_png), type="png", omit_background=True)
        br.close()


def assemble_flow_clips(
    clip_paths: list[Path],
    out_mp4: Path,
    work_dir: Path,
    overlays: list[dict] | None = None,
    add_outro: bool = True,
    music_mood: str | None = None,
) -> dict:
    """
    Ensambla clips animados (Google Flow Veo 3 / Colab) en un Reel 720x1280 @ 30fps
    con logo 3px, VFX profesionales, transiciones xfade, música con auto-ducking y outro oficial.
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    fps = 30
    w, h = 720, 1280

    volumetric_png = work_dir / "vfx_volumetric.png"
    flare_png = work_dir / "vfx_flare.png"
    logo_only_png = work_dir / "logo_only.png"
    generate_volumetric_light_png(volumetric_png, width=w, height=h)
    generate_lens_flare_png(flare_png, width=w, height=h)
    make_logo_only_overlay(logo_only_png)

    default_trans = [
        ("zoomin", 0.38),
        ("fadewhite", 0.35),
        ("wiperight", 0.55),
        ("dissolve", 0.65),
        ("fadewhite", 0.40),
    ]

    prepared = []
    durs = []
    transitions = []

    for idx, clip in enumerate(clip_paths, start=1):
        ov_png = logo_only_png
        if overlays and idx - 1 < len(overlays) and overlays[idx - 1].get("subtitle"):
            ov_png = work_dir / f"flow_ov_{idx:02d}.png"
            make_overlay_png(
                overlays[idx - 1].get("badge", "BETEL COLORES"),
                overlays[idx - 1]["subtitle"],
                ov_png,
            )

        is_hero = idx == 2 and len(clip_paths) >= 3
        is_final = idx == len(clip_paths)
        norm_mp4 = work_dir / f"flow_pro_{idx:02d}.mp4"

        inputs = ["-i", str(clip), "-loop", "1", "-i", str(ov_png)]
        base = (
            f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={fps},"
            f"eq=contrast=1.03:saturation=1.05,vignette=PI/6[cam];"
            f"[1:v]scale={w}:{h}[ov];"
        )
        if is_final:
            inputs += ["-loop", "1", "-i", str(volumetric_png)]
            fc = (
                base
                + "[cam][2:v]overlay=x='-240+t*26':y=0:shortest=1[fx];"
                + "[fx][ov]overlay=0:0:shortest=1,format=yuv420p[vout]"
            )
        elif is_hero:
            inputs += ["-loop", "1", "-i", str(flare_png)]
            fc = (
                base
                + f"[cam][2:v]overlay=x='-{w}+t*580':y=0:shortest=1[fx];"
                + "[fx][ov]overlay=0:0:shortest=1,format=yuv420p[vout]"
            )
        else:
            fc = base + "[cam][ov]overlay=0:0:shortest=1,format=yuv420p[vout]"

        run_cmd(
            ["ffmpeg", "-y"]
            + inputs
            + [
                "-filter_complex",
                fc,
                "-map",
                "[vout]",
                "-map",
                "0:a?",
                "-af",
                STUDIO_VOCAL_FILTER,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-b:a",
                "160k",
                "-shortest",
                str(norm_mp4),
            ]
        )
        prepared.append(norm_mp4)
        durs.append(probe_duration(norm_mp4))
        transitions.append(default_trans[(idx - 1) % len(default_trans)])

    if add_outro and OUTRO_MP4.exists():
        outro_cta = work_dir / "outro_cta.png"
        make_outro_cta_overlay(outro_cta)
        outro_norm = work_dir / "outro_720x1280_30fps.mp4"
        run_cmd(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(OUTRO_MP4),
                "-loop",
                "1",
                "-i",
                str(outro_cta),
                "-filter_complex",
                f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={fps}[ovbg];"
                f"[1:v]scale={w}:{h}[ovcta];"
                f"[ovbg][ovcta]overlay=0:0:shortest=1,format=yuv420p[vout]",
                "-map",
                "[vout]",
                "-map",
                "0:a",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-b:a",
                "160k",
                "-shortest",
                str(outro_norm),
            ]
        )
        prepared.append(outro_norm)
        durs.append(probe_duration(outro_norm))

    ff_inputs = []
    for p in prepared:
        ff_inputs += ["-i", str(p)]

    if len(prepared) > 1:
        v_filters, a_filters = [], []
        cur_v, cur_a = "[0:v]", "[0:a]"
        timeline = durs[0]
        for i in range(1, len(prepared)):
            tr_name, tr_dur = transitions[i - 1] if i - 1 < len(transitions) else ("fadewhite", 0.35)
            tr_dur = min(tr_dur, max(0.2, min(durs[i - 1], durs[i]) * 0.35))
            offset = max(0.1, round(timeline - tr_dur, 3))
            nxt_v, nxt_a = f"[v{i}]", f"[a{i}]"
            v_filters.append(f"{cur_v}[{i}:v]xfade=transition={tr_name}:duration={tr_dur:.2f}:offset={offset:.3f}{nxt_v}")
            a_filters.append(f"{cur_a}[{i}:a]acrossfade=d={tr_dur:.2f}:c1=tri:c2=tri{nxt_a}")
            cur_v, cur_a = nxt_v, nxt_a
            timeline = timeline + durs[i] - tr_dur

        joined_mp4 = work_dir / "flow_joined_xfade.mp4"
        run_cmd(
            ["ffmpeg", "-y"]
            + ff_inputs
            + [
                "-filter_complex",
                ";".join(v_filters + a_filters),
                "-map",
                cur_v,
                "-map",
                cur_a,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "21",
                "-c:a",
                "aac",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-b:a",
                "160k",
                str(joined_mp4),
            ]
        )
    else:
        joined_mp4 = prepared[0]

    total_dur = probe_duration(joined_mp4)
    outro_dur = durs[-1] if (add_outro and OUTRO_MP4.exists()) else 0.0
    music_dur = max(3.0, total_dur - outro_dur + 0.4)
    chosen_track = pick_trending_track(mood=music_mood)
    fade_out_start = max(0.5, music_dur - 1.4)

    audio_graph = (
        f"[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,asplit=2[vo_main][vo_sc];"
        f"[1:a]atrim=0:{music_dur:.2f},afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_start:.2f}:d=1.4,"
        f"volume=0.25,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[bg_raw];"
        f"[bg_raw][vo_sc]sidechaincompress=threshold=0.03:ratio=6:attack=40:release=320[bg_ducked];"
        f"[bg_ducked]apad[bg_pad];"
        f"[vo_main]volume=1.18[vo_boost];"
        f"[vo_boost][bg_pad]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-15:TP=-1.5:LRA=11[aout]"
    )

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(joined_mp4),
            "-stream_loop",
            "-1",
            "-i",
            str(chosen_track),
            "-filter_complex",
            audio_graph,
            "-map",
            "0:v",
            "-map",
            "[aout]",
            "-t",
            "59.5",
            "-r",
            "30",
            "-vf",
            f"scale={w}:{h},format=yuv420p",
            "-c:v",
            "libx264",
            "-profile:v",
            "main",
            "-level",
            "3.1",
            "-preset",
            "fast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]
    )

    return {
        "video_path": str(out_mp4),
        "clips_used": len(clip_paths),
        "outro_included": add_outro,
        "music_track": chosen_track.name,
        "duration_seconds": round(probe_duration(out_mp4), 1),
        "resolution": f"{w}x{h} (9:16)",
        "fps": fps,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ensamblador Pro de clips Google Flow / Colab para Betel Colores")
    parser.add_argument("--clips", nargs="+", required=True, help="Rutas a los clips .mp4 animados")
    parser.add_argument("--out", required=True, help="Ruta de salida del video final .mp4")
    parser.add_argument("--no-outro", action="store_true", help="No añadir el outro animado oficial")
    args = parser.parse_args()

    out_path = Path(args.out)
    work = out_path.parent / "_flow_assemble_work"
    res = assemble_flow_clips([Path(c) for c in args.clips], out_path, work, add_outro=not args.no_outro)
    print(json.dumps(res, ensure_ascii=False, indent=2))
