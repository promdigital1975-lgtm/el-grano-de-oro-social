#!/usr/bin/env python3
"""
Prepara las 5 placas hiperrealistas de cine + mapas de profundidad 3D (depth maps),
máscaras de agua/brisa para `still-to-film` (depthshot.js) y la mezcla de audio
cinematográfica para el comercial hiperrealista de SATINADO DELUXE (Betel Colores).
"""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from voice_sync import build_synced_narration
from sfx_mixer import SR, _add_chime, _add_whoosh, _pinkish_noise, _write_stereo_wav

REPO_ROOT = Path(__file__).resolve().parent.parent
ART_DIR = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/183a158a-d94a-4579-899d-1f340d0adaf5"
)
OUT_DIR = REPO_ROOT / "output/reel_hyper_satinado"
PLATES_DIR = OUT_DIR / "plates"

PLATE_SOURCES = {
    "p1_before": "hyper_satin_01_dull_room_1797733678543.jpg",
    "p2_roller": "hyper_satin_02_macro_roller_1797733683290.jpg",
    "p3_pedestal": "hyper_satin_03_hero_pedestal_1797733680285.jpg",
    "p4_washable": "hyper_satin_04_washable_glow_1797733684975.jpg",
    "p5_after": "hyper_satin_05_luxury_after_1797733685701.jpg",
}

BEATS = [
    {
        "id": "before",
        "badge": "ANTES • PARED OPACA",
        "spoken": "¿Tus paredes perdieron brillo y hacen que tu sala se vea apagada?",
        "pad_after": 0.25,
    },
    {
        "id": "roller",
        "badge": "ACABADO SEDOSO",
        "spoken": "Una sola capa de verdadera pintura satinada transforma por completo la luz de tu hogar.",
        "pad_after": 0.28,
    },
    {
        "id": "hero",
        "badge": "SATINADO DELUXE",
        "spoken": "Presentamos Satinado Deluxe Tipo A de Bet-el Colores: gama alta con acabado sedoso.",
        "pad_after": 0.28,
    },
    {
        "id": "washable",
        "badge": "LAVABLE Y DURADERA",
        "spoken": "Su película suave y uniforme resiste el roce y se limpia fácilmente con un paño húmedo.",
        "pad_after": 0.28,
    },
    {
        "id": "after",
        "badge": "25 A 30 m² / GALÓN",
        "spoken": "Alto cubrimiento que rinde hasta treinta metros cuadrados por galón, dejando espacios llenos de elegancia.",
        "pad_after": 0.30,
    },
    {
        "id": "cta",
        "badge": "BETEL COLORES",
        "spoken": "Renueva tu hogar hoy con delivery gratis en Maracay. Escríbenos por WhatsApp o entra a betelcolores.com.",
        "pad_after": 1.15,
    },
]


def _save_gray(arr: np.ndarray, path: Path, blur: float = 18.0) -> None:
    im = Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), mode="L")
    if blur > 0:
        im = im.filter(ImageFilter.GaussianBlur(radius=blur))
    im.save(path)


