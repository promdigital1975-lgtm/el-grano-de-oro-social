#!/usr/bin/env python3
"""
Motor Profesional de Carruseles (6 a 8 láminas 4:5 — 1080x1350) para Betel Colores.
Programado automáticamente los Martes, Jueves y Domingos (6:30 PM VET) en Instagram y Facebook.

Características:
  - Analiza ficha real y paleta oficial de colores del producto en betelcolores.com/shop/.
  - Si el producto tiene paleta oficial de colores:
      * Aplica los primeros 6 colores reales de la paleta en 6 ambientes digitales distintos
        (armonización tonal + ficha oficial del color con código HEX y muestra visual).
      * Genera una Lámina 7 dedicada a presentar TODOS los colores disponibles de la paleta.
      * Cierra en Lámina 8 con nuestra Influencer Virtual + Oferta Web + WhatsApp Asesoría GRATIS.
  - Recorte perfecto sin fondo blanco ni huecos en asas metálicas (cutout_helper.py).
  - Logotipo Bet-el Colores con contorno blanco externo nítido de 5 px arriba a la izquierda.
  - Tipografías grandes de alto contraste con sombra sutil en textos blancos para máxima legibilidad móvil.
"""

import base64
import html
import json
import re
from pathlib import Path

from PIL import Image, ImageEnhance
from playwright.sync_api import sync_playwright

from copywriter import BRAND, category_hashtags, get_season_theme, pick_short_benefits, pick_usage_steps, whatsapp_link
from cutout_helper import remove_white_bg
from sync_catalog import fetch_bytes

from brand_config import brand_asset_path

BASE_DIR = Path(__file__).resolve().parent
ENV_DIR = BASE_DIR / "assets" / "environments"
LOGO_BORDER_PNG = brand_asset_path("logo_white_border", "assets/brand/logo-betel-white-border.png")
AVATAR_JPG = brand_asset_path("avatar_default", "assets/avatar/avatar_betel_1.jpg")

# Registro de paletas oficiales verificadas en betelcolores.com/shop/
OFFICIAL_PALETTES = {
    "satinado-premium": {
        "total_colors": 15,
        "families": "Blancos y Cremas • Beiges y Arenas • Greiges • Grises • Tonos Modernos",
        "colors": [
            {"code": "BS-01", "name": "Nube de Algodón", "hex": "#F2EEE6", "family": "Blancos y Cremas"},
            {"code": "BS-02", "name": "Marfil Sereno", "hex": "#ECE5D7", "family": "Blancos y Cremas"},
            {"code": "BS-03", "name": "Lino Crudo", "hex": "#E5DBCA", "family": "Blancos y Cremas"},
            {"code": "BS-04", "name": "Arena de Choroní", "hex": "#DDCDBB", "family": "Beiges y Arenas"},
            {"code": "BS-05", "name": "Avena Tostada", "hex": "#D3C4AB", "family": "Beiges y Arenas"},
            {"code": "BS-06", "name": "Duna Suave", "hex": "#C8B89F", "family": "Beiges y Arenas"},
            {"code": "BS-07", "name": "Brisa Greige", "hex": "#D7D1C5", "family": "Greiges"},
            {"code": "BS-08", "name": "Piedra de Río", "hex": "#C5BDBD", "family": "Greiges"},
            {"code": "BS-09", "name": "Hongo Silvestre", "hex": "#B5AD9D", "family": "Greiges"},
            {"code": "BS-10", "name": "Niebla Andina", "hex": "#DADBD7", "family": "Grises"},
            {"code": "BS-11", "name": "Perla Cálida", "hex": "#C8C6C0", "family": "Grises"},
            {"code": "BS-12", "name": "Azul Neblina", "hex": "#BCC4C7", "family": "Grises"},
            {"code": "BS-13", "name": "Eucalipto Suave", "hex": "#C1C8B7", "family": "Tonos Modernos"},
            {"code": "BS-14", "name": "Arcilla Clara", "hex": "#D9C2B1", "family": "Tonos Modernos"},
            {"code": "BS-15", "name": "Taupe Sereno", "hex": "#B9ABA1", "family": "Tonos Modernos"},
        ],
    }
}


def _b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def _hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def _harmonize_env_to_color(env_path: Path, hex_color: str | None, out_path: Path, strength: float = 0.22) -> Path:
    """Armoniza sutilmente la temperatura/tono ambiental de la fotografía al color real de la paleta."""
    img = Image.open(env_path).convert("RGB")
    if hex_color:
        rgb = _hex_to_rgb(hex_color)
        tint = Image.new("RGB", img.size, rgb)
        img = Image.blend(img, tint, strength)
        img = ImageEnhance.Contrast(img).enhance(1.06)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "JPEG", quality=92)
    return out_path


def _extract_palette_from_image(pal_img_path: Path, max_colors: int = 6) -> list[dict]:
    """Extractor automático de tonos predominantes si el producto tiene una paleta sin registro manual."""
    img = Image.open(pal_img_path).convert("RGB").resize((160, 160))
    quant = img.quantize(colors=24, method=Image.Quantize.MEDIANCUT).convert("RGB")
    counts = quant.getcolors(256) or []
    counts.sort(reverse=True)
    swatches = []
    for _, (r, g, b) in counts:
        # Omitir blanco puro de fondo y negro puro de texto
        if (r > 246 and g > 246 and b > 246) or (r < 32 and g < 32 and b < 32):
            continue
        hex_c = f"#{r:02X}{g:02X}{b:02X}"
        # Evitar tonos casi idénticos
        if any(sum(abs(a - b_) for a, b_ in zip((r, g, b), _hex_to_rgb(s["hex"]))) < 32 for s in swatches):
            continue
        swatches.append({"code": f"TONO 0{len(swatches)+1}", "name": f"Tono Oficial {len(swatches)+1}", "hex": hex_c, "family": "Paleta Oficial"})
        if len(swatches) >= max_colors:
            break
    return swatches


