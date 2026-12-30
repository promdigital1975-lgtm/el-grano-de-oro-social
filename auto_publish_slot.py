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


def build_instagram_caption(item: dict[str, Any], pillar: str, format_kind: str = "feed") -> str:
    brand = get_brand()
    social = get_social()
    wa = brand.get("whatsapp_display", "+58 412-489-8245")
    site = brand.get("website_domain", "granodeoro-menu.cloud.run")
    title = item["name"]
    summary = item.get("short_description") or item.get("seo_description") or ""
    link = item.get("permalink") or f"https://{site}/"

    if pillar == "catalog":
        hook = f"✨ {title}"
        body = (
            f"{summary}\n\n"
            f"🌾 Pureza, aroma y frescura directo del campo a tu mesa o negocio.\n"
            f"📦 Disponible al detal y al mayor.\n"
            f"📲 Haz tu pedido por WhatsApp: {wa}\n"
            f"🌐 Catálogo completo: {site}"
        )
        extra_tags = ["#CatalogoElGranoDeOro", "#AlMayorYDetal", "#AjonjoliVenezuela"]
    elif pillar == "recetas":
        hook = f"🥣 Receta del día: {title}"
        body = (
            f"{summary}\n\n"
            f"⏱️ Lectura rápida: {item.get('read_time', '3 min')}\n"
            f"📖 Mira los ingredientes y el paso a paso completo en nuestro blog:\n"
            f"👉 {link}\n\n"
            f"📲 ¿Necesitas ajonjolí o tahini artesanal para prepararla? Escríbenos al {wa}"
        )
        extra_tags = ["#RecetasConAjonjoli", "#RecetasSaludables", "#CocinaNatural", "#Tahini"]
    else:
        hook = f"🌿 Salud y Bienestar: {title}"
        body = (
            f"{summary}\n\n"
            f"⏱️ Lectura: {item.get('read_time', '4 min')}\n"
            f"📖 Lee la guía completa en nuestro blog:\n"
            f"👉 {link}\n\n"
            f"🌾 Cuida tu alimentación con semillas 100% naturales de El Grano de Oro.\n"
            f"📲 Pedidos: {wa}"
        )
        extra_tags = ["#SaludNatural", "#BeneficiosDelAjonjoli", "#Nutricion", "#Bienestar"]

    if format_kind == "carousel":
        hook = f"👉 Desliza para ver todo: {title}"
    elif format_kind == "video":
        hook = f"🎥 {title}"

    tags = list(dict.fromkeys((social.get("base_hashtags") or []) + extra_tags))[:10]
    return f"{hook}\n\n{body}\n\n{' '.join(tags)}"


# ---------------------------------------------------------------------------
# Renderizado HTML -> JPG con Playwright (4:5 Feed y Carrusel)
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


