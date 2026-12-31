#!/usr/bin/env python3
"""
Motor automático de publicaciones para El Grano de Oro (@elgranodeoro_ve).
Hora Venezuela (VET, UTC-4):
  - --slot 1        -> 11:00 AM VET Diario: 1 publicación en el feed de Instagram
                       Rotación estricta día a día:
                         Día 1: Catálogo
                         Día 2: Blog Recetas
                         Día 3: Blog Salud
                         (y vuelve a empezar sin repetir ítems hasta completar cada lista)
  - --slot carousel ->  6:30 PM VET Martes y Jueves: Carrusel 4:5 (5 láminas)
  - --slot video    ->  6:30 PM VET Sábados: Video Reel 9:16 con voz venezolana

Respaldo automático en TeraBox (/ElGranoDeOro/<fecha>/<tipo>) y sincronización en vivo con Firestore.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import html
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from brand_config import get_brand, get_social
from sync_catalog import fetch_bytes, sync as sync_firestore
from terabox_backup import backup_files_to_terabox

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
STATE_FILE = DATA_DIR / "rotation_state.json"
ASSETS_DIR = BASE_DIR / "assets"
OUTPUT_DIR = BASE_DIR / "output"
VET = timezone(timedelta(hours=-4))

GRAPH_BASE = "https://graph.facebook.com/v21.0"
PILLAR_CYCLE = ["catalog", "recetas", "salud"]

PILLAR_META = {
    "catalog": {
        "eyebrow": "CATÁLOGO OFICIAL · EL GRANO DE ORO",
        "badge": "100% NATURAL",
        "accent": "#C89B3C",
        "bg_dark": "#1B140E",
        "bg_card": "#261C14",
        "cta_label": "Pedidos al detal y al mayor por WhatsApp",
    },
    "recetas": {
        "eyebrow": "BLOG DE RECETAS · EL GRANO DE ORO",
        "badge": "RECETA SALUDABLE",
        "accent": "#D49B38",
        "bg_dark": "#1D1510",
        "bg_card": "#2A1F17",
        "cta_label": "Receta completa en granodeoro-menu.cloud.run",
    },
    "salud": {
        "eyebrow": "BLOG DE SALUD · EL GRANO DE ORO",
        "badge": "BIENESTAR NATURAL",
        "accent": "#7FA66B",
        "bg_dark": "#141B15",
        "bg_card": "#1E2820",
        "cta_label": "Lee el artículo completo en granodeoro-menu.cloud.run",
    },
}


# ---------------------------------------------------------------------------
# Estado y selección rotativa (Catálogo -> Recetas -> Salud)
# ---------------------------------------------------------------------------

def load_state() -> dict[str, Any]:
    if STATE_FILE.exists():
        st = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    else:
        st = {}
    st.setdefault("pillar_cycle", list(PILLAR_CYCLE))
    st.setdefault("next_feed_pillar_index", 0)
    st.setdefault("next_carousel_pillar_index", 1)
    st.setdefault("next_video_pillar_index", 0)
    st.setdefault("catalog_cycle_used", [])
    st.setdefault("recetas_cycle_used", [])
    st.setdefault("salud_cycle_used", [])
    st.setdefault("carousel_cycle_used", [])
    st.setdefault("video_cycle_used", [])
    st.setdefault("history", [])
    return st


def save_state(state: dict[str, Any]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def load_collections(refresh_live: bool = True) -> dict[str, list[dict[str, Any]]]:
    if refresh_live:
        try:
            return sync_firestore(download_images=False)
        except Exception as exc:
            print(f"[sync] Aviso: usando caché local porque Firestore falló: {exc}")

    def _read(name: str) -> list[dict[str, Any]]:
        p = DATA_DIR / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []

    return {
        "catalog": _read("catalog.json"),
        "recetas": _read("blog_recetas.json"),
        "salud": _read("blog_salud.json"),
    }


def _today_used_ids(state: dict[str, Any], today_str: str) -> set[str]:
    return {
        str(h.get("item_id"))
        for h in state.get("history", [])
        if h.get("date") == today_str and h.get("item_id")
    }


def pick_item_for_pillar(
    collections: dict[str, list[dict[str, Any]]],
    state: dict[str, Any],
    pillar: str,
    today_str: str,
    cycle_key: str | None = None,
) -> tuple[dict[str, Any], bool]:
    items = collections.get(pillar) or []
    if not items:
        raise RuntimeError(f"No hay elementos disponibles para el pilar '{pillar}'.")
    key = cycle_key or f"{pillar}_cycle_used"
    used = set(state.get(key, []))
    today_blocked = _today_used_ids(state, today_str)

    candidates = [it for it in items if it["id"] not in used and it["id"] not in today_blocked]
    cycle_reset = False
    if not candidates:
        candidates = [it for it in items if it["id"] not in today_blocked] or list(items)
        used = set()
        cycle_reset = True

    chosen = candidates[0]
    used.add(chosen["id"])
    state[key] = sorted(used)
    return chosen, cycle_reset


# ---------------------------------------------------------------------------
# Helpers de imagen, texto y copywriter para El Grano de Oro
# ---------------------------------------------------------------------------

def ensure_local_image(item: dict[str, Any]) -> Path:
    media_dir = ASSETS_DIR / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    out = media_dir / f"{item['content_type']}_{item['slug'][:45]}.jpg"
    if not out.exists() and item.get("image_urls"):
        out.write_bytes(fetch_bytes(item["image_urls"][0]))
    return out


def _img_to_data_uri(path: Path) -> str:
    ext = path.suffix.lower().lstrip(".")
    mime = "image/png" if ext == "png" else "image/jpeg"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _clean_md(text: str) -> str:
    t = re.sub(r"\*\*(.*?)\*\*", r"\1", text or "")
    t = re.sub(r"^#+\s*", "", t, flags=re.MULTILINE)
    return t.strip()


def extract_key_points(item: dict[str, Any], max_points: int = 3) -> list[tuple[str, str]]:
    """Extrae 3 bloques limpios (título, detalle) para carrusel o guión desde el producto o artículo."""
    ctype = item.get("content_type", "catalog")
    desc = item.get("description") or item.get("short_description") or ""
    sections = re.split(r"\n##\s+", "\n" + desc)
    points: list[tuple[str, str]] = []
    for sec in sections[1:]:
        lines = [ln.strip() for ln in sec.splitlines() if ln.strip()]
        if not lines:
            continue
        heading = _clean_md(lines[0])[:58]
        body_lines = [_clean_md(re.sub(r"^[-*\d.\s]+", "", ln)) for ln in lines[1:5]]
        body = " · ".join([b for b in body_lines if b])[:220]
        if heading and body:
            points.append((heading, body))
        if len(points) >= max_points:
            break

    if len(points) < max_points:
        if ctype == "catalog":
            defaults = [
                ("Calidad 100% Natural", item.get("short_description") or "Semillas seleccionadas directo del campo."),
                ("Detal y Al Mayor", "Ideal para tu mesa diaria, panaderías, restaurantes y emprendimientos gastronómicos."),
                ("Pedidos Directos", "Escríbenos por WhatsApp al +58 412-489-8245 y recibe atención personalizada."),
            ]
        elif ctype == "recetas":
            defaults = [
                ("Fácil y Nutritiva", item.get("short_description") or "Prepara esta receta práctica con ajonjolí natural."),
                ("Ingrediente Estrella", "El ajonjolí y el tahini de El Grano de Oro aportan sabor auténtico y grasas saludables."),
                ("Receta Completa", "Encuentra ingredientes exactos y paso a paso en nuestro blog oficial."),
            ]
        else:
            defaults = [
                ("Beneficio Comprobado", item.get("short_description") or "Descubre cómo el ajonjolí apoya tu bienestar diario."),
                ("Rico en Nutrientes", "Fuente natural de calcio, fibra, antioxidantes y minerales esenciales."),
                ("Guía Completa", "Lee el artículo completo en el blog de El Grano de Oro."),
            ]
        for d in defaults:
            if len(points) >= max_points:
                break
            points.append(d)

    return points[:max_points]


def _summarize_article_for_sales(item: dict[str, Any], pillar: str) -> str:
    """Transforma el contenido largo del artículo de la web en un resumen vendedor con viñetas cortas."""
    pts = extract_key_points(item, max_points=3)
    bullets: list[str] = []
    icons = ["🥄", "✅", "✨"] if pillar == "recetas" else ["💚", "🌿", "⭐"]
    for idx, (head, body) in enumerate(pts):
        short_body = body.strip()
        if len(short_body) > 130:
            short_body = short_body[:127].rsplit(" ", 1)[0] + "..."
        bullets.append(f"{icons[idx % len(icons)]} {head}: {short_body}")
    return "\n".join(bullets)


def _build_social_caption(item: dict[str, Any], pillar: str, format_kind: str = "feed", platform: str = "instagram") -> str:
    brand = get_brand()
    wa = brand.get("whatsapp_display", "+58 412-489-8245")
    wa_e164 = brand.get("whatsapp_e164", "584124898245")
    site = brand.get("website_domain", "granodeoro-menu.cloud.run")
    title = item["name"]
    summary = (item.get("short_description") or item.get("seo_description") or "").strip()
    link = item.get("permalink") or f"https://{site}/"

    is_ig = platform == "instagram"

    if pillar == "catalog":
        hook = f"🌾✨ ¿Buscas calidad 100% natural? Conoce nuestro {title} 💛"
        if format_kind == "carousel":
            hook = f"👉 Desliza y descubre por qué todos eligen {title} 🌾✨"
        elif format_kind == "video":
            hook = f"🎥 ¡Mira de cerca nuestro {title}! 🌾✨"

        web_cta = (
            "🌐 Visita nuestra página web para ver todo el catálogo — el enlace está anclado en los links de la descripción de nuestra cuenta (@elgranodeoro_ve) 🔗"
            if is_ig
            else f"🌐 Mira el catálogo completo en nuestra página web:\n👉 https://{site}/"
        )
        wa_cta = (
            f"📲 ¿Quieres cotizar o hacer tu pedido hoy? Escríbenos directo al WhatsApp {wa} (atención rápida al detal y al mayor) 💬👇"
            if is_ig
            else f"📲 ¿Quieres presupuesto o hacer tu pedido hoy? Escríbenos directo al WhatsApp {wa}:\n👉 https://wa.me/{wa_e164}"
        )
        body = (
            f"{summary}\n\n"
            f"💛 ¿Por qué elegir El Grano de Oro?\n"
            f"✅ 100% natural, fresco y seleccionado directo del campo\n"
            f"✅ Ideal para tu hogar, panadería, restaurante o emprendimiento\n"
            f"✅ Ventas al detal y al mayor con atención personalizada\n\n"
            f"{web_cta}\n\n"
            f"{wa_cta}"
        )
        tags = [
            "#ElGranoDeOro", "#Ajonjoli", "#SemillasDeAjonjoli", "#100PorCientoNatural",
            "#AlimentacionSaludable", "#ComidaSaludable", "#Venezuela", "#EmprendedoresVenezuela",
            "#AlMayorYDetal", "#VidaSana", "#TendenciaSaludable", "#Tahini",
        ]
    elif pillar == "recetas":
        hook = f"🥣✨ ¡Prepara hoy esta delicia! {title} 🤤"
        if format_kind == "carousel":
            hook = f"👉 Desliza y guarda esta receta fácil: {title} 🥣✨"
        elif format_kind == "video":
            hook = f"🎥 ¡Receta rápida y deliciosa! {title} 🥣✨"

        recap = _summarize_article_for_sales(item, "recetas")
        web_cta = (
            "📖 Para ver el artículo y la receta completa visita nuestra página web — la dirección está anclada en los links de la descripción de nuestra cuenta (@elgranodeoro_ve) 🔗✨"
            if is_ig
            else f"📖 Para ver el artículo y la receta completa visita nuestra página web:\n👉 {link}"
        )
        wa_cta = (
            f"🛒 ¿Quieres preparar esta receta en casa con ingredientes 100% naturales? Pide tu ajonjolí o tahini artesanal por WhatsApp al {wa} (detal y al mayor) 📲💛"
            if is_ig
            else f"🛒 ¿Quieres preparar esta receta con ingredientes 100% naturales? Haz tu pedido por WhatsApp ({wa}):\n👉 https://wa.me/{wa_e164}"
        )
        body = (
            f"{summary}\n\n"
            f"🔥 Resumen rápido de la receta:\n"
            f"{recap}\n\n"
            f"{web_cta}\n\n"
            f"{wa_cta}"
        )
        tags = [
            "#RecetasSaludables", "#RecetasFaciles", "#RecetasConAjonjoli", "#ElGranoDeOro",
            "#CocinaSaludable", "#Tahini", "#SnacksSaludables", "#AlimentacionConsciente",
            "#CocinaVenezuela", "#ComidaReal", "#VidaSaludable", "#Venezuela",
        ]
    else:
        hook = f"🌿💚 ¿Sabías esto? {title} ✨"
        if format_kind == "carousel":
            hook = f"👉 Desliza y descubre este secreto natural: {title} 🌿💚"
        elif format_kind == "video":
            hook = f"🎥 Tu salud merece lo natural: {title} 🌿💚"

        recap = _summarize_article_for_sales(item, "salud")
        web_cta = (
            "📖 Para ver el artículo completo visita nuestra página web — la dirección está anclada en los links de la descripción de nuestra cuenta (@elgranodeoro_ve) 🔗✨"
            if is_ig
            else f"📖 Para ver el artículo completo visita nuestra página web:\n👉 {link}"
        )
        wa_cta = (
            f"🌾 Empieza hoy a cuidar tu bienestar con semillas de ajonjolí 100% naturales. Solicita tu presupuesto o haz tu pedido por WhatsApp al {wa} 📲💚"
            if is_ig
            else f"🌾 Empieza hoy a cuidar tu bienestar con semillas 100% naturales. Haz tu pedido por WhatsApp ({wa}):\n👉 https://wa.me/{wa_e164}"
        )
        body = (
            f"{summary}\n\n"
            f"💡 Claves principales del artículo:\n"
            f"{recap}\n\n"
            f"{web_cta}\n\n"
            f"{wa_cta}"
        )
        tags = [
            "#SaludNatural", "#BeneficiosDelAjonjoli", "#Bienestar", "#Nutricion",
            "#ElGranoDeOro", "#VidaSana", "#HabitosSaludables", "#Superalimentos",
            "#AlimentacionSaludable", "#SaludVenezuela", "#100PorCientoNatural", "#Venezuela",
        ]

    return f"{hook}\n\n{body}\n\n{' '.join(tags)}"


def build_instagram_caption(item: dict[str, Any], pillar: str, format_kind: str = "feed") -> str:
    return _build_social_caption(item, pillar, format_kind=format_kind, platform="instagram")


def build_facebook_caption(item: dict[str, Any], pillar: str, format_kind: str = "feed") -> str:
    return _build_social_caption(item, pillar, format_kind=format_kind, platform="facebook")


# ---------------------------------------------------------------------------
# Redimensionado limpio de las fotos originales de la web (sin modificarlas)
# ---------------------------------------------------------------------------

def resize_photo_feed(photo_path: Path, out_path: Path, size: tuple[int, int] = (1080, 1080)) -> Path:
    """Redimensiona la foto original de la web a 1080x1080 (Instagram Feed) sin alterar ni agregar textos."""
    from PIL import Image, ImageOps

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(photo_path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        fitted = ImageOps.fit(im, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
        fitted.save(out_path, format="JPEG", quality=95, optimize=True)
    return out_path


def resize_photo_story(photo_path: Path, out_path: Path, size: tuple[int, int] = (1080, 1920)) -> Path:
    """Adapta la foto original de la web a 1080x1920 (Instagram Stories/Reels) manteniendo la foto íntegra sin textos."""
    from PIL import Image, ImageFilter, ImageOps

    out_path.parent.mkdir(parents=True, exist_ok=True)
    target_w, target_h = size
    with Image.open(photo_path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        # Fondo suave a partir de la misma foto para llenar 9:16 sin recortar la imagen original
        bg = ImageOps.fit(im, (target_w, target_h), method=Image.Resampling.LANCZOS)
        bg = bg.filter(ImageFilter.GaussianBlur(radius=36))
        # Foto original completa ajustada al ancho 1080px sin recortar ni modificar
        fg = ImageOps.contain(im, (target_w, target_h), method=Image.Resampling.LANCZOS)
        x = (target_w - fg.width) // 2
        y = (target_h - fg.height) // 2
        bg.paste(fg, (x, y))
        bg.save(out_path, format="JPEG", quality=95, optimize=True)
    return out_path


# ---------------------------------------------------------------------------
# Renderizado HTML -> JPG con Playwright (láminas informativas de Carrusel)
# ---------------------------------------------------------------------------

def render_html_to_jpg(jobs: list[dict[str, Any]]) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for job in jobs:
                out_path = Path(job["out_path"])
                out_path.parent.mkdir(parents=True, exist_ok=True)
                page = browser.new_page(viewport={"width": job["width"], "height": job["height"]})
                page.set_content(job["html"], wait_until="load")
                page.wait_for_timeout(300)
                page.screenshot(path=str(out_path), type="jpeg", quality=92)
                page.close()
        finally:
            browser.close()


def _editorial_subtitle(item: dict[str, Any], pillar: str) -> str:
    raw = (item.get("short_description") or "").strip()
    if raw:
        first = re.split(r"[.!?]\s+", raw)[0].strip().rstrip(".")
        if 12 <= len(first) <= 68:
            return first
    if pillar == "catalog":
        return "CALIDAD PREMIUM · DETAL Y AL MAYOR"
    if pillar == "recetas":
        return "Receta natural · Lista en minutos"
    return "Bienestar natural en tu día a día"


def build_feed_card_html(item: dict[str, Any], pillar: str, photo_path: Path) -> str:
    """Diseña publicación vertical 4:5 (1080x1350) estilo editorial El Grano de Oro:
    logo dorado centrado arriba, título Serif dorado, subtítulo blanco y pie elegante."""
    logo_path = ASSETS_DIR / "brand" / "logo-el-grano-de-oro.png"
    logo_uri = _img_to_data_uri(logo_path) if logo_path.exists() else ""
    photo_uri = _img_to_data_uri(photo_path)

    raw_title = (item.get("name") or "El Grano de Oro").strip()
    title = html.escape(raw_title.upper())
    subtitle = html.escape(_editorial_subtitle(item, pillar))

    # Ajusta tamaño de fuente del título según longitud para mantener armonía editorial
    tlen = len(raw_title)
    if tlen <= 22:
        title_size = 74
    elif tlen <= 36:
        title_size = 62
    elif tlen <= 52:
        title_size = 52
    else:
        title_size = 44

    if pillar == "catalog":
        footer_html = '<div class="cta-pill">Pide directo por WhatsApp · <strong>elgranodeoro.cloud.run</strong></div>'
    else:
        footer_html = '<div class="footer-text">El Grano de Oro · @elgranodeoro_ve</div>'

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1080px; height: 1350px; overflow: hidden;
    font-family: 'DejaVu Sans', 'Liberation Sans', sans-serif;
    background: #1B140E; color: #FAF6EE; position: relative;
  }}
  .photo-wrap {{
    position: absolute; inset: 0; width: 1080px; height: 1350px; overflow: hidden;
  }}
  .photo-wrap img {{
    width: 100%; height: 100%; object-fit: cover; object-position: center 70%;
  }}
  .scrim-top {{
    position: absolute; top: 0; left: 0; right: 0; height: 500px;
    background: linear-gradient(180deg,
      rgba(16, 11, 7, 0.88) 0%,
      rgba(16, 11, 7, 0.68) 44%,
      rgba(16, 11, 7, 0.22) 78%,
      rgba(16, 11, 7, 0.0) 100%);
    z-index: 2;
  }}
  .scrim-bottom {{
    position: absolute; bottom: 0; left: 0; right: 0; height: 220px;
    background: linear-gradient(0deg,
      rgba(16, 11, 7, 0.80) 0%,
      rgba(16, 11, 7, 0.30) 55%,
      rgba(16, 11, 7, 0.0) 100%);
    z-index: 2;
  }}
  .header {{
    position: absolute; top: 34px; left: 64px; right: 64px;
    display: flex; flex-direction: column; align-items: center; text-align: center;
    z-index: 3;
  }}
  .logo-wrap {{
    display: flex; flex-direction: column; align-items: center; margin-bottom: 12px;
  }}
  .logo-wrap img {{
    height: 68px; width: auto; object-fit: contain;
    filter: drop-shadow(0 4px 12px rgba(0, 0, 0, 0.55));
    margin-bottom: 6px;
  }}
  .brand-name {{
    font-family: Georgia, 'DejaVu Serif', serif;
    font-size: 20px; font-weight: 700; letter-spacing: 4.5px;
    color: #E6C47A; text-transform: uppercase;
    text-shadow: 0 2px 10px rgba(0, 0, 0, 0.65);
  }}
  h1 {{
    font-family: Georgia, 'DejaVu Serif', serif;
    font-size: {title_size}px; line-height: 1.06; font-weight: 700;
    color: #E6C47A; letter-spacing: 1px;
    text-shadow: 0 4px 18px rgba(0, 0, 0, 0.72);
    max-width: 940px; margin-bottom: 10px;
  }}
  .subtitle {{
    font-size: 24px; line-height: 1.28; font-weight: 400;
    color: #FFFFFF; letter-spacing: 0.4px;
    text-shadow: 0 2px 12px rgba(0, 0, 0, 0.75);
    max-width: 860px; margin-bottom: 14px;
  }}
  .divider {{
    width: 320px; height: 2px;
    background: linear-gradient(90deg, rgba(230,196,122,0) 0%, rgba(230,196,122,0.92) 50%, rgba(230,196,122,0) 100%);
  }}
  .footer-wrap {{
    position: absolute; bottom: 38px; left: 56px; right: 56px;
    display: flex; justify-content: center; align-items: center;
    z-index: 3;
  }}
  .cta-pill {{
    background: rgba(250, 246, 238, 0.96);
    border: 2.5px solid #C89B3C;
    border-radius: 999px;
    padding: 16px 40px;
    font-size: 24px; color: #2A1D13;
    box-shadow: 0 10px 28px rgba(0, 0, 0, 0.42);
  }}
  .cta-pill strong {{ color: #1B140E; font-weight: 700; }}
  .footer-text {{
    font-size: 25px; font-weight: 500; letter-spacing: 0.6px;
    color: #E6C47A;
    text-shadow: 0 2px 10px rgba(0, 0, 0, 0.85);
  }}
</style>
</head>
<body>
  <div class="photo-wrap">
    <img src="{photo_uri}" alt="{title}" />
  </div>
  <div class="scrim-top"></div>
  <div class="scrim-bottom"></div>
  <div class="header">
    <div class="logo-wrap">
      {f'<img src="{logo_uri}" alt="El Grano de Oro" />' if logo_uri else ''}
      <div class="brand-name">EL GRANO DE ORO</div>
    </div>
    <h1>{title}</h1>
    <div class="subtitle">{subtitle}</div>
    <div class="divider"></div>
  </div>
  <div class="footer-wrap">
    {footer_html}
  </div>
</body>
</html>"""


