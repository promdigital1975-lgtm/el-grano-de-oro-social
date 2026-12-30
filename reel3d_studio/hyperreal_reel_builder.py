#!/usr/bin/env python3
"""
Motor Automatizado de Reels Hiperrealistas de Cine (Betel Colores).

Genera Reels verticales 1080x1920 @ 30fps con:
  - Motor WebGL2 3D depth-parallax (`still-to-film` / `hyperreal_template.html`)
  - Banco de placas fotográficas ARRI Alexa 35 en `assets/cinema_plates/`
  - Alternancia automática del Avatar Embajador presentando el producto real:
      * use_avatar=True  -> Embajadora pelirroja presentando el envase real sobre consola de mármol travertino
      * use_avatar=False -> Comercial arquitectónico puro con el envase real sobre pedestal de mármol travertino
  - Recorte seguro de envase (`make_safe_product_cutout`) que protege franjas blancas de etiquetas
  - Voz venezolana natural de estudio (`es-VE-PaolaNeural`) + música de tendencia con auto-ducking
    (CERO efectos mecánicos/whoosh sintéticos)
  - Portada oficial 1080x1920 capturada directamente del beat Hero (Avatar o Pedestal)
"""

import argparse
import html
import json
import re
import subprocess
import sys
import urllib.parse
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from copywriter import _clean_bullet, pick_short_benefits
from music_manager import pick_trending_track
from reel3d_studio.render_reel import render_reel
from reel3d_studio.voice_sync import build_synced_narration


def _to_repo_url(path: Path) -> str:
    rel = path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    return "/" + urllib.parse.quote(rel, safe="/")