def build_feed_card_html(item: dict[str, Any], pillar: str, photo_path: Path) -> str:
    meta = PILLAR_META[pillar]
    logo_path = ASSETS_DIR / "brand" / "logo-el-grano-de-oro.png"
    logo_uri = _img_to_data_uri(logo_path) if logo_path.exists() else ""
    photo_uri = _img_to_data_uri(photo_path)
    title = html.escape(item["name"])
    summary = html.escape((item.get("short_description") or "")[:190])
    cat_label = html.escape((item.get("categories") or [pillar.title()])[0].upper())
    wa = html.escape(get_brand().get("whatsapp_display", "+58 412-489-8245"))

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1080px; height: 1350px; overflow: hidden;
    font-family: 'DejaVu Sans', 'Liberation Sans', sans-serif;
    background: {meta['bg_dark']}; color: #FAF6EE; position: relative;
  }}
  .photo-wrap {{
    position: absolute; top: 0; left: 0; width: 1080px; height: 830px; overflow: hidden;
  }}
  .photo-wrap img {{
    width: 100%; height: 100%; object-fit: cover; object-position: center;
  }}
  .photo-overlay {{
    position: absolute; inset: 0;
    background: linear-gradient(180deg, rgba(20,14,10,0.45) 0%, rgba(20,14,10,0.05) 35%, rgba(27,20,14,0.88) 88%, {meta['bg_dark']} 100%);
  }}
  .topbar {{
    position: absolute; top: 44px; left: 54px; right: 54px;
    display: flex; justify-content: space-between; align-items: center; z-index: 3;
  }}
  .brand-pill {{
    display: flex; align-items: center; gap: 16px;
    background: rgba(27,20,14,0.78); border: 1.5px solid rgba(200,155,60,0.55);
    padding: 12px 22px; border-radius: 999px;
  }}
  .brand-pill img {{ width: 46px; height: 46px; border-radius: 50%; object-fit: cover; }}
  .brand-pill span {{ font-size: 22px; font-weight: 700; letter-spacing: 0.6px; color: #FAF6EE; }}
  .badge {{
    background: {meta['accent']}; color: #1B140E;
    font-size: 20px; font-weight: 800; letter-spacing: 1.5px;
    padding: 12px 24px; border-radius: 999px; text-transform: uppercase;
  }}
  .content {{
    position: absolute; left: 56px; right: 56px; bottom: 52px; z-index: 3;
    background: rgba(30,22,16,0.92); border: 1.5px solid rgba(200,155,60,0.35);
    border-radius: 32px; padding: 42px 46px;
    box-shadow: 0 24px 60px rgba(0,0,0,0.45);
  }}
  .eyebrow {{
    font-size: 19px; font-weight: 700; letter-spacing: 2.2px;
    color: {meta['accent']}; margin-bottom: 16px; text-transform: uppercase;
  }}
  h1 {{
    font-family: Georgia, 'DejaVu Serif', serif;
    font-size: 50px; line-height: 1.12; font-weight: 700;
    color: #FFFDF8; margin-bottom: 20px;
  }}
  .summary {{
    font-size: 25px; line-height: 1.45; color: #E5DAC9; margin-bottom: 30px;
  }}
  .footer {{
    display: flex; justify-content: space-between; align-items: center;
    padding-top: 22px; border-top: 1px solid rgba(250,246,238,0.16);
    font-size: 21px; color: #F2E6D0;
  }}
  .footer strong {{ color: {meta['accent']}; }}
</style>
</head>
<body>
  <div class="photo-wrap">
    <img src="{photo_uri}" alt="{title}" />
    <div class="photo-overlay"></div>
  </div>
  <div class="topbar">
    <div class="brand-pill">
      {f'<img src="{logo_uri}" alt="Logo" />' if logo_uri else ''}
      <span>El Grano de Oro</span>
    </div>
    <div class="badge">{cat_label}</div>
  </div>
  <div class="content">
    <div class="eyebrow">{meta['eyebrow']}</div>
    <h1>{title}</h1>
    <p class="summary">{summary}</p>
    <div class="footer">
      <span><strong>@elgranodeoro_ve</strong> · {meta['cta_label']}</span>
      <span>WhatsApp {wa}</span>
    </div>
  </div>
</body>
</html>"""


def build_story_card_html(item: dict[str, Any], pillar: str, photo_path: Path) -> str:
    """Diseña una Historia vertical 9:16 (1080x1920) respetando las zonas seguras de Instagram Stories."""
    meta = PILLAR_META[pillar]
    logo_path = ASSETS_DIR / "brand" / "logo-el-grano-de-oro.png"
    logo_uri = _img_to_data_uri(logo_path) if logo_path.exists() else ""
    photo_uri = _img_to_data_uri(photo_path)
    title = html.escape(item["name"])
    summary = html.escape((item.get("short_description") or "")[:175])
    cat_label = html.escape((item.get("categories") or [pillar.title()])[0].upper())
    wa = html.escape(get_brand().get("whatsapp_display", "+58 412-489-8245"))

    if pillar == "catalog":
        story_cta = "📲 Pídelo hoy por WhatsApp"
    elif pillar == "recetas":
        story_cta = "🥣 Receta completa en nuestro blog"
    else:
        story_cta = "🌿 Lee la guía completa en el blog"

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1080px; height: 1920px; overflow: hidden;
    font-family: 'DejaVu Sans', 'Liberation Sans', sans-serif;
    background: {meta['bg_dark']}; color: #FAF6EE; position: relative;
  }}
  .photo-wrap {{
    position: absolute; inset: 0; width: 1080px; height: 1920px; overflow: hidden;
  }}
  .photo-wrap img {{
    width: 100%; height: 100%; object-fit: cover; object-position: center;
    filter: brightness(0.84);
  }}
  .photo-overlay {{
    position: absolute; inset: 0;
    background: linear-gradient(180deg, rgba(20,14,10,0.72) 0%, rgba(20,14,10,0.12) 28%, rgba(20,14,10,0.22) 52%, rgba(20,14,10,0.92) 78%, {meta['bg_dark']} 100%);
  }}
  .topbar {{
    position: absolute; top: 185px; left: 60px; right: 60px;
    display: flex; justify-content: space-between; align-items: center; z-index: 3;
  }}
  .brand-pill {{
    display: flex; align-items: center; gap: 16px;
    background: rgba(27,20,14,0.82); border: 1.5px solid rgba(200,155,60,0.65);
    padding: 14px 26px; border-radius: 999px;
  }}
  .brand-pill img {{ width: 52px; height: 52px; border-radius: 50%; object-fit: cover; }}
  .brand-pill span {{ font-size: 25px; font-weight: 700; color: #FAF6EE; }}
  .badge {{
    background: {meta['accent']}; color: #1B140E;
    font-size: 21px; font-weight: 800; letter-spacing: 1.5px;
    padding: 14px 26px; border-radius: 999px; text-transform: uppercase;
  }}
  .card {{
    position: absolute; left: 58px; right: 58px; bottom: 230px; z-index: 3;
    background: rgba(27,20,14,0.90); border: 2px solid rgba(200,155,60,0.48);
    border-radius: 38px; padding: 50px 48px;
    box-shadow: 0 28px 64px rgba(0,0,0,0.55);
  }}
  .eyebrow {{
    font-size: 21px; font-weight: 800; letter-spacing: 2.2px;
    color: {meta['accent']}; margin-bottom: 18px; text-transform: uppercase;
  }}
  h1 {{
    font-family: Georgia, 'DejaVu Serif', serif;
    font-size: 56px; line-height: 1.12; font-weight: 700;
    color: #FFFDF8; margin-bottom: 24px;
  }}
  .summary {{
    font-size: 28px; line-height: 1.48; color: #E9DEC9; margin-bottom: 36px;
  }}
  .cta-bar {{
    background: {meta['accent']}; color: #1B140E;
    font-size: 26px; font-weight: 800; text-align: center;
    padding: 22px 28px; border-radius: 999px; margin-bottom: 22px;
  }}
  .meta-foot {{
    display: flex; justify-content: space-between; align-items: center;
    font-size: 22px; color: #D8CBB5;
  }}
</style>
</head>
<body>
  <div class="photo-wrap">
    <img src="{photo_uri}" alt="{title}" />
    <div class="photo-overlay"></div>
  </div>
  <div class="topbar">
    <div class="brand-pill">
      {f'<img src="{logo_uri}" alt="Logo" />' if logo_uri else ''}
      <span>El Grano de Oro</span>
    </div>
    <div class="badge">{cat_label}</div>
  </div>
  <div class="card">
    <div class="eyebrow">{meta['eyebrow']}</div>
    <h1>{title}</h1>
    <p class="summary">{summary}</p>
    <div class="cta-bar">{story_cta}</div>
    <div class="meta-foot">
      <span>@elgranodeoro_ve · granodeoro-menu.cloud.run</span>
      <span>{wa}</span>
    </div>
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

    # Renderizar portada vertical 1080x1920 con Playwright
    frame_jpg = tmp_dir / "reel_frame.jpg"
    meta = PILLAR_META[pillar]
    logo_path = ASSETS_DIR / "brand" / "logo-el-grano-de-oro.png"
    logo_uri = _img_to_data_uri(logo_path) if logo_path.exists() else ""
    photo_uri = _img_to_data_uri(photo_path)
    reel_html = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="UTF-8" /><style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1080px; height: 1920px; background: {meta['bg_dark']}; color: #FAF6EE;
    font-family: 'DejaVu Sans', sans-serif; position: relative; overflow: hidden;
  }}
  .bg {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; filter: brightness(0.72); }}
  .grad {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(20,14,10,0.65) 0%, rgba(20,14,10,0.15) 40%, rgba(20,14,10,0.92) 85%, #140E0A 100%); }}
  .top {{ position: absolute; top: 90px; left: 64px; right: 64px; display: flex; justify-content: space-between; align-items: center; }}
  .brand {{ display: flex; align-items: center; gap: 18px; background: rgba(27,20,14,0.82); padding: 14px 26px; border-radius: 999px; border: 1.5px solid {meta['accent']}; }}
  .brand img {{ width: 52px; height: 52px; border-radius: 50%; }}
  .brand span {{ font-size: 26px; font-weight: 700; }}
  .box {{ position: absolute; left: 64px; right: 64px; bottom: 160px; background: rgba(27,20,14,0.88); border: 2px solid rgba(200,155,60,0.45); border-radius: 36px; padding: 52px; }}
  .eyebrow {{ font-size: 22px; letter-spacing: 2px; color: {meta['accent']}; font-weight: 800; margin-bottom: 18px; }}
  h1 {{ font-family: Georgia, serif; font-size: 56px; line-height: 1.15; margin-bottom: 24px; }}
  p {{ font-size: 28px; line-height: 1.45; color: #E8DEC9; margin-bottom: 28px; }}
  .cta {{ font-size: 24px; font-weight: 700; color: {meta['accent']}; }}
</style></head><body>
  <img class="bg" src="{photo_uri}" />
  <div class="grad"></div>
  <div class="top"><div class="brand">{f'<img src="{logo_uri}" />' if logo_uri else ''}<span>El Grano de Oro</span></div></div>
  <div class="box">
    <div class="eyebrow">{meta['eyebrow']}</div>
    <h1>{html.escape(item['name'])}</h1>
    <p>{html.escape((item.get('short_description') or '')[:180])}</p>
    <div class="cta">📲 WhatsApp +58 412-489-8245 · @elgranodeoro_ve</div>
  </div>
</body></html>"""
    render_html_to_jpg([{"html": reel_html, "out_path": frame_jpg, "width": 1080, "height": 1920}])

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
    render_html_to_jpg([
        {"html": build_feed_card_html(item, pillar, photo_path), "out_path": flyer_jpg, "width": 1080, "height": 1350},
        {"html": build_story_card_html(item, pillar, photo_path), "out_path": story_jpg, "width": 1080, "height": 1920},
    ])
    caption = build_instagram_caption(item, pillar, format_kind="feed")
    (out_dir / f"feed_{pillar}_{item['slug'][:35]}_caption.txt").write_text(caption, encoding="utf-8")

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

    pub = publish_instagram_feed(flyer_jpg, caption)
    result["publish"] = pub
    try:
        result["publish_story"] = publish_instagram_story(story_jpg)
    except Exception as exc:
        result["publish_story_error"] = str(exc)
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
    jobs = []
    for i, shtml in enumerate(slides_html, start=1):
        sp = out_dir / f"slide_{i:02d}.jpg"
        slide_paths.append(sp)
        jobs.append({"html": shtml, "out_path": sp, "width": 1080, "height": 1350})
    render_html_to_jpg(jobs)

    caption = build_instagram_caption(item, pillar, format_kind="carousel")
    (out_dir / "caption.txt").write_text(caption, encoding="utf-8")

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

    result["publish"] = publish_instagram_carousel(slide_paths, caption)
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
    caption = build_instagram_caption(item, pillar, format_kind="video")
    (out_mp4.with_suffix(".txt")).write_text(caption, encoding="utf-8")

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

    result["publish"] = publish_instagram_reel(out_mp4, caption)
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