def detect_product_palette(product: dict) -> dict | None:
    """Detecta y descarga la paleta oficial de colores publicada junto al producto (si existe)."""
    pal_url = None
    for u in product.get("image_urls", []):
        fname = u.rsplit("/", 1)[-1].lower()
        if any(k in fname for k in ("colores", "paleta", "carta")):
            pal_url = u
            break
    if not pal_url:
        return None

    pal_path = BASE_DIR / "assets" / "products" / f"{product['id']}_{product['slug']}_palette.jpg"
    pal_path.parent.mkdir(parents=True, exist_ok=True)
    if not pal_path.exists():
        try:
            pal_path.write_bytes(fetch_bytes(pal_url))
        except Exception:
            return None

    if product["slug"] in OFFICIAL_PALETTES:
        reg = OFFICIAL_PALETTES[product["slug"]]
        return {
            "image_path": pal_path,
            "total_colors": reg["total_colors"],
            "families": reg["families"],
            "colors": reg["colors"],
        }

    auto_colors = _extract_palette_from_image(pal_path, max_colors=6)
    if not auto_colors:
        return None
    return {
        "image_path": pal_path,
        "total_colors": len(auto_colors),
        "families": "Tonos Oficiales Betel Colores",
        "colors": auto_colors,
    }


def _strip_emoji_prefix(text: str) -> str:
    return re.sub(r"^[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f\s]+", "", text).strip()


def analyze_product_situations(product: dict) -> dict:
    """Devuelve 6 ambientes digitales distintos y ficha técnica real para el producto."""
    cats = " ".join(product.get("categories", [])).lower() + " " + product["name"].lower() + " " + (product.get("summary") or "").lower()
    benefits = [_strip_emoji_prefix(b) for b in pick_short_benefits(product, 6)]
    app_lines = product.get("application") or []
    yield_lines = product.get("yield") or []

    specs = []
    for key in ("rendimiento", "m²", "repintado", "curado", "dilución", "dilucion", "secado"):
        for line in yield_lines + app_lines:
            clean = re.sub(r"\s+", " ", line).strip()
            if key in clean.lower() and clean not in specs:
                specs.append(clean)
                if len(specs) >= 3:
                    break
        if len(specs) >= 3:
            break
    if len(specs) < 3:
        for line in app_lines + yield_lines:
            clean = re.sub(r"\s+", " ", line).strip()
            if clean and clean not in specs:
                specs.append(clean)
            if len(specs) >= 3:
                break
    while len(specs) < 3:
        specs.append("Asesoría técnica 100% gratis para calcular los galones exactos.")

    if any(k in cats for k in ("impermeabiliz", "betelflex", "gotera", "techo", "placa", "morteroflex", "antihumedad", "implastic")):
        return {
            "theme_accent": "#0284C7",
            "hero_env": ENV_DIR / "terrace_roof.jpg",
            "hero_title": "PROTECCIÓN TOTAL CONTRA LLUVIA Y HUMEDAD",
            "hero_sub": "Desliza y descubre 6 ambientes donde blindar tu hogar",
            "situations": [
                {"env": ENV_DIR / "terrace_roof.jpg", "kicker": "AMBIENTE 02 • TECHOS Y TERRAZAS", "title": "Blindaje continuo en losas y azoteas", "desc": benefits[0], "tag": "Impermeable • Alta Elasticidad", "align": "right"},
                {"env": ENV_DIR / "facade_modern.jpg", "kicker": "AMBIENTE 03 • FACHADAS EXTERIORES", "title": "Escudo frente al sol y la lluvia", "desc": benefits[1] if len(benefits) > 1 else benefits[0], "tag": "Máxima Intemperie", "align": "left"},
                {"env": ENV_DIR / "living_modern.jpg", "kicker": "AMBIENTE 04 • PAREDES INTERIORES", "title": "Adiós manchas y humedad en casa", "desc": benefits[2] if len(benefits) > 2 else benefits[0], "tag": "Hogar Seco y Protegido", "align": "right"},
            ],
            "env_5": ENV_DIR / "dining_hallway.jpg",
            "env_6": ENV_DIR / "wood_interior.jpg",
            "specs": specs[:3],
        }

    if any(k in cats for k in ("esmalte", "herreria", "alquídic", "anticorrosivo", "metal")):
        return {
            "theme_accent": "#1D4ED8",
            "hero_env": ENV_DIR / "facade_modern.jpg",
            "hero_title": "BRILLO PROFESIONAL Y MÁXIMA PROTECCIÓN",
            "hero_sub": "Desliza y mira dónde aplicarlo en metal, madera y exteriores",
            "situations": [
                {"env": ENV_DIR / "facade_modern.jpg", "kicker": "AMBIENTE 02 • REJAS Y PORTONES", "title": "Resistencia superior a la intemperie", "desc": benefits[0], "tag": "Metal y Herrería", "align": "right"},
                {"env": ENV_DIR / "metal_gate.jpg", "kicker": "AMBIENTE 03 • PUERTAS Y VENTANAS", "title": "Película brillante, uniforme y lavable", "desc": benefits[1] if len(benefits) > 1 else benefits[0], "tag": "Interior y Exterior", "align": "left"},
                {"env": ENV_DIR / "wood_interior.jpg", "kicker": "AMBIENTE 04 • MUEBLES Y MADERA", "title": "Acabado de alto desempeño y secado rápido", "desc": benefits[2] if len(benefits) > 2 else benefits[0], "tag": "Secado Rápido", "align": "right"},
            ],
            "env_5": ENV_DIR / "dining_hallway.jpg",
            "env_6": ENV_DIR / "living_modern.jpg",
            "specs": specs[:3],
        }

    # Pinturas arquitectónicas / acabados interiores (Satinado Premium, Caucho, Acrovinílica, Estuco, etc.)
    return {
        "theme_accent": "#D97706",
        "hero_env": ENV_DIR / "living_modern.jpg",
        "hero_title": "ACABADO DE REVISTA EN CADA ESPACIO",
        "hero_sub": "Desliza y conoce sus tonos reales en 6 ambientes de hogar",
        "situations": [
            {"env": ENV_DIR / "dining_hallway.jpg", "kicker": "AMBIENTE 02 • SALAS Y ÁREAS SOCIALES", "title": "Brillo sutil que multiplica la luz natural", "desc": benefits[0], "tag": "Alto Cubrimiento • Parejo", "align": "right"},
            {"env": ENV_DIR / "bedroom_luxury.jpg", "kicker": "AMBIENTE 03 • DORMITORIOS ELEGANTES", "title": "Acabado sedoso con protección antihongos", "desc": benefits[5] if len(benefits) > 5 else (benefits[1] if len(benefits) > 1 else benefits[0]), "tag": "Protección Antihongos", "align": "left"},
            {"env": ENV_DIR / "kitchen_clean.jpg", "kicker": "AMBIENTE 04 • COMEDORES Y PASILLOS", "title": "Superficie lavable para la vida diaria", "desc": benefits[3] if len(benefits) > 3 else (benefits[2] if len(benefits) > 2 else benefits[0]), "tag": "Fácil Limpieza • Base Agua", "align": "right"},
        ],
        "env_5": ENV_DIR / "wood_interior.jpg",
        "env_6": ENV_DIR / "metal_gate.jpg",
        "specs": specs[:3],
    }