def build_story_card_html(item: dict[str, Any], pillar: str, photo_path: Path) -> str:
    """Diseña Historia vertical 9:16 (1080x1920) con el mismo estilo editorial
    de El Grano de Oro, respetando las zonas seguras de Instagram Stories."""
    logo_path = ASSETS_DIR / "brand" / "logo-el-grano-de-oro.png"
    logo_uri = _img_to_data_uri(logo_path) if logo_path.exists() else ""
    photo_uri = _img_to_data_uri(photo_path)

    raw_title = (item.get("name") or "El Grano de Oro").strip()
    title = html.escape(raw_title.upper())
    subtitle = html.escape(_editorial_subtitle(item, pillar))

    tlen = len(raw_title)
    if tlen <= 22:
        title_size = 76
    elif tlen <= 36:
        title_size = 64
    elif tlen <= 52:
        title_size = 54
    else:
        title_size = 46

    if pillar == "catalog":
        pill_text = "Pide directo por WhatsApp · <strong>elgranodeoro.cloud.run</strong>"
    elif pillar == "recetas":
        pill_text = "Receta completa en · <strong>elgranodeoro.cloud.run</strong>"
    else:
        pill_text = "Guía completa en · <strong>elgranodeoro.cloud.run</strong>"

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1080px; height: 1920px; overflow: hidden;
    font-family: 'DejaVu Sans', 'Liberation Sans', sans-serif;
    background: #1B140E; color: #FAF6EE; position: relative;
  }}
  .photo-wrap {{
    position: absolute; inset: 0; width: 1080px; height: 1920px; overflow: hidden;
  }}
  .photo-wrap img {{
    width: 100%; height: 100%; object-fit: cover; object-position: center;
  }}
  .scrim-top {{
    position: absolute; top: 0; left: 0; right: 0; height: 820px;
    background: linear-gradient(180deg,
      rgba(16, 11, 7, 0.88) 0%,
      rgba(16, 11, 7, 0.68) 48%,
      rgba(16, 11, 7, 0.22) 80%,
      rgba(16, 11, 7, 0.0) 100%);
    z-index: 2;
  }}
  .scrim-bottom {{
    position: absolute; bottom: 0; left: 0; right: 0; height: 420px;
    background: linear-gradient(0deg,
      rgba(16, 11, 7, 0.86) 0%,
      rgba(16, 11, 7, 0.42) 55%,
      rgba(16, 11, 7, 0.0) 100%);
    z-index: 2;
  }}
  .header {{
    position: absolute; top: 190px; left: 64px; right: 64px;
    display: flex; flex-direction: column; align-items: center; text-align: center;
    z-index: 3;
  }}
  .logo-wrap {{
    display: flex; flex-direction: column; align-items: center; margin-bottom: 22px;
  }}
  .logo-wrap img {{
    height: 88px; width: auto; object-fit: contain;
    filter: drop-shadow(0 4px 12px rgba(0, 0, 0, 0.55));
    margin-bottom: 10px;
  }}
  .brand-name {{
    font-family: Georgia, 'DejaVu Serif', serif;
    font-size: 23px; font-weight: 700; letter-spacing: 5px;
    color: #E6C47A; text-transform: uppercase;
    text-shadow: 0 2px 10px rgba(0, 0, 0, 0.65);
  }}
  h1 {{
    font-family: Georgia, 'DejaVu Serif', serif;
    font-size: {title_size}px; line-height: 1.08; font-weight: 700;
    color: #E6C47A; letter-spacing: 1px;
    text-shadow: 0 4px 18px rgba(0, 0, 0, 0.72);
    max-width: 950px; margin-bottom: 20px;
  }}
  .subtitle {{
    font-size: 30px; line-height: 1.32; font-weight: 400;
    color: #FFFFFF; letter-spacing: 0.4px;
    text-shadow: 0 2px 12px rgba(0, 0, 0, 0.75);
    max-width: 880px; margin-bottom: 24px;
  }}
  .divider {{
    width: 360px; height: 2px;
    background: linear-gradient(90deg, rgba(230,196,122,0) 0%, rgba(230,196,122,0.92) 50%, rgba(230,196,122,0) 100%);
  }}
  .footer-wrap {{
    position: absolute; bottom: 210px; left: 56px; right: 56px;
    display: flex; flex-direction: column; align-items: center; gap: 18px;
    z-index: 3;
  }}
  .cta-pill {{
    background: rgba(250, 246, 238, 0.96);
    border: 2.5px solid #C89B3C;
    border-radius: 999px;
    padding: 18px 42px;
    font-size: 25px; color: #2A1D13;
    box-shadow: 0 10px 28px rgba(0, 0, 0, 0.45);
  }}
  .cta-pill strong {{ color: #1B140E; font-weight: 700; }}
  .footer-text {{
    font-size: 24px; font-weight: 500; letter-spacing: 0.6px;
    color: #E6C47A;
    text-shadow: 0 2px 10px rgba(0, 0, 0, 0.85);
  }}
</style>
</head>
<body>
  <div class="photo-wrap">
    <img src="{photo_uri}" alt="{title}" />
  </div>
  <div class="scrim-top"></div>
  <div class="scrim-bottom"></div>
  <div class="header">
    <div class="logo-wrap">
      {f'<img src="{logo_uri}" alt="El Grano de Oro" />' if logo_uri else ''}
      <div class="brand-name">EL GRANO DE ORO</div>
    </div>
    <h1>{title}</h1>
    <div class="subtitle">{subtitle}</div>
    <div class="divider"></div>
  </div>
  <div class="footer-wrap">
    <div class="cta-pill">{pill_text}</div>
    <div class="footer-text">El Grano de Oro · @elgranodeoro_ve</div>
  </div>
</body>
</html>"""


def build_carousel_slides_html(item: dict[str, Any], pillar: str, photo_path: Path) -> list[str]:
    meta = PILLAR_META[pillar]
    logo_path = ASSETS_DIR / "brand" / "logo-el-grano-de-oro.png"
    logo_uri = _img_to_data_uri(logo_path) if logo_path.exists() else ""
    points = extract_key_points(item, max_points=3)
    wa = html.escape(get_brand().get("whatsapp_display", "+58 412-489-8245"))
    title = html.escape(item["name"])

    slides = [build_feed_card_html(item, pillar, photo_path)]
    for idx, (pt_title, pt_body) in enumerate(points, start=2):
        slides.append(f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="UTF-8" /><style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1080px; height: 1350px; background: {meta['bg_dark']}; color: #FAF6EE;
    font-family: 'DejaVu Sans', sans-serif; padding: 72px;
    display: flex; flex-direction: column; justify-content: space-between;
  }}
  .top {{ display: flex; justify-content: space-between; align-items: center; }}
  .eyebrow {{ font-size: 20px; letter-spacing: 2px; color: {meta['accent']}; font-weight: 700; }}
  .num {{ font-size: 24px; color: #C9BDA9; font-weight: 700; }}
  .card {{
    background: {meta['bg_card']}; border: 2px solid rgba(200,155,60,0.4);
    border-radius: 36px; padding: 72px 64px;
  }}
  .step-tag {{
    display: inline-block; background: {meta['accent']}; color: #1B140E;
    font-weight: 800; font-size: 22px; padding: 10px 26px; border-radius: 999px; margin-bottom: 34px;
  }}
  h2 {{ font-family: Georgia, serif; font-size: 56px; line-height: 1.15; margin-bottom: 30px; color: #FFFDF8; }}
  p {{ font-size: 32px; line-height: 1.5; color: #E8DEC9; }}
  .foot {{ display: flex; justify-content: space-between; font-size: 22px; color: #C9BDA9; }}
</style></head><body>
  <div class="top"><div class="eyebrow">{meta['eyebrow']}</div><div class="num">{idx} / 5</div></div>
  <div class="card">
    <div class="step-tag">CLAVE #{idx - 1}</div>
    <h2>{html.escape(pt_title)}</h2>
    <p>{html.escape(pt_body)}</p>
  </div>
  <div class="foot"><span>El Grano de Oro · @elgranodeoro_ve</span><span>Desliza →</span></div>
</body></html>""")

    slides.append(f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="UTF-8" /><style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1080px; height: 1350px; background: radial-gradient(circle at top, #352618, {meta['bg_dark']});
    color: #FAF6EE; font-family: 'DejaVu Sans', sans-serif; padding: 80px;
    display: flex; flex-direction: column; justify-content: center; align-items: center; text-align: center; gap: 36px;
  }}
  img {{ width: 170px; height: 170px; border-radius: 50%; border: 3px solid {meta['accent']}; }}
  h2 {{ font-family: Georgia, serif; font-size: 58px; line-height: 1.15; max-width: 860px; }}
  p {{ font-size: 30px; line-height: 1.45; color: #E8DEC9; max-width: 820px; }}
  .cta {{
    background: {meta['accent']}; color: #1B140E; font-size: 30px; font-weight: 800;
    padding: 24px 48px; border-radius: 999px;
  }}
  .sub {{ font-size: 24px; color: #C9BDA9; }}
</style></head><body>
  {f'<img src="{logo_uri}" alt="El Grano de Oro" />' if logo_uri else ''}
  <h2>Guarda este post y disfrútalo con El Grano de Oro</h2>
  <p>{title}</p>
  <div class="cta">WhatsApp: {wa}</div>
  <div class="sub">Catálogo y Blog en granodeoro-menu.cloud.run · @elgranodeoro_ve</div>
</body></html>""")
    return slides


# ---------------------------------------------------------------------------
# Video Reel 9:16 (Sábados) con voz venezolana + música + foto animada
# ---------------------------------------------------------------------------

def build_reel_video(item: dict[str, Any], pillar: str, photo_path: Path, out_mp4: Path) -> Path:
    import edge_tts

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_mp4.parent / f"tmp_{item['slug'][:20]}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    points = extract_key_points(item, max_points=2)
    narration = (
        f"{item['name']}. "
        f"{item.get('short_description', '')} "
        f"{points[0][0]}: {points[0][1]}. "
        "Descubre más recetas, beneficios y nuestro catálogo 100 por ciento natural en El Grano de Oro, "
        "o escríbenos por WhatsApp al 0412, 489, 8245."
    )
    narration = re.sub(r"\s+", " ", narration).strip()
    voice_mp3 = tmp_dir / "voice.mp3"

    async def _tts() -> None:
        comm = edge_tts.Communicate(narration, voice="es-VE-PaolaNeural", rate="-4%")
        await comm.save(str(voice_mp3))

    asyncio.run(_tts())

    # Duración exacta del audio de voz
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(voice_mp3)],
        capture_output=True, text=True, check=True,
    )
    dur = max(10.0, min(45.0, float(probe.stdout.strip()) + 1.2))

    # Adaptar la foto original de la web a 1080x1920 sin agregar textos ni modificarla
    frame_jpg = tmp_dir / "reel_frame.jpg"
    resize_photo_story(photo_path, frame_jpg, size=(1080, 1920))

    music_file = ASSETS_DIR / "music" / "02_luxury_architectural_chill.mp3"
    frames = int(dur * 30)
    vf = f"scale=1188:2112,zoompan=z='min(zoom+0.0005,1.08)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30,format=yuv420p"

    cmd = ["ffmpeg", "-y", "-loop", "1", "-i", str(frame_jpg), "-i", str(voice_mp3)]
    if music_file.exists():
        cmd += ["-stream_loop", "-1", "-i", str(music_file)]
        cmd += [
            "-filter_complex",
            "[1:a]volume=1.15[v];[2:a]volume=0.14[m];[v][m]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v", "-map", "[aout]",
        ]
    else:
        cmd += ["-map", "0:v", "-map", "1:a"]

    cmd += ["-vf", vf, "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_mp4)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_mp4


# ---------------------------------------------------------------------------
# Subida a Cloudinary + Publicación directa en Instagram (@elgranodeoro_ve)
# ---------------------------------------------------------------------------

def upload_to_cloudinary(file_path: Path, resource_type: str = "image") -> str:
    cloud_name = os.environ.get("CLOUDINARY_CLOUD_NAME", "anljc6uz")
    api_key = os.environ.get("CLOUDINARY_API_KEY", "").strip()
    api_secret = os.environ.get("CLOUDINARY_API_SECRET", "").strip()
    if not api_key or not api_secret:
        raise RuntimeError("Faltan CLOUDINARY_API_KEY o CLOUDINARY_API_SECRET para alojar el archivo antes de publicarlo en Instagram.")

    timestamp = str(int(time.time()))
    folder = "el-grano-de-oro/social"
    sig_str = f"folder={folder}&timestamp={timestamp}{api_secret}"
    signature = hashlib.sha1(sig_str.encode("utf-8")).hexdigest()

    boundary = f"----GranoDeOro{uuid.uuid4().hex}"
    fields = {"api_key": api_key, "folder": folder, "timestamp": timestamp, "signature": signature}
    body = bytearray()
    for k, v in fields.items():
        body.extend(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8"))
    mime = "video/mp4" if resource_type == "video" else "image/jpeg"
    body.extend(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
        f"Content-Type: {mime}\r\n\r\n".encode("utf-8")
    )
    body.extend(file_path.read_bytes())
    body.extend(f"\r\n--{boundary}--\r\n".encode("utf-8"))

    url = f"https://api.cloudinary.com/v1_1/{cloud_name}/{resource_type}/upload"
    req = urllib.request.Request(
        url, data=bytes(body), method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["secure_url"]


def _ig_post(path: str, token: str, payload: dict[str, Any]) -> dict[str, Any]:
    req = urllib.request.Request(
        f"{GRAPH_BASE}/{path.lstrip('/')}",
        data=urllib.parse.urlencode(payload).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _ig_wait_container(container_id: str, token: str, timeout_s: int = 120) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        url = f"{GRAPH_BASE}/{container_id}?fields=status_code"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            st = json.loads(resp.read().decode("utf-8")).get("status_code")
        if st == "FINISHED":
            return
        if st == "ERROR":
            raise RuntimeError(f"Instagram container {container_id} falló con status ERROR.")
        time.sleep(4)


def publish_instagram_feed(image_path: Path, caption: str) -> dict[str, Any]:
    token = os.environ.get("META_ACCESS_TOKEN", "").strip()
    ig_id = (os.environ.get("IG_BUSINESS_ID") or get_social().get("instagram_id") or "").strip()
    if not token or not ig_id or ig_id.startswith("PEGAR_"):
        raise RuntimeError("Falta META_ACCESS_TOKEN o IG_BUSINESS_ID para publicar en Instagram.")
    img_url = upload_to_cloudinary(image_path, resource_type="image")
    c = _ig_post(f"{ig_id}/media", token, {"image_url": img_url, "caption": caption})
    _ig_wait_container(c["id"], token)
    pub = _ig_post(f"{ig_id}/media_publish", token, {"creation_id": c["id"]})
    return {"instagram_media_id": pub.get("id"), "image_url": img_url}


def publish_instagram_story(image_path: Path) -> dict[str, Any]:
    token = os.environ.get("META_ACCESS_TOKEN", "").strip()
    ig_id = (os.environ.get("IG_BUSINESS_ID") or get_social().get("instagram_id") or "").strip()
    if not token or not ig_id or ig_id.startswith("PEGAR_"):
        raise RuntimeError("Falta META_ACCESS_TOKEN o IG_BUSINESS_ID para publicar Historia en Instagram.")
    img_url = upload_to_cloudinary(image_path, resource_type="image")
    c = _ig_post(f"{ig_id}/media", token, {"media_type": "STORIES", "image_url": img_url})
    _ig_wait_container(c["id"], token)
    pub = _ig_post(f"{ig_id}/media_publish", token, {"creation_id": c["id"]})
    return {"instagram_story_id": pub.get("id"), "story_url": img_url}


def publish_instagram_carousel(slide_paths: list[Path], caption: str) -> dict[str, Any]:
    token = os.environ.get("META_ACCESS_TOKEN", "").strip()
    ig_id = (os.environ.get("IG_BUSINESS_ID") or get_social().get("instagram_id") or "").strip()
    if not token or not ig_id or ig_id.startswith("PEGAR_"):
        raise RuntimeError("Falta META_ACCESS_TOKEN o IG_BUSINESS_ID para publicar carrusel en Instagram.")
    children: list[str] = []
    for sp in slide_paths:
        url = upload_to_cloudinary(sp, resource_type="image")
        child = _ig_post(f"{ig_id}/media", token, {"image_url": url, "is_carousel_item": "true"})
        _ig_wait_container(child["id"], token)
        children.append(child["id"])
    parent = _ig_post(
        f"{ig_id}/media",
        token,
        {"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption},
    )
    _ig_wait_container(parent["id"], token)
    pub = _ig_post(f"{ig_id}/media_publish", token, {"creation_id": parent["id"]})
    return {"instagram_carousel_id": pub.get("id"), "slides": len(children)}


def publish_instagram_reel(video_path: Path, caption: str) -> dict[str, Any]:
    token = os.environ.get("META_ACCESS_TOKEN", "").strip()
    ig_id = (os.environ.get("IG_BUSINESS_ID") or get_social().get("instagram_id") or "").strip()
    if not token or not ig_id or ig_id.startswith("PEGAR_"):
        raise RuntimeError("Falta META_ACCESS_TOKEN o IG_BUSINESS_ID para publicar Reel en Instagram.")
    vid_url = upload_to_cloudinary(video_path, resource_type="video")
    c = _ig_post(f"{ig_id}/media", token, {"media_type": "REELS", "video_url": vid_url, "caption": caption})
    _ig_wait_container(c["id"], token, timeout_s=180)
    pub = _ig_post(f"{ig_id}/media_publish", token, {"creation_id": c["id"]})
    return {"instagram_reel_id": pub.get("id"), "video_url": vid_url}


# ---------------------------------------------------------------------------
# Ejecutores por bloque horario
# ---------------------------------------------------------------------------

def _get_fb_page_credentials() -> tuple[str, str]:
    token = os.environ.get("META_ACCESS_TOKEN", "").strip()
    page_id = (os.environ.get("FB_PAGE_ID") or get_social().get("facebook_page_id") or "").strip()
    if not token or not page_id:
        raise RuntimeError("Falta META_ACCESS_TOKEN o FB_PAGE_ID para publicar en Facebook Fan Page.")
    url = f"{GRAPH_BASE}/me/accounts?fields=id,access_token&limit=50"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        pages = json.loads(resp.read().decode("utf-8")).get("data", [])
    match = next((p for p in pages if str(p.get("id")) == page_id), None)
    page_token = (match or {}).get("access_token") or token
    return page_id, page_token


def publish_facebook_photo(image_url: str, caption: str) -> dict[str, Any]:
    page_id, page_token = _get_fb_page_credentials()
    res = _ig_post(f"{page_id}/photos", page_token, {"url": image_url, "message": caption, "published": "true"})
    return {"facebook_photo_id": res.get("id"), "facebook_post_id": res.get("post_id")}


def publish_facebook_video(video_url: str, caption: str) -> dict[str, Any]:
    page_id, page_token = _get_fb_page_credentials()
    res = _ig_post(f"{page_id}/videos", page_token, {"file_url": video_url, "description": caption})
    return {"facebook_video_id": res.get("id")}


def run_feed_slot(dry_run: bool = False, advance_state_in_dry_run: bool = False) -> dict[str, Any]:
    today_str = datetime.now(VET).date().isoformat()
    collections = load_collections(refresh_live=True)
    state = load_state()

    cycle = state.get("pillar_cycle") or PILLAR_CYCLE
    idx = int(state.get("next_feed_pillar_index", 0)) % len(cycle)
    pillar = cycle[idx]
    item, cycle_reset = pick_item_for_pillar(collections, state, pillar, today_str)

    photo_path = ensure_local_image(item)
    out_dir = OUTPUT_DIR / today_str
    flyer_jpg = out_dir / f"feed_{pillar}_{item['slug'][:35]}.jpg"
    story_jpg = out_dir / f"story_{pillar}_{item['slug'][:35]}.jpg"
    out_dir.mkdir(parents=True, exist_ok=True)
    render_html_to_jpg([
        {
            "html": build_feed_card_html(item, pillar, photo_path),
            "width": 1080,
            "height": 1350,
            "out_path": flyer_jpg,
        },
        {
            "html": build_story_card_html(item, pillar, photo_path),
            "width": 1080,
            "height": 1920,
            "out_path": story_jpg,
        },
    ])
    ig_caption = build_instagram_caption(item, pillar, format_kind="feed")
    fb_caption = build_facebook_caption(item, pillar, format_kind="feed")
    (out_dir / f"feed_{pillar}_{item['slug'][:35]}_ig_caption.txt").write_text(ig_caption, encoding="utf-8")
    (out_dir / f"feed_{pillar}_{item['slug'][:35]}_fb_caption.txt").write_text(fb_caption, encoding="utf-8")

    state["next_feed_pillar_index"] = (idx + 1) % len(cycle)
    state["history"].append({
        "date": today_str,
        "slot": "feed_and_story",
        "pillar": pillar,
        "item_id": item["id"],
        "item_name": item["name"],
        "cycle_reset": cycle_reset,
    })

    result: dict[str, Any] = {
        "ok": True,
        "mode": "dry_run" if dry_run else "live",
        "slot": "feed_and_story",
        "pillar": pillar,
        "next_pillar": cycle[state["next_feed_pillar_index"]],
        "item_id": item["id"],
        "item_name": item["name"],
        "image": str(flyer_jpg),
        "story": str(story_jpg),
    }

    if dry_run:
        if advance_state_in_dry_run:
            save_state(state)
        return result

    pub = publish_instagram_feed(flyer_jpg, ig_caption)
    result["publish_instagram"] = pub
    try:
        result["publish_story"] = publish_instagram_story(story_jpg)
    except Exception as exc:
        result["publish_story_error"] = str(exc)
    try:
        result["publish_facebook"] = publish_facebook_photo(pub["image_url"], fb_caption)
    except Exception as exc:
        result["publish_facebook_error"] = str(exc)
    save_state(state)
    tb = backup_files_to_terabox([flyer_jpg, story_jpg], today_str, subfolder=f"feed_{pillar}")
    if tb:
        result["terabox_backup"] = tb
    return result


def run_carousel_slot(dry_run: bool = False) -> dict[str, Any]:
    today_str = datetime.now(VET).date().isoformat()
    collections = load_collections(refresh_live=True)
    state = load_state()

    cycle = state.get("pillar_cycle") or PILLAR_CYCLE
    idx = int(state.get("next_carousel_pillar_index", 1)) % len(cycle)
    pillar = cycle[idx]
    item, _ = pick_item_for_pillar(collections, state, pillar, today_str, cycle_key="carousel_cycle_used")

    photo_path = ensure_local_image(item)
    out_dir = OUTPUT_DIR / today_str / f"carousel_{pillar}_{item['slug'][:28]}"
    slides_html = build_carousel_slides_html(item, pillar, photo_path)
    slide_paths: list[Path] = []
    # Lámina 1: foto original de la web sin modificar, redimensionada a 1080x1080
    cover_path = out_dir / "slide_01.jpg"
    resize_photo_feed(photo_path, cover_path, size=(1080, 1080))
    slide_paths.append(cover_path)
    # Láminas 2-5: tarjetas informativas en 1080x1080
    jobs = []
    for i, shtml in enumerate(slides_html[1:], start=2):
        sp = out_dir / f"slide_{i:02d}.jpg"
        slide_paths.append(sp)
        jobs.append({"html": shtml.replace("height: 1350px;", "height: 1080px;"), "out_path": sp, "width": 1080, "height": 1080})
    if jobs:
        render_html_to_jpg(jobs)

    ig_caption = build_instagram_caption(item, pillar, format_kind="carousel")
    fb_caption = build_facebook_caption(item, pillar, format_kind="carousel")
    (out_dir / "ig_caption.txt").write_text(ig_caption, encoding="utf-8")
    (out_dir / "fb_caption.txt").write_text(fb_caption, encoding="utf-8")

    state["next_carousel_pillar_index"] = (idx + 1) % len(cycle)
    state["history"].append({
        "date": today_str,
        "slot": "carousel",
        "pillar": pillar,
        "item_id": item["id"],
        "item_name": item["name"],
    })

    result: dict[str, Any] = {
        "ok": True,
        "mode": "dry_run" if dry_run else "live",
        "slot": "carousel",
        "pillar": pillar,
        "item_name": item["name"],
        "slides": [str(p) for p in slide_paths],
    }
    if dry_run:
        return result

    result["publish_instagram"] = publish_instagram_carousel(slide_paths, ig_caption)
    try:
        cover_url = upload_to_cloudinary(cover_path, resource_type="image")
        result["publish_facebook"] = publish_facebook_photo(cover_url, fb_caption)
    except Exception as exc:
        result["publish_facebook_error"] = str(exc)
    save_state(state)
    tb = backup_files_to_terabox(slide_paths, today_str, subfolder=f"carousel_{pillar}")
    if tb:
        result["terabox_backup"] = tb
    return result


def run_video_slot(dry_run: bool = False) -> dict[str, Any]:
    today_str = datetime.now(VET).date().isoformat()
    collections = load_collections(refresh_live=True)
    state = load_state()

    cycle = state.get("pillar_cycle") or PILLAR_CYCLE
    idx = int(state.get("next_video_pillar_index", 0)) % len(cycle)
    pillar = cycle[idx]
    item, _ = pick_item_for_pillar(collections, state, pillar, today_str, cycle_key="video_cycle_used")

    photo_path = ensure_local_image(item)
    out_mp4 = OUTPUT_DIR / today_str / f"reel_{pillar}_{item['slug'][:30]}.mp4"
    build_reel_video(item, pillar, photo_path, out_mp4)
    ig_caption = build_instagram_caption(item, pillar, format_kind="video")
    fb_caption = build_facebook_caption(item, pillar, format_kind="video")
    (out_mp4.with_suffix(".txt")).write_text(ig_caption, encoding="utf-8")

    state["next_video_pillar_index"] = (idx + 1) % len(cycle)
    state["history"].append({
        "date": today_str,
        "slot": "video",
        "pillar": pillar,
        "item_id": item["id"],
        "item_name": item["name"],
    })

    result: dict[str, Any] = {
        "ok": True,
        "mode": "dry_run" if dry_run else "live",
        "slot": "video",
        "pillar": pillar,
        "item_name": item["name"],
        "video": str(out_mp4),
    }
    if dry_run:
        return result

    pub_ig = publish_instagram_reel(out_mp4, ig_caption)
    result["publish_instagram"] = pub_ig
    try:
        result["publish_facebook"] = publish_facebook_video(pub_ig["video_url"], fb_caption)
    except Exception as exc:
        result["publish_facebook_error"] = str(exc)
    save_state(state)
    tb = backup_files_to_terabox([out_mp4], today_str, subfolder=f"reel_{pillar}")
    if tb:
        result["terabox_backup"] = tb
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Auto-publicador de El Grano de Oro (@elgranodeoro_ve)")
    parser.add_argument("--slot", required=True, choices=["1", "carousel", "video"])
    parser.add_argument("--dry-run", action="store_true", help="Genera el contenido sin publicar en Instagram")
    args = parser.parse_args()

    if args.slot == "1":
        res = run_feed_slot(dry_run=args.dry_run)
    elif args.slot == "carousel":
        res = run_carousel_slot(dry_run=args.dry_run)
    else:
        res = run_video_slot(dry_run=args.dry_run)

    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