def make_safe_product_cutout(src_img: Path, out_png: Path) -> Path:
    """
    Extrae el envase real con fondo transparente limpio SIN morder franjas blancas
    de etiquetas ni tapas de cubetas (e.g. Satinado Deluxe, Fachad-Bet, Esmalt-Bet).
    """
    out_png.parent.mkdir(parents=True, exist_ok=True)
    im = Image.open(src_img).convert("RGBA")
    arr = np.array(im)
    h, w, _ = arr.shape

    rgb = arr[:, :, :3].astype(np.int16)
    alpha = arr[:, :, 3]

    # Si ya trae transparencia real (>8% píxeles transparentes), solo recortar bordes limpios
    if np.mean(alpha < 20) > 0.08:
        bbox = im.getbbox()
        if bbox:
            im = im.crop(bbox)
        im.save(out_png, optimize=True)
        return out_png

    # Detectar fondo blanco/gris muy claro conectado a los 4 bordes
    max_c = rgb.max(axis=2)
    min_c = rgb.min(axis=2)
    is_bg_cand = (min_c >= 232) & ((max_c - min_c) <= 22)

    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    for x in range(w):
        if is_bg_cand[0, x]:
            visited[0, x] = True
            q.append((0, x))
        if is_bg_cand[h - 1, x]:
            visited[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if is_bg_cand[y, 0] and not visited[y, 0]:
            visited[y, 0] = True
            q.append((y, 0))
        if is_bg_cand[y, w - 1] and not visited[y, w - 1]:
            visited[y, w - 1] = True
            q.append((y, w - 1))

    # Primero localizar el núcleo no-blanco (tapa, cuerpo con color, base) para proteger franjas blancas internas
    non_white = ~is_bg_cand
    ys, xs = np.where(non_white)
    if len(xs) > 50 and len(ys) > 50:
        bx0, bx1 = int(xs.min()), int(xs.max())
        by0, by1 = int(ys.min()), int(ys.max())
        bw = max(1, bx1 - bx0)
        bh = max(1, by1 - by0)
        # Barrera protectora interior: impide que el flood-fill invada bandas blancas centrales de la etiqueta
        prot_x0 = bx0 + int(bw * 0.09)
        prot_x1 = bx1 - int(bw * 0.09)
        prot_y0 = by0 + int(bh * 0.14)
        prot_y1 = by1 - int(bh * 0.14)
    else:
        prot_x0, prot_x1, prot_y0, prot_y1 = w, 0, h, 0

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and is_bg_cand[ny, nx]:
                if prot_x0 <= nx <= prot_x1 and prot_y0 <= ny <= prot_y1:
                    continue
                visited[ny, nx] = True
                q.append((ny, nx))

    new_alpha = np.where(visited, 0, 255).astype(np.uint8)
    # Suavizado sutil de 1px en los contornos para evitar dientes de sierra sobre el mármol
    alpha_im = Image.fromarray(new_alpha, mode="L").filter(ImageFilter.GaussianBlur(radius=0.8))
    arr[:, :, 3] = np.array(alpha_im)
    out_im = Image.fromarray(arr, mode="RGBA")
    bbox = out_im.getbbox()
    if bbox:
        pad = 6
        x0 = max(0, bbox[0] - pad)
        y0 = max(0, bbox[1] - pad)
        x1 = min(w, bbox[2] + pad)
        y1 = min(h, bbox[3] + pad)
        out_im = out_im.crop((x0, y0, x1, y1))
    out_im.save(out_png, optimize=True)
    return out_png


def select_cinema_world(prod: dict) -> str:
    """Clasifica el producto en su escenario arquitectónico hiperrealista ideal."""
    txt = (prod.get("name", "") + " " + " ".join(prod.get("categories") or [])).lower()
    if any(k in txt for k in ("fachad", "exterior", "hidro-exterior", "cancha", "trafico", "tráfico", "vialidad")):
        return "exterior"
    if any(k in txt for k in ("esmalte", "esmalt", "herreria", "herrería", "anticorrosivo", "cromato", "alquídic", "alquidic", "epox", "masilla")):
        return "industrial"
    return "interior"


def _clean_product_title(name: str) -> str:
    s = re.sub(r"\s+", " ", (name or "").strip())
    return s


def _split_headline_html(name: str) -> str:
    clean = _clean_product_title(name)
    words = clean.split()
    if len(words) <= 1:
        return f"<span>{html.escape(clean.title())}</span>"
    split_at = max(1, len(words) // 2)
    left = html.escape(" ".join(words[:split_at]).title())
    right = html.escape(" ".join(words[split_at:]).title())
    return f"{left} <span>{right}</span>"


def _extract_yield_callout(prod: dict) -> tuple[str, str, str]:
    """Extrae rendimiento real de la ficha del producto si existe, sin inventar cifras."""
    yield_lines = [y.strip() for y in (prod.get("yield") or []) if y and len(y.strip()) > 6]
    for line in yield_lines:
        m = re.search(r"(\d+(?:\s*(?:a|-|–)\s*\d+)?\s*m²[^\.,;]*)", line, flags=re.IGNORECASE)
        if m:
            metric = re.sub(r"\s+", " ", m.group(1)).strip()
            badge = metric.upper()[:24]
            spoken = f"Ofrece un excelente rendimiento de {metric.replace('m²', 'metros cuadrados')} para aprovechar cada aplicación."
            return badge, metric.upper()[:40], spoken
    return (
        "ALTO RENDIMIENTO",
        "MÁXIMO CUBRIMIENTO Y DURABILIDAD",
        "Su excelente cubrimiento y adherencia aseguran un acabado duradero que protege tu inversión.",
    )


def _short_benefit_spoken(text: str, fallback: str) -> str:
    raw = re.sub(r"^.*?\bUso:\s*[A-Za-zÁÉÍÓÚáéíóúñÑ\s/]{3,28}?(?=(?:Pintura|Recubrimiento|Acabado|Fórmula|Diseñad|Formulada|Excelente|Alta|Alto|Ofrece))", "", text or "", flags=re.IGNORECASE).strip()
    t = _clean_bullet(raw or (text or ""), 115).strip()
    if len(t) < 18:
        return fallback
    return t


def _natural_benefit_sentence(raw: str, fallback: str) -> str:
    """Convierte un bullet corto de catálogo (ej. 'Buen poder cubriente') en una frase natural y coherente."""
    txt = re.sub(r"\s+", " ", (raw or "").strip()).rstrip(".")
    if not txt or len(txt) < 4:
        return fallback
    low = txt.lower()
    if any(v in low for v in ("ofrece ", "brinda ", "protege ", "resiste ", "permite ", "garantiza ", "ideal para ", "se limpia ", "seca ", "cubre ")):
        return txt[0].upper() + txt[1:] + "."
    if low.startswith(("buen ", "buena ", "excelente ", "alto ", "alta ", "gran ", "máxima ", "maxima ", "óptima ", "optima ")):
        return f"Ofrece {low} desde la primera aplicación."
    if low.startswith(("fácil ", "facil ", "rápido ", "rapido ", "rápida ", "rapida ")):
        return f"Destaca por su {low} en cada proyecto."
    return f"Te brinda {low} con acabado profesional."


def _pick_varied_plate(pool: list[tuple[str, str]], prod: dict, offset: int = 0) -> tuple[str, str]:
    pid = int(prod.get("id") or 0) + offset
    return pool[pid % len(pool)]


def build_cinema_script_and_shots(prod: dict, use_avatar: bool) -> dict:
    """
    Construye guion 6-beats con COHERENCIA VISUAL-AUDIO 100% sincronizada:
      - Si el guion dice "limpia la superficie / se limpia con paño" -> Embajadora (uniforme oficial) limpiando con paño.
      - Si el guion dice "pinta tus paredes con rodillo" -> Embajadora (uniforme oficial) pintando pared con rodillo.
      - Si el guion dice "aplica con brocha sobre rejas y metales" -> Embajadora (uniforme oficial) pintando reja con brocha.
      - Si el guion dice "Te presento <PRODUCTO>" -> Embajadora (uniforme oficial) presentando el envase real sobre consola de mármol.
    En los turnos sin avatar (1 SÍ / 1 NO), mantiene la misma coherencia usando placas arquitectónicas puras.
    """
    world = select_cinema_world(prod)
    name = _clean_product_title(prod["name"])
    name_upper = name.upper()
    cat = (prod.get("categories") or ["Betel Colores"])[0]
    benefits = pick_short_benefits(prod, 3)
    yield_badge, yield_spec, yield_spoken = _extract_yield_callout(prod)

    b1_spoken = _short_benefit_spoken(
        benefits[0],
        "Fórmula de alto desempeño pensada para el clima venezolano.",
    )
    b2_spoken = _short_benefit_spoken(
        benefits[1],
        "Excelente adherencia, cobertura uniforme y resistencia real.",
    )

    cta_badge = f"BETEL COLORES • {cat.upper()[:26]}"
    hero_badge = "EJECUTIVA DE VENTAS" if use_avatar else "PRODUCTO ESTRELLA"
    hero_intro = (
        f"Te presento {name} de Betel Colores: calidad profesional para resultados impecables."
        if use_avatar
        else f"Presentamos {name} de Betel Colores: calidad profesional para tus espacios."
    )

    # Beat 3 (Hero): Embajadora con uniforme oficial presentando el producto real vs Pedestal de mármol puro
    if use_avatar:
        hero_shot = {
            "id": "hero",
            "plate": "/assets/cinema_plates/avatar_presenter.jpg",
            "depth": "/assets/cinema_plates/avatar_presenter_depth.png",
            "dref": 0.72,
            "sat": 1.04,
            "warmth": 0.20,
            "contrast": 1.03,
            "warm_atmosphere": True,
            "sub": 2,
            "specK": "RECOMENDADO BETEL COLORES",
            "specV": name_upper[:36],
            "product_placement": {
                "x": 0.755,
                "anchorBottomY": 0.798,
                "d": 0.72,
                "maxW": 0.295,
                "maxH": 0.205,
                "shadowAlpha": 0.76,
                "lightMatch": True,
            },
            "cam": {
                "vx": [0.505, 0.495],
                "vy": [0.505, 0.495],
                "lz": [0.02, 0.085],
                "pz": 0.10,
                "px": [-0.010, 0.010],
                "py": [0.004, -0.004],
                "roll": [-0.20, 0.20],
            },
        }
    else:
        hero_shot = {
            "id": "hero",
            "plate": "/assets/cinema_plates/p3_pedestal.jpg",
            "depth": "/assets/cinema_plates/p3_pedestal_depth.png",
            "sway": "/assets/cinema_plates/p3_pedestal_sway.png",
            "swayAmp": [0.0022, 0.0012],
            "dref": 0.62,
            "sat": 1.06,
            "warmth": 0.30,
            "contrast": 1.04,
            "warm_atmosphere": True,
            "sub": 2,
            "specK": cat.upper()[:30],
            "specV": name_upper[:36],
            "product_placement": {
                "x": 0.502,
                "anchorBottomY": 0.542,
                "d": 0.62,
                "maxW": 0.37,
                "maxH": 0.29,
                "shadowAlpha": 0.78,
                "lightMatch": True,
            },
            "cam": {
                "vx": [0.515, 0.485],
                "vy": [0.50, 0.47],
                "lz": [0.05, 0.14],
                "pz": 0.14,
                "px": [-0.018, 0.018],
                "py": [0.005, -0.005],
                "roll": [-0.30, 0.30],
            },
        }

    # Escenas de acción reutilizables con la Embajadora (uniforme oficial Betel Colores)
    def shot_avatar_roller(shot_id: str, spec_k: str, spec_v: str) -> dict:
        return {
            "id": shot_id,
            "plate": "/assets/cinema_plates/avatar_paint_roller.jpg",
            "depth": "/assets/cinema_plates/avatar_paint_roller_depth.png",
            "water": "/assets/cinema_plates/avatar_paint_roller_water.png",
            "flow": [0.0, -0.60],
            "flowAmt": 0.0012,
            "dref": 0.70,
            "sat": 1.05,
            "warmth": 0.24,
            "contrast": 1.03,
            "warm_atmosphere": True,
            "sub": 2,
            "specK": spec_k,
            "specV": spec_v,
            "cam": {
                "vx": [0.495, 0.505],
                "vy": [0.515, 0.485],
                "lz": [0.02, 0.09],
                "pz": 0.10,
                "px": [-0.010, 0.010],
                "py": [0.006, -0.006],
                "roll": [-0.20, 0.20],
            },
        }

    def shot_avatar_brush(shot_id: str, spec_k: str, spec_v: str) -> dict:
        return {
            "id": shot_id,
            "plate": "/assets/cinema_plates/avatar_paint_brush.jpg",
            "depth": "/assets/cinema_plates/avatar_paint_brush_depth.png",
            "dref": 0.72,
            "sat": 1.06,
            "warmth": 0.26,
            "contrast": 1.04,
            "warm_atmosphere": True,
            "sub": 2,
            "specK": spec_k,
            "specV": spec_v,
            "cam": {
                "vx": [0.505, 0.495],
                "vy": [0.51, 0.49],
                "lz": [0.02, 0.095],
                "pz": 0.10,
                "px": [0.010, -0.010],
                "py": [0.004, -0.004],
                "roll": [0.20, -0.20],
            },
        }

    def shot_avatar_clean(shot_id: str, spec_k: str, spec_v: str) -> dict:
        return {
            "id": shot_id,
            "plate": "/assets/cinema_plates/avatar_clean_surface.jpg",
            "depth": "/assets/cinema_plates/avatar_clean_surface_depth.png",
            "dref": 0.70,
            "sat": 1.05,
            "warmth": 0.22,
            "contrast": 1.03,
            "warm_atmosphere": False,
            "sub": 2,
            "specK": spec_k,
            "specV": spec_v,
            "cam": {
                "vx": [0.495, 0.508],
                "vy": [0.505, 0.495],
                "lz": [0.03, 0.095],
                "pz": 0.10,
                "px": [-0.010, 0.010],
                "py": [-0.004, 0.004],
                "roll": [-0.20, 0.18],
            },
        }

    # Escenas arquitectónicas puras para los videos sin avatar (turno alterno)
    def shot_pure_roller(shot_id: str, spec_k: str, spec_v: str) -> dict:
        return {
            "id": shot_id,
            "plate": "/assets/cinema_plates/p2_roller.jpg",
            "depth": "/assets/cinema_plates/p2_roller_depth.png",
            "water": "/assets/cinema_plates/p2_roller_water.png",
            "flow": [0.0, -0.65],
            "flowAmt": 0.0014,
            "dref": 0.65,
            "sat": 1.08,
            "warmth": 0.35,
            "contrast": 1.05,
            "warm_atmosphere": True,
            "sub": 2,
            "specK": spec_k,
            "specV": spec_v,
            "cam": {"vx": [0.49, 0.51], "vy": [0.54, 0.45], "lz": [0.07, 0.16], "pz": 0.15, "px": [-0.015, 0.015], "py": [0.010, -0.010], "roll": [0.45, -0.35]},
        }

    def shot_pure_clean(shot_id: str, spec_k: str, spec_v: str) -> dict:
        return {
            "id": shot_id,
            "plate": "/assets/cinema_plates/p4_washable.jpg",
            "depth": "/assets/cinema_plates/p4_washable_depth.png",
            "water": "/assets/cinema_plates/p4_washable_water.png",
            "sway": "/assets/cinema_plates/p4_washable_sway.png",
            "flow": [0.15, 0.85],
            "flowAmt": 0.0014,
            "dref": 0.60,
            "sat": 1.06,
            "warmth": 0.22,
            "contrast": 1.04,
            "warm_atmosphere": False,
            "sub": 2,
            "specK": spec_k,
            "specV": spec_v,
            "cam": {"vx": [0.51, 0.49], "vy": [0.51, 0.49], "lz": [0.06, 0.15], "pz": 0.14, "px": [0.015, -0.015], "py": [-0.006, 0.006], "roll": [0.30, -0.25]},
        }

    if world == "industrial":
        hook_eyebrow = "HERRERÍA Y PROTECCIÓN"
        hook_headline_html = "¿Tus rejas y metales<br/><em>necesitan protección real?</em>"
        beats = [
            {
                "id": "before",
                "badge": "PROTECCIÓN DE METALES",
                "spoken": "¿Tus rejas o portones metálicos necesitan protección real?",
                "pad_after": 0.20,
            },
            {
                "id": "prep",
                "badge": "PASO 1 • LIMPIEZA",
                "spoken": "Primero limpia bien la superficie de polvo y grasa para lograr máxima adherencia.",
                "pad_after": 0.22,
            },
            {
                "id": "hero",
                "badge": hero_badge,
                "spoken": hero_intro,
                "pad_after": 0.24,
            },
            {
                "id": "apply",
                "badge": "APLICA CON BROCHA",
                "spoken": f"Aplica fácilmente con brocha sobre rejas y metales. {_natural_benefit_sentence(b1_spoken, 'Ofrece excelente adherencia y cobertura uniforme.')}",
                "pad_after": 0.22,
            },
            {
                "id": "after",
                "badge": yield_badge,
                "spoken": f"{_natural_benefit_sentence(b2_spoken, 'Protege tus estructuras del óxido y la intemperie.')} {yield_spoken}",
                "pad_after": 0.22,
            },
            {
                "id": "cta",
                "badge": "BETEL COLORES",
                "spoken": "Envío gratis en Maracay. Escríbenos por nuestro chat de WhatsApp, o entra a betelcolores.com.",
                "pad_after": 0.95,
            },
        ]
        shots = [
            {
                "id": "before",
                "plate": "/assets/cinema_plates/metal_gate.jpg",
                "depth": "/assets/cinema_plates/metal_gate_depth.png",
                "dref": 0.55,
                "sat": 0.80,
                "warmth": -0.35,
                "contrast": 1.06,
                "warm_atmosphere": False,
                "sub": 2,
                "specK": None,
                "cam": {"vx": [0.48, 0.52], "vy": [0.52, 0.48], "lz": [0.08, 0.18], "pz": 0.15, "px": [-0.016, 0.016], "py": [0.005, -0.005], "roll": [-0.30, 0.25]},
            },
            shot_avatar_clean("prep", "PASO 1 • PREPARACIÓN", "LIMPIA POLVO Y GRASA ANTES DE PINTAR")
            if use_avatar
            else shot_pure_clean("prep", "PASO 1 • PREPARACIÓN", "SUPERFICIE LIMPIA PARA MÁXIMA ADHERENCIA"),
            hero_shot,
            shot_avatar_brush("apply", "APLICACIÓN CON BROCHA", "COBERTURA UNIFORME EN REJAS Y METALES")
            if use_avatar
            else {
                "id": "apply",
                "plate": "/assets/cinema_plates/metal_gate.jpg",
                "depth": "/assets/cinema_plates/metal_gate_depth.png",
                "dref": 0.58,
                "sat": 1.10,
                "warmth": 0.34,
                "contrast": 1.06,
                "warm_atmosphere": True,
                "sub": 2,
                "specK": "APLICACIÓN UNIFORME",
                "specV": "PROTECCIÓN PROFESIONAL PARA METALES",
                "cam": {"vx": [0.52, 0.48], "vy": [0.48, 0.52], "lz": [0.16, 0.06], "pz": 0.14, "px": [0.015, -0.015], "py": [-0.005, 0.005], "roll": [0.30, -0.25]},
            },
            {
                "id": "after",
                "plate": "/assets/cinema_plates/metal_gate.jpg",
                "depth": "/assets/cinema_plates/metal_gate_depth.png",
                "dref": 0.52,
                "sat": 1.12,
                "warmth": 0.40,
                "contrast": 1.06,
                "warm_atmosphere": True,
                "sub": 2,
                "specK": yield_badge,
                "specV": yield_spec,
                "cam": {"vx": [0.49, 0.51], "vy": [0.49, 0.51], "lz": [0.15, 0.04], "pz": 0.12, "px": [-0.012, 0.012], "py": [-0.005, 0.005], "roll": [-0.25, 0.25]},
            },
            {
                "id": "cta",
                "plate": "/assets/cinema_plates/metal_gate.jpg",
                "depth": "/assets/cinema_plates/metal_gate_depth.png",
                "dref": 0.55,
                "sat": 1.04,
                "warmth": 0.28,
                "contrast": 1.04,
                "warm_atmosphere": True,
                "sub": 1,
                "specK": None,
                "cam": {"vx": [0.51, 0.495], "vy": [0.51, 0.50], "lz": [0.05, 0.10], "pz": 0.10, "px": [0.012, 0.002], "py": [0.005, 0.0], "roll": [0.25, 0.0]},
            },
        ]
    elif world == "exterior":
        hook_eyebrow = "FACHADAS Y EXTERIORES"
        hook_headline_html = "¿El sol y la lluvia<br/><em>desgastan tus exteriores?</em>"
        beats = [
            {
                "id": "before",
                "badge": "PROTECCIÓN EXTERIOR",
                "spoken": "¿El sol y la lluvia están desgastando tus paredes y fachadas?",
                "pad_after": 0.20,
            },
            {
                "id": "apply",
                "badge": "PINTA CON RODILLO",
                "spoken": f"Pinta fácilmente con rodillo y renueva tus paredes desde la primera mano. {_natural_benefit_sentence(b1_spoken, 'Ofrece alto poder cubriente y acabado uniforme.')}",
                "pad_after": 0.22,
            },
            {
                "id": "hero",
                "badge": hero_badge,
                "spoken": hero_intro,
                "pad_after": 0.24,
            },
            {
                "id": "clean",
                "badge": "FÁCIL LIMPIEZA",
                "spoken": f"Limpia y mantén tus fachadas impecables sin esfuerzo. {_natural_benefit_sentence(b2_spoken, 'Resiste el sol y la lluvia por mucho más tiempo.')}",
                "pad_after": 0.22,
            },
            {
                "id": "after",
                "badge": yield_badge,
                "spoken": yield_spoken,
                "pad_after": 0.22,
            },
            {
                "id": "cta",
                "badge": "BETEL COLORES",
                "spoken": "Envío gratis en Maracay. Escríbenos por nuestro chat de WhatsApp, o entra a betelcolores.com.",
                "pad_after": 0.95,
            },
        ]
        shots = [
            {
                "id": "before",
                "plate": "/assets/cinema_plates/p1_before.jpg",
                "depth": "/assets/cinema_plates/p1_before_depth.png",
                "dref": 0.45,
                "sat": 0.84,
                "warmth": -0.32,
                "contrast": 1.04,
                "warm_atmosphere": False,
                "sub": 2,
                "specK": None,
                "cam": {"vx": [0.49, 0.51], "vy": [0.51, 0.48], "lz": [0.05, 0.15], "pz": 0.16, "px": [-0.016, 0.016], "py": [0.005, -0.006], "roll": [-0.35, 0.25]},
            },
            shot_avatar_roller("apply", "APLICA CON RODILLO", "ALTO CUBRIMIENTO DESDE LA PRIMERA MANO")
            if use_avatar
            else shot_pure_roller("apply", "APLICA CON RODILLO", "PROTECCIÓN DESDE LA PRIMERA MANO"),
            hero_shot,
            shot_avatar_clean("clean", "FÁCIL MANTENIMIENTO", "SUPERFICIE LIMPIA Y RESISTENTE")
            if use_avatar
            else shot_pure_clean("clean", "CLIMA TROPICAL", "RESISTENTE AL SOL Y LA INTEMPERIE"),
            {
                "id": "after",
                "plate": "/assets/cinema_plates/ext_facade.jpg",
                "depth": "/assets/cinema_plates/ext_facade_depth.png",
                "sway": "/assets/cinema_plates/ext_facade_sway.png",
                "swayAmp": [0.0024, 0.0014],
                "dref": 0.45,
                "sat": 1.10,
                "warmth": 0.36,
                "contrast": 1.05,
                "warm_atmosphere": True,
                "sub": 2,
                "specK": yield_badge,
                "specV": yield_spec,
                "cam": {"vx": [0.49, 0.51], "vy": [0.49, 0.51], "lz": [0.15, 0.04], "pz": 0.12, "px": [-0.012, 0.012], "py": [-0.005, 0.005], "roll": [-0.25, 0.25]},
            },
            {
                "id": "cta",
                "plate": "/assets/cinema_plates/ext_facade.jpg",
                "depth": "/assets/cinema_plates/ext_facade_depth.png",
                "dref": 0.50,
                "sat": 1.04,
                "warmth": 0.30,
                "contrast": 1.04,
                "warm_atmosphere": True,
                "sub": 1,
                "specK": None,
                "cam": {"vx": [0.51, 0.495], "vy": [0.51, 0.50], "lz": [0.05, 0.10], "pz": 0.10, "px": [0.012, 0.002], "py": [0.005, 0.0], "roll": [0.25, 0.0]},
            },
        ]
    else:  # interior
        hook_eyebrow = "INTERIORES DE ALTA GAMA"
        hook_headline_html = "¿Tus paredes perdieron<br/><em>su luz y elegancia?</em>"
        beats = [
            {
                "id": "before",
                "badge": "ANTES • RENOVACIÓN",
                "spoken": "¿Tus paredes perdieron frescura y brillo?",
                "pad_after": 0.20,
            },
            {
                "id": "apply",
                "badge": "PINTA CON RODILLO",
                "spoken": f"Pinta tus paredes con rodillo y transforma la luz de tu hogar. {_natural_benefit_sentence(b1_spoken, 'Ofrece excelente poder cubriente desde la primera mano.')}",
                "pad_after": 0.22,
            },
            {
                "id": "hero",
                "badge": hero_badge,
                "spoken": hero_intro,
                "pad_after": 0.24,
            },
            {
                "id": "clean",
                "badge": "LIMPIEZA FÁCIL",
                "spoken": f"Se limpia fácilmente con un paño para mantener tus paredes impecables. {_natural_benefit_sentence(b2_spoken, 'Su acabado duradero protege tus espacios día a día.')}",
                "pad_after": 0.22,
            },
            {
                "id": "after",
                "badge": yield_badge,
                "spoken": yield_spoken,
                "pad_after": 0.22,
            },
            {
                "id": "cta",
                "badge": "BETEL COLORES",
                "spoken": "Envío gratis en Maracay. Escríbenos por nuestro chat de WhatsApp, o entra a betelcolores.com.",
                "pad_after": 0.95,
            },
        ]
        int_before_plate, int_before_depth = _pick_varied_plate(
            [
                ("/assets/cinema_plates/p1_before.jpg", "/assets/cinema_plates/p1_before_depth.png"),
                ("/assets/cinema_plates/p4_washable.jpg", "/assets/cinema_plates/p4_washable_depth.png"),
            ],
            prod,
        )
        int_after_plate, int_after_depth = _pick_varied_plate(
            [
                ("/assets/cinema_plates/p5_after.jpg", "/assets/cinema_plates/p5_after_depth.png"),
                ("/assets/cinema_plates/ext_facade.jpg", "/assets/cinema_plates/ext_facade_depth.png"),
                ("/assets/cinema_plates/p3_pedestal.jpg", "/assets/cinema_plates/p3_pedestal_depth.png"),
            ],
            prod,
            offset=1,
        )
        shots = [
            {
                "id": "before",
                "plate": int_before_plate,
                "depth": int_before_depth,
                "dref": 0.45,
                "sat": 0.84,
                "warmth": -0.35,
                "contrast": 1.04,
                "warm_atmosphere": False,
                "sub": 2,
                "specK": None,
                "cam": {"vx": [0.49, 0.51], "vy": [0.51, 0.48], "lz": [0.05, 0.15], "pz": 0.17, "px": [-0.016, 0.018], "py": [0.006, -0.007], "roll": [-0.35, 0.25]},
            },
            shot_avatar_roller("apply", "PINTA CON RODILLO", "ALTO CUBRIMIENTO DESDE LA PRIMERA MANO")
            if use_avatar
            else shot_pure_roller("apply", "ACABADO PROFESIONAL", "ALTO CUBRIMIENTO DESDE LA PRIMERA MANO"),
            hero_shot,
            shot_avatar_clean("clean", "FÁCIL MANTENIMIENTO", "SE LIMPIA FÁCILMENTE CON UN PAÑO")
            if use_avatar
            else shot_pure_clean("clean", "FÁCIL MANTENIMIENTO", "ACABADO UNIFORME Y DURADERO"),
            {
                "id": "after",
                "plate": int_after_plate,
                "depth": int_after_depth,
                "dref": 0.45,
                "sat": 1.10,
                "warmth": 0.40,
                "contrast": 1.06,
                "warm_atmosphere": True,
                "sub": 2,
                "specK": yield_badge,
                "specV": yield_spec,
                "cam": {"vx": [0.49, 0.51], "vy": [0.49, 0.51], "lz": [0.16, 0.04], "pz": 0.12, "px": [-0.012, 0.012], "py": [-0.005, 0.005], "roll": [-0.25, 0.25]},
            },
            {
                "id": "cta",
                "plate": "/assets/cinema_plates/p5_after.jpg",
                "depth": "/assets/cinema_plates/p5_after_depth.png",
                "dref": 0.50,
                "sat": 1.04,
                "warmth": 0.34,
                "contrast": 1.04,
                "warm_atmosphere": True,
                "sub": 1,
                "specK": None,
                "cam": {"vx": [0.51, 0.495], "vy": [0.51, 0.50], "lz": [0.05, 0.10], "pz": 0.10, "px": [0.012, 0.002], "py": [0.005, 0.0], "roll": [0.25, 0.0]},
            },
        ]

    return {
        "world": world,
        "beats": beats,
        "hook_eyebrow": hook_eyebrow,
        "hook_headline_html": hook_headline_html,
        "cta_badge": cta_badge,
        "cta_headline_html": _split_headline_html(name),
        "shots": shots,
    }


def build_clean_cinema_audio(timeline_path: Path, music_path: Path, out_m4a: Path) -> Path:
    """
    Mezcla limpia de estudio para Hiperrealista de Cine:
    Únicamente voz venezolana masterizada + música de tendencia con auto-ducking suave.
    CERO efectos mecánicos/whoosh sintéticos.
    """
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


def render_checkerboard_reel_cover(
    prod: dict,
    cutout_png: Path,
    cover_jpg: Path,
    grid_polarity: str = "dark",
    use_avatar: bool = False,
) -> Path:
    """
    Genera una portada oficial 1080x1920 para Instagram/Facebook Reels estrictamente alineada
    al efecto AJEDREZ de la cuadrícula de 3 columnas ('dark' <-> 'light') y a la temporada.
    Toda la composición vive dentro de la zona segura central 4:5 (y: 285..1635) para que
    en el perfil de @betelcolores jamás se recorte el logo, el envase ni el título.
    """
    import base64
    from copywriter import get_season_theme
    from brand_config import brand_asset_path, get_assets_cfg, get_brand
    from design_renderer import render_html_batch
    from rotation_manager import preferred_cgi_scenes_for_product

    brand_cfg = get_brand()
    assets_cfg = get_assets_cfg()
    brand_name = str(brand_cfg.get("name") or "Betel Colores")
    avatar_role_label = str(assets_cfg.get("avatar_role_label") or "EJECUTIVA DE VENTAS").upper()

    pol = "light" if str(grid_polarity or "dark").lower() == "light" else "dark"
    season = get_season_theme()
    scenes = preferred_cgi_scenes_for_product(prod, pol, season_id=season.get("id"))
    bg_path = REPO_ROOT / "assets" / scenes[0]
    logo_path = brand_asset_path("logo_white_border", "assets/brand/logo-betel-white-border.png")
    avatar_path = brand_asset_path("avatar_default", "assets/avatar/avatar_betel_1.jpg")

    def _b64_uri(p: Path, mime: str) -> str:
        return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode("ascii")

    bg_uri = _b64_uri(bg_path, "image/jpeg")
    logo_uri = _b64_uri(logo_path, "image/png")
    prod_uri = _b64_uri(cutout_png, "image/png")
    avatar_uri = _b64_uri(avatar_path, "image/jpeg")

    name_clean = _clean_product_title(prod["name"])
    cat_label = ((prod.get("categories") or [brand_name])[0]).upper()[:32]
    season_label = (season.get("badge") or brand_name.upper()).replace("🎄", "").replace("✨", "").replace("☀️", "").replace("🌧️", "").strip()

    if pol == "dark":
        body_bg = "#090B0E"
        scrim_css = (
            "linear-gradient(180deg, rgba(7,9,13,0.88) 0%, rgba(10,13,18,0.62) 32%, "
            "rgba(10,13,18,0.58) 65%, rgba(6,8,12,0.92) 100%), "
            "radial-gradient(circle at 50% 54%, rgba(229,192,123,0.22) 0%, rgba(8,10,14,0) 58%)"
        )
        pill_bg = "rgba(15, 19, 26, 0.88)"
        pill_border = "rgba(235, 206, 150, 0.55)"
        pill_color = "#F7E2B2"
        eyebrow_color = "#F3D598"
        title_color = "#FFFFFF"
        title_shadow = "0 8px 28px rgba(0,0,0,0.85)"
        sub_bg = "rgba(15, 19, 26, 0.84)"
        sub_color = "#F1EDE4"
        sub_border = "rgba(235, 206, 150, 0.42)"
        avatar_ring = "#E5C07B"
        avatar_tag_bg = "rgba(14,17,22,0.92)"
        avatar_tag_color = "#F3D598"
    else:
        body_bg = "#F7F4EE"
        scrim_css = (
            "linear-gradient(180deg, rgba(252,250,246,0.92) 0%, rgba(250,247,241,0.74) 30%, "
            "rgba(249,246,240,0.68) 66%, rgba(247,243,235,0.94) 100%), "
            "radial-gradient(circle at 50% 54%, rgba(255,255,255,0.82) 0%, rgba(248,244,236,0) 62%)"
        )
        pill_bg = "rgba(255, 255, 255, 0.92)"
        pill_border = "rgba(15, 118, 110, 0.38)"
        pill_color = "#0F5132"
        eyebrow_color = "#0F6E43"
        title_color = "#12171D"
        title_shadow = "0 4px 18px rgba(255,255,255,0.85)"
        sub_bg = "rgba(255, 255, 255, 0.92)"
        sub_color = "#1B242F"
        sub_border = "rgba(15, 118, 110, 0.28)"
        avatar_ring = "#0F766E"
        avatar_tag_bg = "#FFFFFF"
        avatar_tag_color = "#0F5132"

    avatar_badge_html = ""
    if use_avatar:
        avatar_badge_html = f"""
        <div class="avatar-chip">
          <img class="avatar-img" src="{avatar_uri}" alt="{avatar_role_label} {brand_name}" />
          <div class="avatar-tag">{avatar_role_label}</div>
        </div>
        """

    cover_html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1080px; height: 1920px; overflow: hidden; position: relative;
    background: {body_bg};
    font-family: "Inter", "Segoe UI", "DejaVu Sans", system-ui, sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  .bg {{
    position: absolute; inset: 0; width: 100%; height: 100%;
    object-fit: cover;
    filter: {"brightness(0.56) contrast(1.08)" if pol == "dark" else "brightness(1.16) saturate(0.85)"};
  }}
  .scrim {{ position: absolute; inset: 0; background: {scrim_css}; }}
  /* Zona segura central 4:5 (1080x1350) para cuadrícula de 3 columnas en Instagram */
  .safe-4x5 {{
    position: absolute;
    top: 285px; bottom: 285px; left: 0; right: 0;
    display: flex; flex-direction: column; align-items: center;
    padding: 44px 56px 46px;
  }}
  .top-row {{
    width: 100%; display: flex; align-items: center; justify-content: space-between;
    margin-bottom: 34px;
  }}
  .logo {{ height: 92px; width: auto; filter: drop-shadow(0 6px 16px rgba(0,0,0,0.35)); }}
  .reel-pill {{
    padding: 14px 28px; border-radius: 999px;
    background: {pill_bg}; border: 2px solid {pill_border};
    color: {pill_color}; font-size: 21px; font-weight: 900; letter-spacing: 2px;
    text-transform: uppercase; box-shadow: 0 10px 26px rgba(0,0,0,0.22);
  }}
  .eyebrow {{
    font-size: 22px; font-weight: 900; letter-spacing: 3.4px;
    text-transform: uppercase; color: {eyebrow_color};
    margin-bottom: 14px; text-align: center;
  }}
  .headline {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 72px; font-weight: 700; line-height: 1.04;
    text-align: center; color: {title_color}; text-shadow: {title_shadow};
    max-width: 940px; margin-bottom: 24px;
  }}
  .stage {{
    position: relative; width: 100%; flex: 1;
    display: flex; align-items: center; justify-content: center;
  }}
  .prod-wrap {{
    position: relative; display: flex; align-items: center; justify-content: center;
  }}
  .prod-shadow {{
    position: absolute; bottom: -22px; width: 470px; height: 96px; border-radius: 50%;
    background: radial-gradient(ellipse at center, rgba(0,0,0,{"0.78" if pol == "dark" else "0.34"}) 0%, rgba(0,0,0,0) 72%);
  }}
  .prod-img {{
    position: relative; z-index: 2;
    max-width: 560px; max-height: 590px; width: auto; height: auto; object-fit: contain;
    filter: drop-shadow(0 28px 38px rgba(0,0,0,{"0.72" if pol == "dark" else "0.28"}));
  }}
  .avatar-chip {{
    position: absolute; right: 16px; bottom: 26px; z-index: 6;
    display: flex; flex-direction: column; align-items: center;
  }}
  .avatar-img {{
    width: 214px; height: 214px; border-radius: 50%; object-fit: cover; object-position: center 18%;
    border: 6px solid {avatar_ring};
    box-shadow: 0 18px 36px rgba(0,0,0,0.45);
  }}
  .avatar-tag {{
    margin-top: -18px; padding: 7px 16px; border-radius: 999px;
    background: {avatar_tag_bg}; border: 2px solid {avatar_ring};
    color: {avatar_tag_color}; font-size: 14.5px; font-weight: 900; letter-spacing: 1.2px;
    white-space: nowrap;
    box-shadow: 0 6px 16px rgba(0,0,0,0.28);
  }}
  .footer-bar {{
    margin-top: 22px; padding: 16px 34px; border-radius: 999px;
    background: {sub_bg}; border: 2px solid {sub_border};
    color: {sub_color}; font-size: 22px; font-weight: 800; letter-spacing: 1.2px;
    text-transform: uppercase;
    box-shadow: 0 10px 26px rgba(0,0,0,{"0.38" if pol == "dark" else "0.12"});
  }}
</style>
</head>
<body>
  <img class="bg" src="{bg_uri}" alt="" />
  <div class="scrim"></div>
  <div class="safe-4x5">
    <div class="top-row">
      <img class="logo" src="{logo_uri}" alt="Betel Colores" />
      <div class="reel-pill">▶ REEL • BETEL COLORES</div>
    </div>
    <div class="eyebrow">{html.escape(season_label)}</div>
    <div class="headline">{html.escape(name_clean.title())}</div>
    <div class="stage">
      <div class="prod-wrap">
        <div class="prod-shadow"></div>
        <img class="prod-img" src="{prod_uri}" alt="{html.escape(name_clean)}" />
      </div>
      {avatar_badge_html}
    </div>
    <div class="footer-bar">DELIVERY GRATIS MARACAY • @BETELCOLORES</div>
  </div>
</body>
</html>"""

    cover_jpg.parent.mkdir(parents=True, exist_ok=True)
    render_html_batch([{"html": cover_html, "out_path": cover_jpg, "width": 1080, "height": 1920}])
    return cover_jpg


VIDEO_DESIGN_THEMES = (
    "editorial_gold",
    "studio_ivory",
    "coral_pop",
    "emerald_glass",
    "cobalt_pro",
    "terracotta_warm",
)


def pick_video_design_theme(prod: dict, grid_polarity: str = "dark") -> str:
    """Selecciona un tema visual variado para que cada TikTok/Reel tenga diseño propio."""
    pid = int(prod.get("id") or 0)
    pol = str(grid_polarity or "dark").lower()
    if pol == "light":
        pool = ("studio_ivory", "emerald_glass", "terracotta_warm")
    else:
        pool = ("editorial_gold", "coral_pop", "cobalt_pro")
    return pool[pid % len(pool)]


def build_hyperreal_cinema_reel(
    prod: dict,
    out_mp4: Path,
    cover_jpg: Path,
    work_dir: Path,
    use_avatar: bool = False,
    grid_polarity: str = "dark",
    fps: int = 30,
    workers: int = 4,
    scale_factor: float = 1.5,
    keyframes_only: bool = False,
    video_theme: str | None = None,
) -> dict:
    """
    Construye y renderiza un Reel Hiperrealista de Cine 1080x1920 completo para cualquier
    producto del catálogo Betel Colores, con alternancia opcional del Avatar Embajador,
    portada inicial del producto (estilo Feed IG) incrustada desde t=0.0s para TikTok/Reels
    y rotación automática de 6 estilos visuales variados.
    """
    work_dir = Path(work_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = Path(out_mp4).resolve()
    cover_jpg = Path(cover_jpg).resolve()

    # 1. Usar recorte neuronal ISNet pre-verificado en assets/cutouts/ (si existe) o extraerlo con cutout_helper
    prebuilt_cutout = REPO_ROOT / "assets" / "cutouts" / f"{prod['id']}_{prod['slug']}.png"
    cutout_png = work_dir / f"product_{prod['id']}_cutout.png"
    if prebuilt_cutout.exists():
        cutout_png.write_bytes(prebuilt_cutout.read_bytes())
    else:
        local_imgs = prod.get("local_images") or []
        if not local_imgs:
            raise FileNotFoundError(f"El producto {prod.get('id')} no tiene imagen local asignada.")
        src_img = Path(local_imgs[0])
        if not src_img.is_absolute():
            src_img = REPO_ROOT / src_img
        from cutout_helper import remove_white_bg

        remove_white_bg(src_img, cutout_png)

    # 2. Guion 6-beats + cámaras 3D WebGL2 + voz comercial Broadcast HD pausada (-10%, sin pitch-warp)
    plan = build_cinema_script_and_shots(prod, use_avatar=use_avatar)
    for b in plan["beats"]:
        if b["id"] != "cta":
            b["pad_after"] = max(float(b.get("pad_after", 0.25)), 0.36)
    timeline = build_synced_narration(plan["beats"], work_dir, rate="-10%", pitch="+0Hz")
    timeline_path = work_dir / "timeline.json"

    # 3. Música de tendencia rotada + auto-ducking limpio (sin SFX mecánicos)
    mood = "luxury" if plan["world"] == "interior" else None
    music_track = pick_trending_track(mood=mood)
    audio_m4a = work_dir / "audio_mix.m4a"
    build_clean_cinema_audio(timeline_path, music_track, audio_m4a)

    # 4. Generar portada oficial 1080x1920 alineada al AJEDREZ ANTES del render para abrir el video con ella
    render_checkerboard_reel_cover(
        prod=prod,
        cutout_png=cutout_png,
        cover_jpg=cover_jpg,
        grid_polarity=grid_polarity,
        use_avatar=use_avatar,
    )
    intro_cover_local = work_dir / "intro_cover.jpg"
    if cover_jpg.resolve() != intro_cover_local.resolve():
        intro_cover_local.write_bytes(cover_jpg.read_bytes())
    chosen_theme = video_theme or pick_video_design_theme(prod, grid_polarity=grid_polarity)

    # 5. Escribir configuración consumida por hyperreal_template.html
    scene_cfg = {
        "product_id": prod["id"],
        "product_name": prod["name"],
        "use_avatar": bool(use_avatar),
        "grid_polarity": str(grid_polarity or "dark").lower(),
        "video_theme": chosen_theme,
        "intro_cover_url": _to_repo_url(intro_cover_local),
        "intro_cover_dur": 0.88,
        "world": plan["world"],
        "timeline_url": _to_repo_url(timeline_path),
        "product_cutout_url": _to_repo_url(cutout_png),
        "contact_shadow_url": "/assets/cinema_plates/contact_shadow.png",
        "hook_eyebrow": plan["hook_eyebrow"],
        "hook_headline_html": plan["hook_headline_html"],
        "cta_badge": plan["cta_badge"],
        "cta_headline_html": plan["cta_headline_html"],
        "shots": plan["shots"],
    }
    cfg_path = work_dir / "scene_config.json"
    cfg_path.write_text(json.dumps(scene_cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    # 6. Render WebGL2 determinístico paralelo + FFmpeg H.264 (<15 MB)
    scene_url = f"reel3d_studio/scenes/hyperreal_template.html?cfg={urllib.parse.quote(_to_repo_url(cfg_path), safe='/:')}"
    raw_hero_cover = work_dir / "_hero_frame_raw.jpg"
    hero_beat = next((b for b in timeline["beats"] if b["id"] == "hero"), timeline["beats"][0])
    cover_time = round(hero_beat["start"] + (hero_beat["end"] - hero_beat["start"]) * 0.50, 3)

    render_reel(
        scene_rel_url=scene_url,
        timeline_path=timeline_path,
        audio_path=audio_m4a,
        out_mp4=out_mp4,
        fps=fps,
        workers=workers,
        scale_factor=scale_factor,
        keyframes_only=keyframes_only,
        cover_out=raw_hero_cover,
        cover_time=cover_time,
    )

    return {
        "video_mp4": str(out_mp4),
        "cover_jpg": str(cover_jpg),
        "duration": timeline["duration"],
        "use_avatar": bool(use_avatar),
        "grid_polarity": str(grid_polarity or "dark").lower(),
        "video_theme": chosen_theme,
        "world": plan["world"],
        "music_track": music_track.name,
        "size_mb": round(out_mp4.stat().st_size / (1024 * 1024), 2) if out_mp4.exists() else 0.0,
    }


def main():
    parser = argparse.ArgumentParser(description="Renderizador Hiperrealista de Cine Betel Colores")
    parser.add_argument("--product-id", type=int, required=True)
    parser.add_argument("--avatar", action="store_true", help="Incluir embajadora presentando el producto")
    parser.add_argument("--polarity", choices=["dark", "light"], default="dark", help="Polaridad ajedrez de portada IG")
    parser.add_argument("--out", default="", help="Ruta MP4 de salida")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--scale", type=float, default=1.5)
    parser.add_argument("--keyframes-only", action="store_true")
    args = parser.parse_args()

    catalog = json.loads((REPO_ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
    prod = next((p for p in catalog if int(p["id"]) == args.product_id), None)
    if not prod:
        raise SystemExit(f"Producto ID {args.product_id} no encontrado en catalog.json")

    from auto_publish_slot import ensure_product_image

    src = ensure_product_image(prod)
    prod["local_images"] = [str(src)]

    tag = "avatar" if args.avatar else "cinema"
    work_dir = REPO_ROOT / "output" / f"reel_hyper_{prod['id']}_{tag}"
    out_mp4 = Path(args.out) if args.out else work_dir / f"reel_{prod['slug'][:32]}_{tag}.mp4"
    cover_jpg = work_dir / f"cover_{prod['slug'][:32]}_{tag}_{args.polarity}.jpg"

    res = build_hyperreal_cinema_reel(
        prod=prod,
        out_mp4=out_mp4,
        cover_jpg=cover_jpg,
        work_dir=work_dir,
        use_avatar=args.avatar,
        grid_polarity=args.polarity,
        fps=args.fps,
        workers=args.workers,
        scale_factor=args.scale,
        keyframes_only=args.keyframes_only,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