def _common_css(accent: str) -> str:
    return f"""
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@600;700;800;900&display=swap');
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 1080px; height: 1350px; overflow: hidden; position: relative;
      font-family: 'Inter', 'DejaVu Sans', sans-serif;
      background: #0F172A; -webkit-font-smoothing: antialiased;
    }}
    .bg {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
    .top-bar {{
      position: absolute; top: 40px; left: 46px; right: 46px; z-index: 25;
      display: flex; align-items: center; justify-content: space-between;
    }}
    .logo {{ height: 96px; width: auto; object-fit: contain; }}
    .top-right {{ display: flex; align-items: center; gap: 14px; }}
    .counter {{
      background: rgba(15,23,42,0.84); color: #FFFFFF;
      border: 2px solid rgba(255,255,255,0.34);
      font-size: 22px; font-weight: 800; letter-spacing: 1.5px;
      padding: 11px 22px; border-radius: 999px;
      text-shadow: 0 2px 6px rgba(0,0,0,0.65);
      backdrop-filter: blur(8px);
    }}
    .color-chip {{
      display: inline-flex; align-items: center; gap: 12px;
      background: rgba(15,23,42,0.86); color: #FFFFFF;
      border: 2px solid rgba(255,255,255,0.35);
      padding: 10px 20px 10px 12px; border-radius: 999px;
      backdrop-filter: blur(10px);
      box-shadow: 0 8px 22px rgba(0,0,0,0.38);
    }}
    .swatch-dot {{
      width: 34px; height: 34px; border-radius: 50%;
      border: 3px solid #FFFFFF; flex-shrink: 0;
      box-shadow: 0 2px 8px rgba(0,0,0,0.4);
    }}
    .color-meta {{ display: flex; flex-direction: column; line-height: 1.15; }}
    .color-code {{ font-size: 14px; font-weight: 800; color: #FDE047; letter-spacing: 1px; text-transform: uppercase; }}
    .color-name {{ font-size: 20px; font-weight: 900; color: #FFFFFF; text-shadow: 0 2px 6px rgba(0,0,0,0.7); }}
    .swipe {{
      position: absolute; bottom: 28px; right: 46px; z-index: 25;
      background: rgba(15,23,42,0.88); color: #FDE047;
      border: 2px solid rgba(253,224,71,0.58);
      font-size: 21px; font-weight: 900; letter-spacing: 1.5px;
      padding: 11px 24px; border-radius: 999px;
      text-shadow: 0 2px 6px rgba(0,0,0,0.75);
    }}
    .dots {{
      position: absolute; bottom: 40px; left: 46px; z-index: 25;
      display: flex; gap: 9px; align-items: center;
    }}
    .dot {{ width: 11px; height: 11px; border-radius: 999px; background: rgba(255,255,255,0.42); }}
    .dot.active {{ width: 34px; background: #FDE047; }}
    .prod-shadow {{
      position: absolute; border-radius: 50%;
      background: radial-gradient(ellipse at center, rgba(10,12,18,0.76) 0%, rgba(10,12,18,0) 72%);
      z-index: 9;
    }}
    .t-white {{
      color: #FFFFFF;
      text-shadow: 0 3px 14px rgba(0,0,0,0.78);
    }}
    .t-yellow {{
      color: #FDE047;
      text-shadow: 0 3px 12px rgba(0,0,0,0.92);
    }}
    """


def _dots_html(active_idx: int, total: int) -> str:
    return "".join(
        f'<div class="dot{" active" if i == active_idx else ""}"></div>'
        for i in range(1, total + 1)
    )


def _color_chip_html(col: dict | None) -> str:
    if not col:
        return ""
    return (
        f'<div class="color-chip">'
        f'<div class="swatch-dot" style="background:{html.escape(col["hex"])};"></div>'
        f'<div class="color-meta">'
        f'<span class="color-code">{html.escape(col["code"])} • {html.escape(col["hex"])}</span>'
        f'<span class="color-name">{html.escape(col["name"])}</span>'
        f'</div></div>'
    )