def prepare_plates_and_depth_maps() -> None:
    """
    Copies the 5 hyperreal cinema stills (scaled cleanly to 1080x1920) and creates
    spatially tailored smooth 3D depth maps (near = bright, far = dark) plus
    water-sheen and foliage-sway masks for `depthshot.js`.
    """
    PLATES_DIR.mkdir(parents=True, exist_ok=True)
    W, H = 720, 1280  # Crisp 9:16 plate resolution (depth maps smooth at 540x960)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = xx / float(W)
    v = yy / float(H)

    for key, fname in PLATE_SOURCES.items():
        src = ART_DIR / fname
        dst = PLATES_DIR / f"{key}.jpg"
        im = Image.open(src).convert("RGB").resize((1080, 1920), Image.Resampling.LANCZOS)
        im.save(dst, quality=94)

    # 1. p1_before: foreground walnut table bottom-left (near=0.92), sofa mid-left (0.62), dull wall (0.28), window right (0.14)
    d1 = np.full((H, W), 0.28, dtype=np.float32)
    d1 -= 0.14 * np.clip((u - 0.72) / 0.28, 0, 1)  # far window right
    d1 += 0.28 * np.clip((v - 0.65) / 0.35, 0, 1)  # floor approaching camera
    sofa_m = ((u < 0.68) & (v > 0.56) & (v < 0.88)).astype(np.float32)
    table_m = ((u < 0.64) & (v > 0.74)).astype(np.float32)
    d1 = np.maximum(d1, 0.58 * sofa_m)
    d1 = np.maximum(d1, 0.92 * table_m)
    _save_gray(d1, PLATES_DIR / "p1_before_depth.png", blur=28)

    # 2. p2_roller: plush roller + metal arm in foreground (0.86), slanted wall receding left-to-right (0.45 -> 0.22)
    d2 = 0.42 - 0.18 * u
    roller_m = ((v > 0.48) & (v < 0.75) & (u < 0.88)).astype(np.float32)
    arm_m = ((v >= 0.68) & (u > 0.15) & (u < 0.85)).astype(np.float32)
    d2 = np.maximum(d2, 0.88 * roller_m)
    d2 = np.maximum(d2, 0.82 * arm_m)
    _save_gray(d2, PLATES_DIR / "p2_roller_depth.png", blur=24)

    # Wet satin paint sheen water-glint mask on top freshly painted area above roller!
    w2 = ((u > 0.12) & (u < 0.86) & (v > 0.04) & (v < 0.52)).astype(np.float32)
    _save_gray(w2, PLATES_DIR / "p2_roller_water.png", blur=22)

    # 3. p3_pedestal: foreground ceramic vase & olive leaves lower-left (0.94), travertine pedestal center (0.62), sunlit wall (0.20)
    d3 = np.full((H, W), 0.20, dtype=np.float32)
    d3 += 0.22 * np.clip((v - 0.80) / 0.20, 0, 1)  # studio floor
    ped_m = ((u > 0.26) & (u < 0.74) & (v > 0.50) & (v < 0.93)).astype(np.float32)
    vase_m = ((u < 0.34) & (v > 0.50)).astype(np.float32)
    d3 = np.maximum(d3, 0.62 * ped_m)
    d3 = np.maximum(d3, 0.94 * vase_m)
    _save_gray(d3, PLATES_DIR / "p3_pedestal_depth.png", blur=22)

    # Gentle breeze sway mask strictly on the olive branches (left-middle, never touching pedestal!)
    sw3 = ((u < 0.36) & (v > 0.48) & (v < 0.76)).astype(np.float32)
    _save_gray(sw3, PLATES_DIR / "p3_pedestal_sway.png", blur=18)

    # 4. p4_washable: ficus leaves lower-left (0.95), hand & cloth center-right (0.66), angled wall receding right (0.44 -> 0.16)
    d4 = 0.44 - 0.26 * u
    hand_m = ((u > 0.30) & (u < 0.96) & (v > 0.25) & (v < 0.76)).astype(np.float32)
    leaf_m = ((u < 0.42) & (v > 0.58)).astype(np.float32)
    d4 = np.maximum(d4, 0.66 * hand_m)
    d4 = np.maximum(d4, 0.95 * leaf_m)
    _save_gray(d4, PLATES_DIR / "p4_washable_depth.png", blur=24)

    # Water-sheen mask on the wet wiped glossy area to the left of the microfiber cloth!
    w4 = ((u > 0.06) & (u < 0.42) & (v > 0.28) & (v < 0.64)).astype(np.float32)
    _save_gray(w4, PLATES_DIR / "p4_washable_water.png", blur=20)
    sw4 = leaf_m.copy()
    _save_gray(sw4, PLATES_DIR / "p4_washable_sway.png", blur=16)

    # 5. p5_after: smooth architectural floor/wall gradient + soft foreground coffee table (keeps vertical window & bookshelf lines 100% straight!)
    d5 = 0.20 + 0.32 * np.clip((v - 0.55) / 0.45, 0, 1)
    # Soft radial foreground depth strictly over bottom-left travertine coffee table & ceramic vase
    dist_tbl = np.sqrt(((u - 0.22) / 0.36) ** 2 + ((v - 0.86) / 0.24) ** 2)
    table5 = np.clip(1.0 - dist_tbl, 0, 1) ** 1.6
    d5 = np.maximum(d5, 0.28 + 0.62 * table5)
    _save_gray(d5, PLATES_DIR / "p5_after_depth.png", blur=42)

    # Also build a photorealistic contact-shadow PNG for the grounded SATINADO DELUXE bucket on the travertine plinth
    sh = Image.new("RGBA", (512, 160), (0, 0, 0, 0))
    dr = ImageDraw.Draw(sh)
    dr.ellipse([36, 26, 476, 134], fill=(24, 18, 12, 195))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=22))
    sh.save(PLATES_DIR / "contact_shadow.png")
    print("Prepared 5 hyperreal cinema plates + depth/water/sway maps in", PLATES_DIR)


def _add_soft_brush(buf_l: np.ndarray, buf_r: np.ndarray, t0: float, dur: float, gain: float = 0.10) -> None:
    n = int(dur * SR)
    i0 = int(t0 * SR)
    t = np.linspace(0.0, dur, n, endpoint=False)
    env = np.sin(np.pi * t / dur) ** 1.4
    rng = np.random.default_rng(int(t0 * 1000) + 55)
    sig = _pinkish_noise(n, rng) * env * gain
    s0, s1 = max(0, i0), min(buf_l.size, i0 + n)
    if s1 > s0:
        b0 = s0 - i0
        b1 = b0 + (s1 - s0)
        buf_l[s0:s1] += sig[b0:b1] * 0.92
        buf_r[s0:s1] += sig[b0:b1] * 1.08


def build_luxury_audio(timeline_path: Path, music_path: Path, out_m4a: Path) -> Path:
    """Mezcla limpia de estudio: únicamente voz masterizada + música con auto-ducking suave (cero SFX sintéticos)."""
    tl = json.loads(timeline_path.read_text(encoding="utf-8"))
    duration = float(tl["duration"])
    voice_mp3 = Path(tl["audio_path"])

    fade_out_start = max(0.0, duration - 1.2)
    filter_complex = (
        f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
        f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"equalizer=f=1500:t=q:w=1.2:g=-4.5,"
        f"volume=0.26,afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_start:.3f}:d=1.1[mus];"
        f"[0:a]asplit=2[v_main][v_sc];"
        f"[mus][v_sc]sidechaincompress=threshold=0.03:ratio=4.2:attack=30:release=380:makeup=1[mus_duck];"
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
    prepare_plates_and_depth_maps()
    tl = build_synced_narration(BEATS, OUT_DIR, rate="+4%", pitch="-1Hz")
    print(f"Duration: {tl['duration']}s | Beats: {len(tl['beats'])} | Chunks: {len(tl['caption_chunks'])}")
    for b in tl["beats"]:
        print(f"  {b['id']:12s}: {b['start']:5.2f}s -> {b['end']:5.2f}s ({len(b['words'])} words)")
    mix = build_luxury_audio(
        OUT_DIR / "timeline.json",
        REPO_ROOT / "assets/music/02_luxury_architectural_chill.mp3",
        OUT_DIR / "audio_mix.m4a",
    )
    print("Luxury audio mix ready:", mix, mix.stat().st_size, "bytes")