def build_carousel_package(product: dict, out_dir: Path, cover_polarity: str = "dark") -> dict:
    """
    Genera un carrusel profesional 4:5 (1080x1350 JPEG) alineado al efecto ajedrez (dark/light) y temporada:
      - Si el producto tiene paleta oficial de colores: 8 láminas (6 ambientes con los 6 primeros colores +
        Lámina 7 dedicada a la paleta completa + Lámina 8 de conversión con Influencer Virtual).
      - Si el producto no tiene paleta de colores: 6 láminas (Portada CGI de alto impacto + 3 ambientes + Guía/Ficha + Cierre).
    """
    from design_renderer import BRAND_RIF, _hero_keyword, _inject_layers, _seasonal_layer
    from rotation_manager import preferred_cgi_scenes_for_product

    out_dir.mkdir(parents=True, exist_ok=True)
    season = get_season_theme()
    season_id = season.get("id", "navidad")
    plan = analyze_product_situations(product)
    palette = detect_product_palette(product)
    steps = pick_usage_steps(product)
    accent = plan["theme_accent"]
    is_light_cover = (cover_polarity or "dark").lower() == "light"

    # Recortes limpios (sin fondo blanco, sin huecos en asas metálicas, sin reflejo inferior)
    if product.get("local_images"):
        raw_p = Path(product["local_images"][0])
        if raw_p.is_absolute() and not raw_p.exists():
            src_img = BASE_DIR / "assets" / "products" / raw_p.name
        else:
            src_img = raw_p if raw_p.is_absolute() else (BASE_DIR / raw_p)
    else:
        src_img = BASE_DIR / "assets" / "products" / f"{product['id']}.jpg"
    if not src_img.exists() and product.get("image_urls"):
        src_img.parent.mkdir(parents=True, exist_ok=True)
        src_img.write_bytes(fetch_bytes(product["image_urls"][0]))
    main_cut = BASE_DIR / "assets" / "cutouts" / f"{product['id']}_{product['slug']}.png"
    clean_main = main_cut if main_cut.exists() else remove_white_bg(src_img, main_cut)

    clean_alt = clean_main
    if len(product.get("image_urls", [])) > 1 and not any(k in product["image_urls"][1].lower() for k in ("colores", "paleta")):
        alt_src = BASE_DIR / "assets" / "products" / f"{product['id']}_{product['slug']}_alt.jpg"
        alt_cut = BASE_DIR / "assets" / "cutouts" / f"{product['id']}_{product['slug']}_alt.png"
        try:
            if alt_cut.exists():
                clean_alt = alt_cut
            else:
                if not alt_src.exists():
                    alt_src.parent.mkdir(parents=True, exist_ok=True)
                    alt_src.write_bytes(fetch_bytes(product["image_urls"][1]))
                clean_alt = remove_white_bg(alt_src, alt_cut)
        except Exception:
            clean_alt = clean_main

    has_palette = palette is not None and len(palette.get("colors", [])) > 0
    pal_colors = (palette["colors"][:6] if has_palette else [])
    while has_palette and len(pal_colors) < 6:
        pal_colors.append(pal_colors[len(pal_colors) % len(palette["colors"])])

    total_slides = 8 if has_palette else 6
    logo_b64 = _b64(LOGO_BORDER_PNG)
    logo_light_path = BASE_DIR / "assets" / "brand" / "logo-betel-transparent.png"
    logo_s1_b64 = _b64(logo_light_path if (is_light_cover and logo_light_path.exists()) else LOGO_BORDER_PNG)
    prod_main_b64 = _b64(clean_main)
    prod_alt_b64 = _b64(clean_alt)
    avatar_b64 = _b64(AVATAR_JPG)
    css = _common_css(accent)
    pname = html.escape(product["name"].upper())
    cat_name = html.escape((product.get("categories") or ["Soluciones Betel"])[0].upper())
    keyword = html.escape(_hero_keyword(product["name"]))

    slides_html = []

    # --- SLIDE 1: PORTADA CGI DE ALTO IMPACTO (ALINEADA AL EFECTO AJEDREZ DARK/LIGHT) ---
    c1 = pal_colors[0] if has_palette else None
    cgi_candidates = preferred_cgi_scenes_for_product(product, "light" if is_light_cover else "dark", season_id=season_id)
    cgi_cover_path = BASE_DIR / "assets" / cgi_candidates[0]
    if not has_palette and cgi_cover_path.exists():
        s1_bg = _b64(cgi_cover_path)
    else:
        env1 = _harmonize_env_to_color(plan["hero_env"], c1["hex"] if c1 else None, out_dir / "_env1.jpg", strength=0.18)
        s1_bg = _b64(env1)

    s1_grad = (
        "linear-gradient(180deg, rgba(255,255,255,0.84) 0%, rgba(255,255,255,0.52) 38%, rgba(255,255,255,0.88) 72%, rgba(255,255,255,0.97) 100%)"
        if is_light_cover
        else "linear-gradient(180deg, rgba(10,16,28,0.68) 0%, rgba(10,16,28,0.22) 34%, rgba(10,16,28,0.86) 72%, rgba(10,16,28,0.97) 100%)"
    )
    s1_title_cls = "color: #0F172A; text-shadow: 0 4px 16px rgba(255,255,255,0.8);" if is_light_cover else "color: #FFFFFF; text-shadow: 0 6px 20px rgba(0,0,0,0.9);"
    s1_prod_cls = "color: #C81E1E;" if is_light_cover else "color: #FDE047; text-shadow: 0 3px 12px rgba(0,0,0,0.85);"
    s1_sub_cls = "color: #334155;" if is_light_cover else "color: #F1F5F9; text-shadow: 0 3px 10px rgba(0,0,0,0.82);"
    s1_giant_color = "rgba(15,23,42,0.10)" if is_light_cover else "rgba(255,208,0,0.18)"
    s1_rif_color = "rgba(15,23,42,0.82)" if is_light_cover else "rgba(255,255,255,0.88)"

    seas_css, seas_html = _seasonal_layer(season_id, is_light=is_light_cover)
    slide1_raw = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}
    @import url('https://fonts.googleapis.com/css2?family=Anton&display=swap');
    .grad {{ position: absolute; inset: 0; background: {s1_grad}; }}
    .giant-kw {{
      position: absolute; top: 180px; left: 28px; right: 28px; z-index: 4; text-align: center;
      font-family: 'Anton', 'Inter', sans-serif; font-size: 168px; line-height: 0.92;
      letter-spacing: 3px; color: {s1_giant_color}; pointer-events: none;
    }}
    .rif-tag {{
      position: absolute; top: 22px; left: 44px; z-index: 22; font-size: 17px; font-weight: 800;
      letter-spacing: 1.2px; color: {s1_rif_color};
    }}
    .top-bar {{ top: 52px; }}
    .hero-card {{
      position: absolute; bottom: 108px; left: 46px; width: 605px; z-index: 15;
      display: flex; flex-direction: column; gap: 15px;
    }}
    .season-pill {{
      align-self: flex-start;
      background: #B91C1C; color: #FFFFFF;
      border: 2px solid #FDE047;
      font-size: 19px; font-weight: 900; letter-spacing: 0.8px;
      padding: 10px 20px; border-radius: 999px;
      white-space: nowrap;
      box-shadow: 0 10px 24px rgba(0,0,0,0.35);
    }}
    .prod-name {{
      font-size: 32px; font-weight: 900; letter-spacing: 0.3px; line-height: 1.12; {s1_prod_cls}
    }}
    .h1 {{
      font-size: 56px; font-weight: 900; line-height: 1.04; letter-spacing: -1.2px; {s1_title_cls}
    }}
    .sub {{
      font-size: 25px; font-weight: 700; line-height: 1.3; {s1_sub_cls}
    }}
    .prod-hero {{
      position: absolute; bottom: 112px; right: 28px; height: 520px; width: auto; z-index: 14;
      filter: drop-shadow(0 28px 36px rgba(0,0,0,0.58));
    }}
    </style></head><body>
      <img class="bg" src="data:image/jpeg;base64,{s1_bg}">
      <div class="grad"></div>
      <div class="giant-kw">{keyword}</div>
      <div class="rif-tag">{BRAND_RIF}</div>
      <div class="top-bar">
        <img class="logo" src="data:image/png;base64,{logo_s1_b64}">
        <div class="top-right">
          {_color_chip_html(c1)}
          <div class="counter">01 / 0{total_slides}</div>
        </div>
      </div>
      <div class="hero-card">
        <div class="season-pill">{html.escape(season['badge'])}</div>
        <div class="prod-name">{pname} • {cat_name}</div>
        <div class="h1">{html.escape(plan['hero_title'])}</div>
        <div class="sub">{html.escape(plan['hero_sub'])}</div>
      </div>
      <div class="prod-shadow" style="bottom: 94px; right: 44px; width: 390px; height: 56px;"></div>
      <img class="prod-hero" src="data:image/png;base64,{prod_main_b64}">
      <div class="dots">{_dots_html(1, total_slides)}</div>
      <div class="swipe">DESLIZA →</div>
    </body></html>"""
    slides_html.append(_inject_layers(slide1_raw, seas_css, seas_html))

    # --- SLIDES 2, 3, 4: AMBIENTES 2, 3 Y 4 (COLORES #2, #3 Y #4 DE LA PALETA) ---
    for s_idx, sit in enumerate(plan["situations"], start=2):
        c_col = pal_colors[s_idx - 1] if has_palette else None
        env_tinted = _harmonize_env_to_color(sit["env"], c_col["hex"] if c_col else None, out_dir / f"_env{s_idx}.jpg", strength=0.20)
        env_b64 = _b64(env_tinted)
        is_right = sit["align"] == "right"
        use_prod_b64 = prod_alt_b64 if s_idx in (2, 4) else prod_main_b64
        card_pos = "left: 46px;" if is_right else "right: 46px;"
        prod_pos = "right: 30px;" if is_right else "left: 30px;"
        shadow_pos = "right: 46px;" if is_right else "left: 46px;"
        border_accent = c_col["hex"] if c_col else accent
        slides_html.append(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}
        .grad {{
          position: absolute; inset: 0;
          background: linear-gradient(180deg, rgba(15,23,42,0.50) 0%, rgba(15,23,42,0.08) 34%, rgba(15,23,42,0.72) 68%, rgba(15,23,42,0.95) 100%);
        }}
        .sit-card {{
          position: absolute; bottom: 108px; {card_pos} width: 625px; z-index: 15;
          background: rgba(15,23,42,0.86);
          border: 1.5px solid rgba(255,255,255,0.28);
          border-left: 8px solid {border_accent};
          border-radius: 22px; padding: 34px 36px;
          backdrop-filter: blur(12px);
          display: flex; flex-direction: column; gap: 14px;
        }}
        .kicker {{ font-size: 21px; font-weight: 900; letter-spacing: 1.3px; text-transform: uppercase; }}
        .title {{ font-size: 44px; font-weight: 900; line-height: 1.08; letter-spacing: -0.7px; }}
        .desc {{ font-size: 25px; font-weight: 600; line-height: 1.36; color: #F1F5F9; text-shadow: 0 2px 8px rgba(0,0,0,0.75); }}
        .tag {{
          align-self: flex-start; margin-top: 6px;
          background: rgba(255,255,255,0.16); color: #FFFFFF;
          font-size: 21px; font-weight: 800; padding: 10px 20px; border-radius: 10px;
          border: 1.5px solid rgba(255,255,255,0.32);
          text-shadow: 0 2px 6px rgba(0,0,0,0.7);
        }}
        .prod-sit {{
          position: absolute; bottom: 112px; {prod_pos} height: 420px; width: auto; z-index: 16;
          filter: drop-shadow(0 24px 30px rgba(0,0,0,0.68));
        }}
        </style></head><body>
          <img class="bg" src="data:image/jpeg;base64,{env_b64}">
          <div class="grad"></div>
          <div class="top-bar">
            <img class="logo" src="data:image/png;base64,{logo_b64}">
            <div class="top-right">
              {_color_chip_html(c_col)}
              <div class="counter">0{s_idx} / 0{total_slides}</div>
            </div>
          </div>
          <div class="sit-card">
            <div class="kicker t-yellow">{html.escape(sit['kicker'])}</div>
            <div class="title t-white">{html.escape(sit['title'])}</div>
            <div class="desc">{html.escape(sit['desc'])}</div>
            <div class="tag">✓ {html.escape(sit['tag'])}</div>
          </div>
          <div class="prod-shadow" style="bottom: 96px; {shadow_pos} width: 320px; height: 48px;"></div>
          <img class="prod-sit" src="data:image/png;base64,{use_prod_b64}">
          <div class="dots">{_dots_html(s_idx, total_slides)}</div>
          <div class="swipe">DESLIZA →</div>
        </body></html>""")

    # --- SLIDE 5: AMBIENTE 5 (COLOR #5) + GUÍA PRÁCTICA EN 3 PASOS ---
    c5 = pal_colors[4] if has_palette else None
    env5 = _harmonize_env_to_color(plan["env_5"], c5["hex"] if c5 else None, out_dir / "_env5.jpg", strength=0.22)
    s5_bg = _b64(env5)
    steps_html = ""
    for st in steps:
        steps_html += f"""
        <div class="step-row">
          <div class="step-num">{html.escape(st['num'])}</div>
          <div>
            <div class="step-t t-yellow">{html.escape(st['title'])}</div>
            <div class="step-d t-white">{html.escape(st['detail'])}</div>
          </div>
        </div>"""
    specs_inline_html = ""
    if not has_palette:
        specs_inline_html = (
            '<div class="specs-box"><div class="specs-head t-yellow">📋 DATOS CLAVE DE FICHA TÉCNICA</div>'
            + "".join(f'<div class="spec-pill t-white">• {html.escape(sp[:92])}</div>' for sp in plan["specs"][:3])
            + "</div>"
        )

    slides_html.append(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}
    .grad {{
      position: absolute; inset: 0;
      background: linear-gradient(155deg, rgba(15,23,42,0.88) 0%, rgba(15,23,42,0.78) 52%, rgba(15,23,42,0.95) 100%);
    }}
    .wrap {{
      position: absolute; top: 162px; left: 46px; right: 46px; z-index: 15;
      display: flex; flex-direction: column; gap: 22px;
    }}
    .kicker {{ font-size: 22px; font-weight: 900; letter-spacing: 1.5px; text-transform: uppercase; }}
    .h2 {{ font-size: 50px; font-weight: 900; line-height: 1.06; letter-spacing: -0.9px; }}
    .step-row {{
      display: flex; gap: 22px; align-items: flex-start;
      background: rgba(15,23,42,0.76); border: 1.5px solid rgba(255,255,255,0.22);
      border-radius: 18px; padding: 24px 26px;
      backdrop-filter: blur(8px);
    }}
    .step-num {{
      min-width: 60px; height: 60px; border-radius: 14px;
      background: #B91C1C; border: 2px solid #FDE047; color: #FFFFFF;
      font-size: 26px; font-weight: 900;
      display: flex; align-items: center; justify-content: center;
      text-shadow: 0 2px 6px rgba(0,0,0,0.65);
    }}
    .step-t {{ font-size: 23px; font-weight: 900; letter-spacing: 0.5px; }}
    .step-d {{ font-size: 23px; font-weight: 600; line-height: 1.35; margin-top: 6px; }}
    .specs-box {{
      margin-top: 6px; width: 650px;
      background: rgba(15,23,42,0.84); border: 2px solid rgba(253,224,71,0.52);
      border-radius: 18px; padding: 20px 24px;
      display: flex; flex-direction: column; gap: 8px;
    }}
    .specs-head {{ font-size: 20px; font-weight: 900; letter-spacing: 1.2px; text-transform: uppercase; }}
    .spec-pill {{ font-size: 21px; font-weight: 700; line-height: 1.32; }}
    .prod-s5 {{
      position: absolute; bottom: 98px; right: 36px; height: 350px; width: auto; z-index: 16;
      filter: drop-shadow(0 22px 28px rgba(0,0,0,0.68));
    }}
    </style></head><body>
      <img class="bg" src="data:image/jpeg;base64,{s5_bg}">
      <div class="grad"></div>
      <div class="top-bar">
        <img class="logo" src="data:image/png;base64,{logo_b64}">
        <div class="top-right">
          {_color_chip_html(c5)}
          <div class="counter">05 / 0{total_slides}</div>
        </div>
      </div>
      <div class="wrap">
        <div class="kicker t-yellow">🛠️ AMBIENTE 05 • GUÍA PRÁCTICA EN CASA</div>
        <div class="h2 t-white">Aplica {pname} en 3 pasos</div>
        {steps_html}
        {specs_inline_html}
      </div>
      <img class="prod-s5" src="data:image/png;base64,{prod_main_b64}">
      <div class="dots">{_dots_html(5, total_slides)}</div>
      <div class="swipe">DESLIZA →</div>
    </body></html>""")

    # --- SI HAY PALETA DE COLORES: SLIDE 6 (AMBIENTE 6 + COLOR #6 + FICHA TÉCNICA) Y SLIDE 7 (PALETA COMPLETA) ---
    if has_palette:
        c6 = pal_colors[5]
        env6 = _harmonize_env_to_color(plan["env_6"], c6["hex"], out_dir / "_env6.jpg", strength=0.22)
        s6_bg = _b64(env6)
        spec_cards = "".join(
            f'<div class="spec-card"><div class="spec-dot">✓</div><div class="spec-txt t-white">{html.escape(sp)}</div></div>'
            for sp in plan["specs"][:3]
        )
        slides_html.append(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}
        .grad {{
          position: absolute; inset: 0;
          background: linear-gradient(180deg, rgba(15,23,42,0.56) 0%, rgba(15,23,42,0.28) 38%, rgba(15,23,42,0.86) 72%, rgba(15,23,42,0.97) 100%);
        }}
        .s6-wrap {{
          position: absolute; bottom: 108px; left: 46px; width: 635px; z-index: 15;
          display: flex; flex-direction: column; gap: 16px;
        }}
        .kicker {{ font-size: 22px; font-weight: 900; letter-spacing: 1.4px; text-transform: uppercase; }}
        .h2 {{ font-size: 46px; font-weight: 900; line-height: 1.06; letter-spacing: -0.8px; }}
        .spec-card {{
          display: flex; align-items: flex-start; gap: 16px;
          background: rgba(15,23,42,0.86); border: 1.5px solid rgba(253,224,71,0.48);
          border-radius: 16px; padding: 20px 24px; backdrop-filter: blur(10px);
        }}
        .spec-dot {{
          min-width: 38px; height: 38px; border-radius: 50%;
          background: #16A34A; color: #FFFFFF; font-size: 22px; font-weight: 900;
          display: flex; align-items: center; justify-content: center;
        }}
        .spec-txt {{ font-size: 23px; font-weight: 700; line-height: 1.32; }}
        .prod-s6 {{
          position: absolute; bottom: 112px; right: 28px; height: 440px; width: auto; z-index: 16;
          filter: drop-shadow(0 26px 32px rgba(0,0,0,0.68));
        }}
        </style></head><body>
          <img class="bg" src="data:image/jpeg;base64,{s6_bg}">
          <div class="grad"></div>
          <div class="top-bar">
            <img class="logo" src="data:image/png;base64,{logo_b64}">
            <div class="top-right">
              {_color_chip_html(c6)}
              <div class="counter">06 / 0{total_slides}</div>
            </div>
          </div>
          <div class="s6-wrap">
            <div class="kicker t-yellow">📋 AMBIENTE 06 • RENDIMIENTO Y FICHA TÉCNICA</div>
            <div class="h2 t-white">Calidad comprobada en cada galón</div>
            {spec_cards}
          </div>
          <div class="prod-shadow" style="bottom: 96px; right: 44px; width: 330px; height: 50px;"></div>
          <img class="prod-s6" src="data:image/png;base64,{prod_alt_b64}">
          <div class="dots">{_dots_html(6, total_slides)}</div>
          <div class="swipe">VER PALETA →</div>
        </body></html>""")

        # --- SLIDE 7: PALETA COMPLETA DE COLORES OFICIALES ---
        pal_b64 = _b64(palette["image_path"])
        total_c = palette["total_colors"]
        fams = html.escape(palette["families"])
        slides_html.append(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}
        .grad {{
          position: absolute; inset: 0;
          background: linear-gradient(160deg, #0F172A 0%, #1E293B 50%, #0F172A 100%);
        }}
        .pal-wrap {{
          position: absolute; top: 152px; left: 46px; right: 46px; z-index: 15;
          display: flex; flex-direction: column; align-items: center; text-align: center; gap: 16px;
        }}
        .kicker {{ font-size: 22px; font-weight: 900; letter-spacing: 1.6px; text-transform: uppercase; }}
        .h2 {{ font-size: 46px; font-weight: 900; line-height: 1.06; letter-spacing: -0.8px; }}
        .sub {{ font-size: 22px; font-weight: 700; color: #E2E8F0; text-shadow: 0 2px 8px rgba(0,0,0,0.75); }}
        .pal-frame {{
          width: 100%; max-width: 820px; background: #FFFFFF;
          padding: 18px; border-radius: 22px;
          border: 4px solid #FDE047;
          box-shadow: 0 24px 48px rgba(0,0,0,0.58);
        }}
        .pal-frame img {{ width: 100%; height: auto; max-height: 760px; object-fit: contain; display: block; border-radius: 12px; }}
        .pal-note {{
          background: rgba(185,28,28,0.92); color: #FFFFFF;
          border: 2px solid #FDE047; border-radius: 14px;
          font-size: 22px; font-weight: 800; padding: 13px 26px;
          text-shadow: 0 2px 6px rgba(0,0,0,0.75);
        }}
        </style></head><body>
          <div class="grad"></div>
          <div class="top-bar">
            <img class="logo" src="data:image/png;base64,{logo_b64}">
            <div class="counter">07 / 0{total_slides}</div>
          </div>
          <div class="pal-wrap">
            <div class="kicker t-yellow">🎨 PALETA OFICIAL COMPLETA • {pname}</div>
            <div class="h2 t-white">Explora los {total_c} colores disponibles</div>
            <div class="sub">{fams}</div>
            <div class="pal-frame"><img src="data:image/jpeg;base64,{pal_b64}" alt="Paleta Oficial de Colores"></div>
            <div class="pal-note">✨ ¿Te gustó un tono? Dinos el código por WhatsApp y te asesoramos GRATIS</div>
          </div>
          <div class="dots">{_dots_html(7, total_slides)}</div>
          <div class="swipe">DESLIZA →</div>
        </body></html>""")

    # --- SLIDE FINAL (08/08 o 06/06): CIERRE DE CONVERSIÓN CON INFLUENCER VIRTUAL ---
    slides_html.append(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}
    .grad {{
      position: absolute; inset: 0;
      background: linear-gradient(160deg, rgba(15,23,42,0.92) 0%, rgba(17,24,39,0.88) 52%, rgba(15,23,42,0.97) 100%);
    }}
    .glow {{
      position: absolute; top: 180px; left: 50%; transform: translateX(-50%);
      width: 780px; height: 520px; border-radius: 50%;
      background: radial-gradient(circle, rgba(245,197,66,0.24) 0%, rgba(15,23,42,0) 70%);
    }}
    .center-wrap {{
      position: absolute; top: 158px; left: 48px; right: 48px; z-index: 15;
      display: flex; flex-direction: column; align-items: center; text-align: center; gap: 20px;
    }}
    .visual-row {{
      display: flex; align-items: flex-end; justify-content: center; gap: 38px; margin-top: 6px;
    }}
    .avatar-ring {{
      width: 315px; height: 315px; border-radius: 50%; overflow: hidden;
      border: 6px solid #FDE047;
      box-shadow: 0 24px 48px rgba(0,0,0,0.58);
    }}
    .avatar-ring img {{ width: 100%; height: 100%; object-fit: cover; object-position: center top; }}
    .prod-last {{
      height: 335px; width: auto;
      filter: drop-shadow(0 24px 32px rgba(0,0,0,0.68));
    }}
    .kicker {{ font-size: 23px; font-weight: 900; letter-spacing: 1.6px; text-transform: uppercase; }}
    .h2 {{ font-size: 52px; font-weight: 900; line-height: 1.07; letter-spacing: -1px; max-width: 920px; }}
    .sub {{ color: #E2E8F0; font-size: 26px; font-weight: 700; max-width: 860px; line-height: 1.34; text-shadow: 0 2px 10px rgba(0,0,0,0.78); }}
    .cta-wa {{
      width: 100%; max-width: 900px;
      background: #16A34A; color: #FFFFFF;
      border: 2px solid rgba(255,255,255,0.35);
      font-size: 29px; font-weight: 900; white-space: nowrap;
      padding: 23px 28px; border-radius: 18px;
      text-shadow: 0 2px 8px rgba(0,0,0,0.55);
      box-shadow: 0 14px 32px rgba(22,163,74,0.42);
    }}
    .cta-web {{
      width: 100%; max-width: 880px;
      background: rgba(15,23,42,0.88); color: #FDE047;
      border: 2.5px solid #FDE047;
      font-size: 28px; font-weight: 900;
      padding: 20px 28px; border-radius: 16px;
      text-shadow: 0 2px 8px rgba(0,0,0,0.85);
    }}
    .footer-info {{
      font-size: 23px; font-weight: 800; margin-top: 4px;
    }}
    </style></head><body>
      <img class="bg" src="data:image/jpeg;base64,{s1_bg}">
      <div class="grad"></div>
      <div class="glow"></div>
      <div class="top-bar">
        <img class="logo" src="data:image/png;base64,{logo_b64}">
        <div class="counter">0{total_slides} / 0{total_slides}</div>
      </div>
      <div class="center-wrap">
        <div class="visual-row">
          <div class="avatar-ring"><img src="data:image/jpeg;base64,{avatar_b64}" alt="Asesora Betel Colores"></div>
          <img class="prod-last" src="data:image/png;base64,{prod_main_b64}">
        </div>
        <div class="kicker t-yellow">✨ ASESORÍA PERSONALIZADA PARA TU HOGAR</div>
        <div class="h2 t-white">¿Quieres elegir el color ideal? Te ayudamos GRATIS</div>
        <div class="sub">Escríbenos hoy y calcula los galones exactos de {pname} para tu proyecto.</div>
        <div class="cta-wa">💬 WhatsApp Asesoría GRATIS: {BRAND['whatsapp_display']}</div>
        <div class="cta-web">🎁 10% a 20% OFF suscribiéndote en betelcolores.com</div>
        <div class="footer-info t-white">🚚 Delivery GRATIS en Maracay • 💾 Guarda este carrusel</div>
      </div>
      <div class="dots">{_dots_html(total_slides, total_slides)}</div>
    </body></html>""")

    slide_paths = []
    with sync_playwright() as p:
        br = p.chromium.launch()
        for i, hdoc in enumerate(slides_html, start=1):
            sp = out_dir / f"slide_{i:02d}_{product['slug'][:30]}.jpg"
            pg = br.new_page(viewport={"width": 1080, "height": 1350})
            pg.set_content(hdoc, wait_until="networkidle")
            pg.wait_for_timeout(150)
            pg.screenshot(path=str(sp), type="jpeg", quality=93)
            pg.close()
            slide_paths.append(sp)
        br.close()

    wa_url = whatsapp_link(f"Hola Betel Colores! Vi el carrusel de {product['name']} y quiero mi ASESORÍA GRATIS.")
    ig_tags = " ".join(category_hashtags(product, "instagram"))
    fb_tags = " ".join(category_hashtags(product, "facebook"))

    palette_note = ""
    if has_palette:
        top6_str = ", ".join(f"{c['name']} ({c['code']})" for c in pal_colors[:6])
        palette_note = (
            f"\n🎨 En las primeras 6 láminas verás los tonos principales de la paleta: {top6_str}.\n"
            f"👉 Lámina 7: Paleta oficial completa con los {palette['total_colors']} colores disponibles ({palette['families']}).\n"
            f"👉 Lámina 8: Cómo pedir tu asesoría técnica gratis y ahorrar hasta 20%.\n"
        )
    else:
        palette_note = (
            f"\n👉 Lámina 5: Guía rápida de aplicación en 3 pasos y ficha técnica real.\n"
            f"👉 Lámina 6: Cómo pedir tu asesoría técnica gratis y ahorrar hasta 20%.\n"
        )

    ig_caption = (
        f"{season['hook_prefix']}\n"
        f"🎨 Desliza las {total_slides} láminas y descubre cómo transformar cada espacio de tu hogar con {product['name']} de Betel Colores ✨\n"
        f"{palette_note}\n"
        f"🎁 Suscríbete en betelcolores.com y obtén de 10% a 20% OFF en tus compras 🌐\n"
        f"💬 Escríbenos al WhatsApp {BRAND['whatsapp_display']} (link en bio) — ASESORÍA 100% GRATIS 📲\n"
        f"🚚 Delivery GRATIS en todo Maracay.\n\n"
        f"💾 ¡Guarda este carrusel y comenta cuál color de la paleta es tu favorito!\n\n"
        f"{ig_tags}"
    )

    fb_caption = (
        f"{season['hook_prefix']}\n"
        f"🏡✨ Desliza este carrusel de {total_slides} imágenes y descubre todos los ambientes y colores oficiales de {product['name']} de Betel Colores 🎨\n"
        f"{palette_note}\n"
        f"💬 ¿Quieres saber cuántos galones necesita tu espacio o qué tono combina mejor? Recibe ASESORÍA 100% GRATIS por WhatsApp aquí 👉 {wa_url}\n"
        f"🎁 Ver ficha técnica y suscribirte para 10% a 20% OFF 👉 {product['permalink']}\n"
        f"🚚 Delivery GRATIS en Maracay ({BRAND['location']}).\n\n"
        f"{fb_tags}"
    )

    (out_dir / "caption_ig.txt").write_text(ig_caption, encoding="utf-8")
    (out_dir / "caption_fb.txt").write_text(fb_caption, encoding="utf-8")

    return {
        "product_id": product["id"],
        "product_name": product["name"],
        "slides": [str(p) for p in slide_paths],
        "slide_count": len(slide_paths),
        "has_palette": has_palette,
        "instagram_caption": ig_caption,
        "facebook_caption": fb_caption,
    }


if __name__ == "__main__":
    cat = json.loads((BASE_DIR / "data" / "catalog.json").read_text(encoding="utf-8"))
    prod = next(p for p in cat if p["id"] == 1969)
    res = build_carousel_package(prod, BASE_DIR / "output" / "carousel_example_satinado")
    print(json.dumps({k: v for k, v in res.items() if k not in ("instagram_caption", "facebook_caption")}, ensure_ascii=False, indent=2))
