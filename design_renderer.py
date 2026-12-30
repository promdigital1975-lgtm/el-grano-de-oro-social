#!/usr/bin/env python3
"""
Renderizador gráfico profesional para Betel Colores (HTML/CSS -> PNG ultra-nítido con Playwright).
Genera:
  - 3 Flyers diarios (1080x1350, formato 4:5 óptimo para IG y FB) con 3 estilos editoriales distintos
  - 3 Historias diarias (1080x1920, formato 9:16 con zonas seguras)
  - 5 Escenas visuales (1080x1920) para el Video Diario tutorial de soluciones para el hogar
Todos los diseños utilizan las FOTOS REALES de los productos y el LOGO OFICIAL de betelcolores.com.
"""

import base64
import html
from pathlib import Path
from playwright.sync_api import sync_playwright

from brand_config import brand_asset_path, get_brand

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
LOGO_PATH = brand_asset_path("logo_default", "assets/brand/logo-betel.png")
LOGO_TRANSPARENT_PATH = brand_asset_path("logo_transparent", "assets/brand/logo-betel-transparent.png")
LOGO_BORDER_PATH = brand_asset_path("logo_white_border", "assets/brand/logo-betel-white-border.png")
ENV_DIR = ASSETS_DIR / "environments"

_RIF = str(get_brand().get("rif") or "J502377867").strip()
BRAND_RIF = f"RiF: {_RIF}" if _RIF and not _RIF.lower().startswith("rif") else _RIF

DEFAULT_SLOT_TEMPLATES = {
    1: "light_giant_stacked_3d",
    2: "dark_hud_tech_blinda",
    3: "light_3d_tunnel_perspective",
}


def img_to_data_uri(path: str | Path) -> str:
    p = Path(path)
    if not p.is_absolute() and not p.exists():
        p = BASE_DIR / p
    ext = p.suffix.lower().lstrip(".")
    mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}.get(ext, "image/jpeg")
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def esc(text: str) -> str:
    return html.escape(str(text or ""))


def _resolve_scene_uri(pkg: dict, is_light: bool) -> str:
    raw = pkg.get("design_env") or (
        "cgi_scenes/light/color_splash.jpg" if is_light else "cgi_scenes/dark/paint_explosion.jpg"
    )
    for candidate in (ASSETS_DIR / raw, ENV_DIR / raw, BASE_DIR / raw):
        if candidate.exists():
            return img_to_data_uri(candidate)
    fallback = ASSETS_DIR / ("cgi_scenes/light/sunlit_atelier.jpg" if is_light else "cgi_scenes/dark/gold_marble.jpg")
    if fallback.exists():
        return img_to_data_uri(fallback)
    return img_to_data_uri(ENV_DIR / "living_modern.jpg")


def _title_size(text: str, large: int = 58, med: int = 46, small: int = 38) -> int:
    n = len(text or "")
    if n <= 18:
        return large
    if n <= 30:
        return med
    return small


def _hero_keyword(product_name: str) -> str:
    """Extrae la palabra o marca protagónica del producto (sin cortar palabras) para la tipografía 3D gigante."""
    clean = str(product_name or "BETEL").upper().replace("®", "").strip()
    skip = {
        "DE", "PARA", "EN", "LA", "EL", "LOS", "LAS", "TIPO", "CON", "Y", "DEL", "PACK",
        "IMPERMEABILIZANTE", "PINTURA",
    }
    words = [w for w in clean.replace(":", " ").replace("(", " ").replace(")", " ").split() if w and w not in skip]
    if not words:
        words = [w for w in clean.split() if w]
    if not words:
        return "BETEL"
    if len(words[0]) >= 8:
        return words[0][:14]
    if len(words) >= 2 and len(words[0] + " " + words[1]) <= 13:
        return f"{words[0]} {words[1]}"
    return words[0][:14]


def _short_benefit(text: str, limit: int = 68) -> str:
    s = str(text or "").strip().rstrip(".")
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0].rstrip(".,;:-")
    dangling = {"y", "o", "e", "de", "del", "la", "el", "los", "las", "para", "por", "con", "en", "a", "un", "una", "que", "su", "sus"}
    parts = cut.split()
    while len(parts) > 2 and parts[-1].lower() in dangling:
        parts.pop()
    return " ".join(parts).rstrip(".,;:-")


def _brand_chrome(is_light: bool, wa: str, web: str, logo_uri: str, badge: str) -> tuple[str, str]:
    """
    Firma oficial de Betel Colores inspirada en los flyers de referencia:
      - Arriba izquierda: RiF: J502377867 + logo oficial Bet-el Colores
      - Arriba derecha: insignia de temporada
      - Borde derecho: barra vertical 'Síguenos' + íconos vectoriales de redes (FB, IG, WA, TikTok, YT, IN)
      - Parte inferior: www.betelcolores.com + WhatsApp Asesoría GRATIS + Delivery GRATIS Maracay
    """
    ink = "#0F172A" if is_light else "#FFFFFF"
    sub_ink = "rgba(15,23,42,0.84)" if is_light else "rgba(255,255,255,0.92)"
    rail_bg = "rgba(255,255,255,0.72)" if is_light else "rgba(8,14,26,0.52)"
    rail_border = "rgba(15,23,42,0.14)" if is_light else "rgba(255,255,255,0.20)"
    foot_bg = "rgba(15,23,42,0.94)" if is_light else "rgba(8,14,26,0.82)"
    badge_bg = "#E31818" if is_light else "rgba(255,208,0,0.96)"
    badge_ink = "#FFFFFF" if is_light else "#0F172A"

    css = f"""
    .bc-top {{
      position: absolute; top: 26px; left: 36px; right: 36px; z-index: 12;
      display: flex; justify-content: space-between; align-items: flex-start;
    }}
    .bc-id {{ display: flex; flex-direction: column; gap: 6px; }}
    .bc-rif {{
      font-family: 'Plus Jakarta Sans', sans-serif; font-size: 18px; font-weight: 700;
      letter-spacing: 1.2px; color: {sub_ink};
      text-shadow: {'0 1px 6px rgba(255,255,255,0.8)' if is_light else '0 2px 10px rgba(0,0,0,0.8)'};
    }}
    .bc-logo {{
      height: 76px; width: auto; object-fit: contain; align-self: flex-start;
      filter: drop-shadow(0 6px 14px rgba(0,0,0,{'0.16' if is_light else '0.5'}));
    }}
    .bc-badge {{
      background: {badge_bg}; color: {badge_ink};
      font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 15px;
      letter-spacing: 0.9px; padding: 10px 20px; border-radius: 999px;
      text-transform: uppercase; box-shadow: 0 10px 24px rgba(0,0,0,0.24);
      margin-top: 6px;
    }}
    .bc-rail {{
      position: absolute; right: 14px; top: 50%; transform: translateY(-50%); z-index: 14;
      display: flex; flex-direction: column; align-items: center; gap: 11px;
      background: {rail_bg}; border: 1px solid {rail_border};
      backdrop-filter: blur(8px); padding: 14px 8px; border-radius: 999px;
    }}
    .bc-rail svg {{ width: 22px; height: 22px; fill: {ink}; opacity: 0.92; }}
    .bc-rail-txt {{
      writing-mode: vertical-rl; transform: rotate(180deg);
      font-family: 'Plus Jakarta Sans', sans-serif; font-size: 18px; font-weight: 800;
      letter-spacing: 1.8px; color: {ink}; margin-top: 4px;
    }}
    .bc-foot {{
      position: absolute; left: 36px; right: 64px; bottom: 26px; z-index: 12;
      background: {foot_bg}; color: #FFFFFF; border: 1px solid rgba(255,255,255,0.18);
      backdrop-filter: blur(12px); border-radius: 22px; padding: 15px 24px;
      display: flex; justify-content: space-between; align-items: center;
      box-shadow: 0 18px 38px rgba(0,0,0,0.36);
    }}
    .bc-web {{ display: flex; align-items: center; gap: 11px; }}
    .bc-web-ic {{
      width: 34px; height: 34px; border-radius: 50%; background: rgba(255,255,255,0.14);
      display: flex; align-items: center; justify-content: center; font-size: 19px;
    }}
    .bc-web strong {{ font-family: 'Montserrat', sans-serif; font-size: 21px; font-weight: 800; display: block; letter-spacing: 0.3px; }}
    .bc-web small {{ font-size: 13px; font-weight: 800; color: #FFD000; letter-spacing: 0.6px; }}
    .bc-wa {{
      background: #25D366; color: #052611; border-radius: 14px; padding: 10px 18px; text-align: right;
    }}
    .bc-wa small {{ font-size: 11.5px; font-weight: 900; display: block; letter-spacing: 0.5px; text-transform: uppercase; }}
    .bc-wa strong {{ font-family: 'Montserrat', sans-serif; font-size: 22px; font-weight: 900; }}
    """

    html_block = f"""
    <div class="bc-top">
      <div class="bc-id">
        <div class="bc-rif">{BRAND_RIF}</div>
        <img class="bc-logo" src="{logo_uri}" alt="Betel Colores">
      </div>
      <div class="bc-badge">{badge}</div>
    </div>
    <div class="bc-rail">
      <svg viewBox="0 0 24 24"><path d="M19 3A2 2 0 0 1 21 5V19A2 2 0 0 1 19 21H5A2 2 0 0 1 3 19V5A2 2 0 0 1 5 3H19M8.5 18V10H6V18H8.5M7.25 8.8A1.45 1.45 0 1 0 7.25 5.9A1.45 1.45 0 0 0 7.25 8.8M18 18V13.4C18 11 16.7 9.8 14.9 9.8C13.5 9.8 12.8 10.6 12.5 11.1V10H10V18H12.5V13.8C12.5 12.7 12.7 11.7 14 11.7C15.3 11.7 15.5 12.9 15.5 13.9V18H18Z"/></svg>
      <svg viewBox="0 0 24 24"><path d="M21.6 7.2A2.8 2.8 0 0 0 19.6 5.2C17.9 4.7 12 4.7 12 4.7S6.1 4.7 4.4 5.2A2.8 2.8 0 0 0 2.4 7.2C2 8.9 2 12 2 12S2 15.1 2.4 16.8A2.8 2.8 0 0 0 4.4 18.8C6.1 19.3 12 19.3 12 19.3S17.9 19.3 19.6 18.8A2.8 2.8 0 0 0 21.6 16.8C22 15.1 22 12 22 12S22 8.9 21.6 7.2M10 15V9L15.2 12L10 15Z"/></svg>
      <svg viewBox="0 0 24 24"><path d="M16.6 5.8A4.8 4.8 0 0 1 15.4 2H12.3V15.4A2.6 2.6 0 1 1 9.7 12.8C10 12.8 10.3 12.8 10.5 12.9V9.7A5.7 5.7 0 1 0 15.4 15.4V8.6A7.8 7.8 0 0 0 20 10.1V7A4.9 4.9 0 0 1 16.6 5.8Z"/></svg>
      <svg viewBox="0 0 24 24"><path d="M12 2A10 10 0 0 0 2 12A9.9 9.9 0 0 0 3.4 17L2 22L7.2 20.6A10 10 0 1 0 12 2M17.4 15.6C17.2 16.2 16.1 16.8 15.5 16.9C15 17 14.3 17 13.6 16.8C13.1 16.6 12.5 16.4 11.7 16.1C8.6 14.8 6.6 11.6 6.4 11.4C6.3 11.2 5.2 9.8 5.2 8.3C5.2 6.8 6 6.1 6.3 5.8C6.6 5.5 6.9 5.4 7.1 5.4H7.7C7.9 5.4 8.2 5.3 8.4 5.9C8.7 6.5 9.3 8 9.4 8.2C9.5 8.4 9.5 8.6 9.4 8.8L8.9 9.4C8.8 9.6 8.6 9.7 8.8 10C9 10.3 9.7 11.5 10.7 12.4C12 13.5 13 13.9 13.4 14.1C13.7 14.2 13.9 14.2 14.1 14L14.9 13C15.1 12.8 15.3 12.8 15.6 12.9L17.6 13.9C17.9 14 18.1 14.1 18.2 14.3C18.2 14.5 17.7 15.1 17.4 15.6Z"/></svg>
      <svg viewBox="0 0 24 24"><path d="M7.8 2H16.2C19.4 2 22 4.6 22 7.8V16.2A5.8 5.8 0 0 1 16.2 22H7.8C4.6 22 2 19.4 2 16.2V7.8A5.8 5.8 0 0 1 7.8 2M7.6 4A3.6 3.6 0 0 0 4 7.6V16.4C4 18.39 5.61 20 7.6 20H16.4A3.6 3.6 0 0 0 20 16.4V7.6C20 5.61 18.39 4 16.4 4H7.6M17.25 5.5A1.25 1.25 0 0 1 18.5 6.75A1.25 1.25 0 0 1 17.25 8A1.25 1.25 0 0 1 16 6.75A1.25 1.25 0 0 1 17.25 5.5M12 7A5 5 0 0 1 17 12A5 5 0 0 1 12 17A5 5 0 0 1 7 12A5 5 0 0 1 12 7M12 9A3 3 0 0 0 9 12A3 3 0 0 0 12 15A3 3 0 0 0 15 12A3 3 0 0 0 12 9Z"/></svg>
      <svg viewBox="0 0 24 24"><path d="M14 13.5H16.5L17.5 9.5H14V7.5C14 6.47 14 5.5 16 5.5H17.5V2.14C17.17 2.1 15.94 2 14.64 2C11.93 2 10 3.66 10 6.7V9.5H7V13.5H10V22H14V13.5Z"/></svg>
      <div class="bc-rail-txt">Síguenos</div>
    </div>
    <div class="bc-foot">
      <div class="bc-web">
        <div class="bc-web-ic">🌐</div>
        <div>
          <strong>www.{web}</strong>
          <small>🚚 DELIVERY GRATIS EN MARACAY</small>
        </div>
      </div>
      <div class="bc-wa">
        <small>💬 Asesoría 100% GRATIS</small>
        <strong>{wa}</strong>
      </div>
    </div>
    """
    return css, html_block


def _seasonal_layer(season_id: str, is_light: bool = False) -> tuple[str, str]:
    """Acentos visuales sutiles de alta gama acordes a la temporada activa en Venezuela."""
    if season_id == "navidad":
        stroke = "#C89B3C" if is_light else "#F5C542"
        frame = "rgba(200,155,60,0.34)" if is_light else "rgba(245,197,66,0.30)"
        css = f"""
        .season-layer {{
          position: absolute; inset: 0; pointer-events: none; z-index: 10; overflow: hidden;
          box-shadow: inset 0 0 0 5px {frame};
        }}
        .sn-garland {{ position: absolute; top: 0; left: 0; width: 100%; height: 118px; opacity: 0.86; }}
        """
        svg = f"""<div class="season-layer">
          <svg class="sn-garland" viewBox="0 0 1080 118" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M265 0 Q400 36 540 14 Q680 36 815 0" stroke="{stroke}" stroke-width="1.5" stroke-opacity="0.65"/>
            <line x1="400" y1="20" x2="400" y2="46" stroke="{stroke}" stroke-width="1.2" stroke-opacity="0.75"/>
            <circle cx="400" cy="52" r="5.5" fill="{stroke}" fill-opacity="0.9"/>
            <line x1="540" y1="14" x2="540" y2="38" stroke="{stroke}" stroke-width="1.3" stroke-opacity="0.8"/>
            <path d="M540 38 L543 45 L550 48 L543 51 L540 58 L537 51 L530 48 L537 45 Z" fill="{stroke}"/>
            <line x1="680" y1="20" x2="680" y2="46" stroke="{stroke}" stroke-width="1.2" stroke-opacity="0.75"/>
            <circle cx="680" cy="52" r="5" fill="#E31818" fill-opacity="0.9" stroke="{stroke}" stroke-width="1.4"/>
          </svg>
        </div>"""
        return css, svg

    if season_id == "ano_nuevo":
        stroke = "#C89B3C" if is_light else "#F5D061"
        css = """
        .season-layer {
          position: absolute; inset: 0; pointer-events: none; z-index: 10; overflow: hidden;
          box-shadow: inset 0 0 0 5px rgba(245,208,97,0.34);
        }
        .an-svg { position: absolute; top: 0; left: 0; width: 100%; height: 110px; opacity: 0.85; }
        """
        svg = f"""<div class="season-layer">
          <svg class="an-svg" viewBox="0 0 1080 110" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M540 12 L544 24 L556 28 L544 32 L540 44 L536 32 L524 28 L536 24 Z" fill="{stroke}"/>
            <path d="M445 18 L447 24 L453 26 L447 28 L445 34 L443 28 L437 26 L443 24 Z" fill="{stroke}" fill-opacity="0.8"/>
            <path d="M635 18 L637 24 L643 26 L637 28 L635 34 L633 28 L627 26 L633 24 Z" fill="{stroke}" fill-opacity="0.8"/>
          </svg>
        </div>"""
        return css, svg

    if season_id == "lluvias":
        stroke = "#0284C7" if is_light else "#38BDF8"
        css = """
        .season-layer {
          position: absolute; inset: 0; pointer-events: none; z-index: 10; overflow: hidden;
          box-shadow: inset 0 0 0 4px rgba(56,189,248,0.26);
        }
        .rain-svg { position: absolute; top: 0; left: 0; width: 100%; height: 96px; opacity: 0.55; }
        """
        svg = f"""<div class="season-layer">
          <svg class="rain-svg" viewBox="0 0 1080 96" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M480 14 C480 14 487 24 487 29 A7 7 0 1 1 473 29 C473 24 480 14 480 14 Z" stroke="{stroke}" stroke-width="1.6"/>
            <path d="M540 10 C540 10 549 23 549 28 A9 9 0 1 1 531 28 C531 23 540 10 540 10 Z" fill="{stroke}" fill-opacity="0.3" stroke="{stroke}" stroke-width="1.6"/>
            <path d="M600 14 C600 14 607 24 607 29 A7 7 0 1 1 593 29 C593 24 600 14 600 14 Z" stroke="{stroke}" stroke-width="1.6"/>
          </svg>
        </div>"""
        return css, svg

    return "", ""


def _inject_layers(html_doc: str, extra_css: str, extra_html: str) -> str:
    out = html_doc.replace("</style>", f"{extra_css}\n</style>", 1)
    out = out.replace("</body>", f"{extra_html}\n</body>", 1)
    return out


COMMON_FONTS_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Anton&family=Montserrat:wght@700;800;900&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap');
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: 'Plus Jakarta Sans', 'Montserrat', 'DejaVu Sans', sans-serif;
  overflow: hidden;
  -webkit-font-smoothing: antialiased;
}
"""


def build_flyer_html(pkg: dict) -> str:
    """
    Motor de Flyers CGI 3D Pop-Out + HUD + Efecto Ajedrez (Oscuro <-> Luminoso) para Betel Colores.
    Combina:
      - 12 escenas CGI hiperrealistas (6 oscuras + 6 luminosas, sin fondos planos estáticos)
      - 8 composiciones exclusivas (4 oscuras + 4 luminosas): HUD tipo Blinda-Grietas,
        tarjeta vertical con texto lateral 3D, tipografía gigante detrás del envase, túnel 3D en perspectiva
      - Firma oficial Betel Colores (RiF: J502377867, barra lateral 'Síguenos', www.betelcolores.com, WhatsApp)
      - Ambientación automática de temporada (Navidad, Año Nuevo, Verano Seco, Lluvias)
    """
    from copywriter import get_season_theme

    season = pkg.get("season") or get_season_theme()
    season_id = season.get("id", "navidad")
    tpl = pkg.get("design_template") or DEFAULT_SLOT_TEMPLATES.get(pkg.get("slot_index", 1), "light_giant_stacked_3d")
    is_light = tpl.startswith("light_") or pkg.get("grid_polarity") == "light"

    c = pkg["flyer_design_copy"]
    logo_uri = img_to_data_uri(
        (LOGO_TRANSPARENT_PATH if LOGO_TRANSPARENT_PATH.exists() else LOGO_BORDER_PATH)
        if is_light
        else (LOGO_BORDER_PATH if LOGO_BORDER_PATH.exists() else LOGO_PATH)
    )
    badge = esc(season.get("badge") or c["sub_badge"])
    chrome_css, chrome_html = _brand_chrome(is_light, esc(c["whatsapp"]), esc(c["website"]), logo_uri, badge)
    seas_css, seas_html = _seasonal_layer(season_id, is_light=is_light)

    raw_html = _build_flyer_html_core(pkg, tpl, is_light)
    return _inject_layers(raw_html, chrome_css + "\n" + seas_css, chrome_html + "\n" + seas_html)


def _build_flyer_html_core(pkg: dict, tpl: str, is_light: bool) -> str:
    prod = pkg["product"]
    c = pkg["flyer_design_copy"]
    prod_uri = img_to_data_uri(prod["local_images"][0])
    scene_uri = _resolve_scene_uri(pkg, is_light=is_light)

    pname = esc(c["product_name"].upper())
    cat = esc(c["category"].upper())
    headline = esc(c["headline"])
    keyword = esc(_hero_keyword(c["product_name"]))
    b1 = esc(_short_benefit(c["benefits"][0] if len(c["benefits"]) > 0 else "Máximo desempeño y durabilidad.", 66))
    b2 = esc(_short_benefit(c["benefits"][1] if len(c["benefits"]) > 1 else "Acabado profesional en tu hogar.", 66))
    b3 = esc(_short_benefit(c["benefits"][2] if len(c["benefits"]) > 2 else "Alto rendimiento por galón.", 66))
    tsize = _title_size(c["product_name"], 54, 44, 36)
    kw_size = 152 if len(keyword) <= 9 else (126 if len(keyword) <= 12 else 104)

    # =========================================================================
    # 4 PLANTILLAS OSCURAS (DARK CHECKERBOARD TILES)
    # =========================================================================

    # D1. DARK HUD TECH BLINDA (Inspirado en Blinda-Grietas: escena CGI oscura + paneles HUD holográficos + líneas conectoras)
    if tpl == "dark_hud_tech_blinda":
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
        {COMMON_FONTS_CSS}
        body {{
          width: 1080px; height: 1350px; position: relative; color: #FFFFFF;
          background: url('{scene_uri}') center/cover no-repeat;
        }}
        .veil {{
          position: absolute; inset: 0;
          background: linear-gradient(180deg, rgba(6,12,20,0.78) 0%, rgba(6,12,20,0.22) 34%, rgba(6,12,20,0.18) 68%, rgba(6,12,20,0.88) 100%);
        }}
        .head {{
          position: absolute; top: 148px; left: 44px; right: 78px; z-index: 5; text-align: center;
        }}
        .cat {{
          display: inline-block; color: #34D399; font-family: 'Montserrat', sans-serif;
          font-weight: 900; font-size: 18px; letter-spacing: 3px; text-transform: uppercase;
          text-shadow: 0 3px 12px rgba(0,0,0,0.8);
        }}
        .pname {{
          font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: {tsize + 4}px;
          line-height: 1.03; margin-top: 6px; text-shadow: 0 10px 30px rgba(0,0,0,0.85);
        }}
        .prod-stage {{
          position: absolute; left: 50%; bottom: 135px; transform: translateX(-52%); z-index: 6;
          width: 580px; height: 670px; display: flex; align-items: flex-end; justify-content: center;
        }}
        .prod-stage img {{
          max-width: 100%; max-height: 640px; object-fit: contain;
          filter: drop-shadow(0 36px 46px rgba(0,0,0,0.85)) drop-shadow(0 0 28px rgba(52,211,153,0.24));
        }}
        .hud-svg {{ position: absolute; inset: 0; width: 1080px; height: 1350px; z-index: 7; pointer-events: none; }}
        .hud-card {{
          position: absolute; z-index: 8; width: 315px;
          background: rgba(10, 22, 32, 0.70); border: 1.5px solid rgba(110, 231, 183, 0.65);
          backdrop-filter: blur(10px); padding: 16px 18px; border-radius: 12px;
          box-shadow: 0 14px 32px rgba(0,0,0,0.45), inset 0 0 18px rgba(52,211,153,0.12);
        }}
        .hud-card::before {{
          content: ''; position: absolute; top: -2px; left: -2px; width: 18px; height: 18px;
          border-top: 3px solid #6EE7B7; border-left: 3px solid #6EE7B7;
        }}
        .hud-card::after {{
          content: ''; position: absolute; bottom: -2px; right: -2px; width: 18px; height: 18px;
          border-bottom: 3px solid #6EE7B7; border-right: 3px solid #6EE7B7;
        }}
        .hud-tag {{
          font-family: 'Montserrat', sans-serif; font-size: 13px; font-weight: 900;
          letter-spacing: 1.6px; color: #6EE7B7; margin-bottom: 6px; text-transform: uppercase;
        }}
        .hud-txt {{ font-size: 17.5px; font-weight: 700; line-height: 1.28; color: #FFFFFF; }}
        .h1 {{ top: 350px; left: 36px; }}
        .h2 {{ top: 370px; right: 70px; }}
        .h3 {{ top: 830px; left: 36px; width: 340px; border-color: rgba(255,208,0,0.72); }}
        .h3 .hud-tag {{ color: #FFD000; }}
        </style></head><body>
          <div class="veil"></div>
          <div class="head">
            <div class="cat">◆ TECNOLOGÍA BETEL • {cat} ◆</div>
            <div class="pname">{pname}</div>
          </div>
          <div class="prod-stage"><img src="{prod_uri}" alt="{pname}"></div>
          <svg class="hud-svg" viewBox="0 0 1080 1350" fill="none">
            <polyline points="351,425 430,425 468,530" stroke="#6EE7B7" stroke-width="2.2"/>
            <circle cx="468" cy="530" r="6" fill="#6EE7B7"/>
            <polyline points="695,455 628,455 595,555" stroke="#6EE7B7" stroke-width="2.2"/>
            <circle cx="595" cy="555" r="6" fill="#6EE7B7"/>
            <polyline points="376,900 442,900 475,830" stroke="#FFD000" stroke-width="2.2"/>
            <circle cx="475" cy="830" r="6" fill="#FFD000"/>
          </svg>
          <div class="hud-card h1"><div class="hud-tag">01 // PROTECCIÓN ACTIVA</div><div class="hud-txt">{b1}</div></div>
          <div class="hud-card h2"><div class="hud-tag">02 // FÓRMULA PREMIUM</div><div class="hud-txt">{b2}</div></div>
          <div class="hud-card h3"><div class="hud-tag">03 // ALTO RENDIMIENTO</div><div class="hud-txt">{b3}</div></div>
        </body></html>"""

    # D2. DARK VERTICAL CARD POP-OUT (Inspirado en BURGER/NOODLE: tarjeta vertical central + texto vertical gigante + envase 3D saliendo)
    elif tpl == "dark_vertical_card_popout":
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
        {COMMON_FONTS_CSS}
        body {{
          width: 1080px; height: 1350px; position: relative; color: #FFFFFF;
          background: url('{scene_uri}') center/cover no-repeat;
        }}
        .veil {{
          position: absolute; inset: 0;
          background: radial-gradient(circle at 50% 48%, rgba(8,14,26,0.12) 0%, rgba(6,10,18,0.56) 100%);
        }}
        .vtxt {{
          position: absolute; top: 175px; bottom: 150px; z-index: 3;
          font-family: 'Anton', 'Montserrat', sans-serif; font-size: 158px; line-height: 0.9;
          letter-spacing: 5px; text-transform: uppercase;
          display: flex; align-items: center; justify-content: center;
          user-select: none;
        }}
        .vleft {{
          left: 34px; writing-mode: vertical-rl; transform: rotate(180deg);
          color: #FFD000; text-shadow: 0 12px 30px rgba(0,0,0,0.65);
        }}
        .vright {{
          right: 74px; writing-mode: vertical-rl;
          color: rgba(255,255,255,0.92); -webkit-text-stroke: 2px rgba(255,208,0,0.35);
          text-shadow: 0 12px 30px rgba(0,0,0,0.65);
        }}
        .vcard {{
          position: absolute; left: 50%; top: 185px; transform: translateX(-52%); z-index: 4;
          width: 470px; height: 970px; border-radius: 42px;
          background: linear-gradient(180deg, rgba(255,255,255,0.97) 0%, rgba(244,246,250,0.95) 100%);
          border: 6px solid rgba(255,255,255,0.32);
          box-shadow: 0 36px 75px rgba(0,0,0,0.72);
          display: flex; flex-direction: column; justify-content: space-between; align-items: center;
          padding: 34px 28px 30px; text-align: center; color: #0F172A;
        }}
        .vc-pill {{
          background: #0F172A; color: #FFD000; font-family: 'Montserrat', sans-serif;
          font-weight: 900; font-size: 16px; padding: 10px 22px; border-radius: 999px; letter-spacing: 1px;
        }}
        .vc-name {{
          font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 32px; line-height: 1.08;
          color: #0F172A; margin-top: 12px;
        }}
        .vc-bottom {{ width: 100%; display: flex; flex-direction: column; gap: 10px; }}
        .vc-hook {{ font-size: 19px; font-weight: 700; color: #334155; line-height: 1.28; }}
        .vc-ben {{
          background: #0F172A; color: #FFFFFF; font-size: 16px; font-weight: 700;
          padding: 12px 16px; border-radius: 14px;
        }}
        .prod-pop {{
          position: absolute; left: 50%; top: 385px; transform: translateX(-52%); z-index: 7;
          width: 600px; height: 550px; display: flex; align-items: center; justify-content: center;
          pointer-events: none;
        }}
        .prod-pop img {{
          max-width: 100%; max-height: 100%; object-fit: contain;
          filter: drop-shadow(0 32px 44px rgba(0,0,0,0.68));
        }}
        .blur-orb {{
          position: absolute; border-radius: 50%; filter: blur(8px); z-index: 8; pointer-events: none;
        }}
        .bo1 {{ width: 74px; height: 74px; left: 26px; bottom: 165px; background: radial-gradient(circle, #FFD000 0%, #E31818 100%); opacity: 0.72; }}
        .bo2 {{ width: 56px; height: 56px; right: 78px; top: 155px; background: radial-gradient(circle, #38BDF8 0%, #1D4ED8 100%); opacity: 0.68; }}
        </style></head><body>
          <div class="veil"></div>
          <div class="vtxt vleft">{keyword}</div>
          <div class="vtxt vright">{keyword}</div>
          <div class="vcard">
            <div>
              <div class="vc-pill">{cat}</div>
              <div class="vc-name">{pname}</div>
            </div>
            <div class="vc-bottom">
              <div class="vc-hook">{headline}</div>
              <div class="vc-ben">✓ {b1}</div>
            </div>
          </div>
          <div class="prod-pop"><img src="{prod_uri}" alt="{pname}"></div>
          <div class="blur-orb bo1"></div>
          <div class="blur-orb bo2"></div>
        </body></html>"""

    # D3. DARK EPIC CINEMA STORM (Inspirado en BetelFlex & Inyect-100: CGI dramático full-bleed + tipografía gigante detrás del envase)
    elif tpl == "dark_epic_cinema_storm":
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
        {COMMON_FONTS_CSS}
        body {{
          width: 1080px; height: 1350px; position: relative; color: #FFFFFF;
          background: url('{scene_uri}') center/cover no-repeat;
        }}
        .veil {{
          position: absolute; inset: 0;
          background: linear-gradient(180deg, rgba(6,10,20,0.72) 0%, rgba(6,10,20,0.14) 36%, rgba(6,10,20,0.14) 68%, rgba(6,10,20,0.86) 100%);
        }}
        .giant-bg {{
          position: absolute; top: 185px; left: 30px; right: 64px; z-index: 3; text-align: center;
          font-family: 'Anton', 'Montserrat', sans-serif; font-size: {kw_size + 14}px; line-height: 0.92;
          letter-spacing: 3px; text-transform: uppercase;
          background: linear-gradient(180deg, #FFFFFF 15%, rgba(255,208,0,0.92) 95%);
          -webkit-background-clip: text; -webkit-text-fill-color: transparent;
          filter: drop-shadow(0 14px 30px rgba(0,0,0,0.75));
        }}
        .sub-title {{
          position: absolute; top: 360px; left: 46px; right: 76px; z-index: 4; text-align: center;
          font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: {tsize - 6}px;
          color: #FFFFFF; text-shadow: 0 6px 22px rgba(0,0,0,0.9);
        }}
        .hero-prod {{
          position: absolute; left: 50%; bottom: 255px; transform: translateX(-52%); z-index: 6;
          width: 630px; height: 670px; display: flex; align-items: flex-end; justify-content: center;
        }}
        .hero-prod img {{
          max-width: 100%; max-height: 650px; object-fit: contain;
          filter: drop-shadow(0 38px 50px rgba(0,0,0,0.88));
        }}
        .chips {{
          position: absolute; left: 36px; right: 64px; bottom: 126px; z-index: 7;
          display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px;
        }}
        .chip {{
          background: rgba(8,14,26,0.74); border: 1px solid rgba(255,208,0,0.42);
          backdrop-filter: blur(10px); border-radius: 16px; padding: 13px 14px;
          font-size: 16.5px; font-weight: 700; line-height: 1.24; text-align: center;
        }}
        .chip span {{ color: #FFD000; font-weight: 900; }}
        </style></head><body>
          <div class="veil"></div>
          <div class="giant-bg">{keyword}</div>
          <div class="sub-title">{pname}</div>
          <div class="hero-prod"><img src="{prod_uri}" alt="{pname}"></div>
          <div class="chips">
            <div class="chip"><span>✦</span> {b1}</div>
            <div class="chip"><span>✦</span> {b2}</div>
            <div class="chip"><span>✦</span> {b3}</div>
          </div>
        </body></html>"""

    # D4. DARK 3D PERSPECTIVE BURST (Inspirado en CHICKEN FRIED versión nocturna: túnel 3D tipográfico + producto emergiendo)
    elif tpl == "dark_neon_showcase_grid":
        main_body = f"""
        <div style="position:relative;z-index:4;padding:96px 56px 110px;height:100%;display:flex;flex-direction:column;justify-content:space-between;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="padding:10px 22px;border-radius:999px;background:rgba(56,189,248,0.18);border:1px solid #38bdf8;color:#e0f2fe;font-weight:900;font-size:18px;letter-spacing:1.4px;">{cat_txt}</span>
            <span style="padding:10px 20px;border-radius:999px;background:rgba(255,255,255,0.10);color:#fde68a;font-weight:800;font-size:17px;">{promo_txt}</span>
          </div>
          <div style="text-align:center;margin:10px 0;">
            <div style="font-size:66px;font-weight:900;line-height:1.02;color:#ffffff;text-shadow:0 8px 30px rgba(0,0,0,0.75);letter-spacing:-1px;">{title_txt}</div>
            <div style="margin-top:14px;font-size:26px;font-weight:700;color:#7dd3fc;">{sub_txt}</div>
          </div>
          <div style="display:flex;align-items:center;gap:28px;background:rgba(10,16,28,0.76);border:1px solid rgba(56,189,248,0.38);border-radius:28px;padding:24px 28px;">
            <img src="{prod_uri}" style="width:420px;height:470px;object-fit:contain;filter:drop-shadow(0 24px 36px rgba(0,0,0,0.85));" />
            <div style="flex:1;display:flex;flex-direction:column;gap:14px;">
              {''.join(f'<div style="padding:12px 16px;border-left:4px solid #38bdf8;background:rgba(255,255,255,0.06);border-radius:0 12px 12px 0;color:#f8fafc;font-size:22px;font-weight:700;">✓ {b}</div>' for b in bullets[:3])}
            </div>
          </div>
        </div>
        """
    elif tpl == "light_minimal_atelier_frame":
        main_body = f"""
        <div style="position:relative;z-index:4;padding:92px 54px 110px;height:100%;display:flex;flex-direction:column;justify-content:space-between;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="padding:10px 22px;border-radius:999px;background:#0f766e;color:#ffffff;font-weight:900;font-size:18px;letter-spacing:1.2px;">{cat_txt}</span>
            <span style="padding:10px 20px;border-radius:999px;background:#ffffff;border:1.5px solid #0f766e;color:#0f5132;font-weight:800;font-size:17px;">{promo_txt}</span>
          </div>
          <div style="background:rgba(255,255,255,0.92);border:2px solid rgba(15,118,110,0.22);border-radius:32px;padding:30px 34px;box-shadow:0 24px 50px rgba(15,23,42,0.12);text-align:center;">
            <div style="font-size:62px;font-weight:900;line-height:1.04;color:#0f172a;letter-spacing:-1px;">{title_txt}</div>
            <div style="margin-top:10px;font-size:25px;font-weight:700;color:#0f766e;">{sub_txt}</div>
            <img src="{prod_uri}" style="width:480px;height:470px;object-fit:contain;margin:16px auto 8px;display:block;filter:drop-shadow(0 22px 30px rgba(15,23,42,0.22));" />
            <div style="display:flex;justify-content:center;gap:12px;flex-wrap:wrap;margin-top:8px;">
              {''.join(f'<span style="padding:9px 16px;border-radius:999px;background:#f0fdfa;border:1px solid #99f6e4;color:#115e59;font-size:20px;font-weight:800;">✓ {b}</span>' for b in bullets[:3])}
            </div>
          </div>
        </div>
        """
    elif tpl == "dark_3d_perspective_burst":
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
        {COMMON_FONTS_CSS}
        body {{
          width: 1080px; height: 1350px; position: relative; color: #FFFFFF;
          background: url('{scene_uri}') center/cover no-repeat;
        }}
        .veil {{
          position: absolute; inset: 0;
          background: radial-gradient(circle at 50% 52%, rgba(8,14,26,0.25) 0%, rgba(6,10,18,0.85) 100%);
        }}
        .top-title {{
          position: absolute; top: 146px; left: 40px; right: 72px; z-index: 5; text-align: center;
        }}
        .top-title .k {{
          font-family: 'Anton', 'Montserrat', sans-serif; font-size: 86px; line-height: 0.95;
          letter-spacing: 2px; color: #FFD000; text-shadow: 0 10px 26px rgba(0,0,0,0.8);
        }}
        .top-title .p {{
          font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 26px; margin-top: 8px;
          color: #FFFFFF; text-shadow: 0 4px 16px rgba(0,0,0,0.85);
        }}
        .tunnel {{
          position: absolute; top: 320px; left: 0; right: 34px; height: 740px; z-index: 3;
          display: flex; justify-content: space-between; align-items: center; perspective: 720px;
          pointer-events: none; overflow: hidden;
        }}
        .wing {{
          width: 440px; display: flex; flex-direction: column; gap: 6px;
          font-family: 'Anton', 'Montserrat', sans-serif; font-size: 112px; line-height: 0.94;
          text-transform: uppercase; color: rgba(255,208,0,0.85);
          text-shadow: 0 8px 24px rgba(0,0,0,0.65);
        }}
        .w-l {{ transform: rotateY(34deg) translateX(-18px); text-align: left; }}
        .w-r {{ transform: rotateY(-34deg) translateX(18px); text-align: right; color: rgba(255,255,255,0.88); }}
        .prod-burst {{
          position: absolute; left: 50%; top: 365px; transform: translateX(-52%); z-index: 7;
          width: 600px; height: 670px; display: flex; align-items: center; justify-content: center;
        }}
        .prod-burst img {{
          max-width: 100%; max-height: 100%; object-fit: contain;
          filter: drop-shadow(0 38px 52px rgba(0,0,0,0.88));
        }}
        .benefit-bar {{
          position: absolute; left: 46px; right: 76px; bottom: 126px; z-index: 8;
          background: rgba(227,24,24,0.92); color: #FFFFFF; border-radius: 18px;
          padding: 15px 24px; text-align: center; font-family: 'Montserrat', sans-serif;
          font-weight: 800; font-size: 20px; box-shadow: 0 14px 30px rgba(0,0,0,0.45);
        }}
        </style></head><body>
          <div class="veil"></div>
          <div class="top-title">
            <div class="k">{keyword}</div>
            <div class="p">{pname} • {cat}</div>
          </div>
          <div class="tunnel">
            <div class="wing w-l"><div>{keyword}</div><div>{keyword}</div><div>{keyword}</div><div>{keyword}</div></div>
            <div class="wing w-r"><div>{keyword}</div><div>{keyword}</div><div>{keyword}</div><div>{keyword}</div></div>
          </div>
          <div class="prod-burst"><img src="{prod_uri}" alt="{pname}"></div>
          <div class="benefit-bar">★ {headline} — {b1}</div>
        </body></html>"""

    # =========================================================================
    # 4 PLANTILLAS LUMINOSAS (LIGHT CHECKERBOARD TILES — SIN FONDOS PLANOS)
    # =========================================================================

    # L1. LIGHT GIANT STACKED 3D (Inspirado en ONION RING / STACKED BURGERS: CGI luminoso + tipografía gigante apilada detrás del envase)
    elif tpl == "light_giant_stacked_3d":
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
        {COMMON_FONTS_CSS}
        body {{
          width: 1080px; height: 1350px; position: relative; color: #0F172A;
          background: url('{scene_uri}') center/cover no-repeat;
        }}
        .veil {{
          position: absolute; inset: 0;
          background: linear-gradient(180deg, rgba(255,255,255,0.62) 0%, rgba(255,255,255,0.22) 38%, rgba(255,255,255,0.18) 72%, rgba(255,255,255,0.72) 100%);
        }}
        .stack-type {{
          position: absolute; top: 155px; left: 26px; right: 58px; z-index: 3;
          display: flex; flex-direction: column; align-items: center; gap: 2px;
          font-family: 'Anton', 'Montserrat', sans-serif; font-size: {kw_size + 10}px; line-height: 0.96;
          letter-spacing: 2px; text-transform: uppercase; user-select: none;
        }}
        .st-solid {{ color: #0F3D2E; text-shadow: 0 8px 22px rgba(255,255,255,0.75); }}
        .st-red {{ color: #C81E1E; text-shadow: 0 8px 22px rgba(255,255,255,0.75); }}
        .st-outline {{ color: transparent; -webkit-text-stroke: 3.5px rgba(15,61,46,0.75); }}
        .prod-front {{
          position: absolute; left: 50%; top: 300px; transform: translateX(-52%); z-index: 6;
          width: 640px; height: 700px; display: flex; align-items: center; justify-content: center;
        }}
        .prod-front img {{
          max-width: 100%; max-height: 100%; object-fit: contain;
          filter: drop-shadow(0 34px 44px rgba(15,23,42,0.48));
        }}
        .info-ribbon {{
          position: absolute; left: 36px; right: 64px; bottom: 124px; z-index: 8;
          background: rgba(255,255,255,0.92); border: 2px solid #0F3D2E;
          backdrop-filter: blur(10px); border-radius: 20px; padding: 14px 24px;
          display: flex; justify-content: space-between; align-items: center; gap: 18px;
          box-shadow: 0 14px 30px rgba(15,23,42,0.14);
        }}
        .ir-name {{ font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 24px; color: #0F172A; }}
        .ir-sub {{ font-size: 16.5px; font-weight: 700; color: #334155; margin-top: 2px; }}
        .ir-tag {{
          flex-shrink: 0; background: #0F3D2E; color: #FFD000; font-family: 'Montserrat', sans-serif;
          font-weight: 900; font-size: 15px; padding: 10px 18px; border-radius: 999px;
        }}
        .fg-splash {{
          position: absolute; border-radius: 50%; filter: blur(6px); z-index: 9; pointer-events: none;
        }}
        .fs1 {{ width: 68px; height: 68px; left: 22px; top: 580px; background: radial-gradient(circle, #FFD000 0%, #E31818 100%); opacity: 0.72; }}
        .fs2 {{ width: 54px; height: 54px; right: 72px; top: 380px; background: radial-gradient(circle, #10B981 0%, #0F3D2E 100%); opacity: 0.68; }}
        </style></head><body>
          <div class="veil"></div>
          <div class="stack-type">
            <div class="st-solid">{keyword}</div>
            <div class="st-outline">{keyword}</div>
            <div class="st-red">{keyword}</div>
            <div class="st-outline">{keyword}</div>
            <div class="st-solid">{keyword}</div>
          </div>
          <div class="prod-front"><img src="{prod_uri}" alt="{pname}"></div>
          <div class="info-ribbon">
            <div>
              <div class="ir-name">{pname}</div>
              <div class="ir-sub">✓ {b1}</div>
            </div>
            <div class="ir-tag">{cat}</div>
          </div>
          <div class="fg-splash fs1"></div>
          <div class="fg-splash fs2"></div>
        </body></html>"""

    # L2. LIGHT 3D TUNNEL PERSPECTIVE (Inspirado en CHICKEN FRIED sobre fondo CGI luminoso!)
    elif tpl == "light_3d_tunnel_perspective":
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
        {COMMON_FONTS_CSS}
        body {{
          width: 1080px; height: 1350px; position: relative; color: #0F172A;
          background: url('{scene_uri}') center/cover no-repeat;
        }}
        .veil {{
          position: absolute; inset: 0;
          background: linear-gradient(180deg, rgba(255,255,255,0.68) 0%, rgba(255,255,255,0.18) 45%, rgba(255,255,255,0.62) 100%);
        }}
        .head {{
          position: absolute; top: 146px; left: 36px; right: 68px; z-index: 6; text-align: center;
        }}
        .head .big {{
          font-family: 'Anton', 'Montserrat', sans-serif; font-size: 92px; line-height: 0.94;
          letter-spacing: 2px; color: #0F172A; text-shadow: 0 6px 18px rgba(255,255,255,0.85);
        }}
        .head .sub {{
          display: inline-block; margin-top: 8px; background: #E31818; color: #FFFFFF;
          font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 19px;
          padding: 8px 22px; border-radius: 999px;
        }}
        .tunnel {{
          position: absolute; top: 315px; left: 0; right: 34px; height: 730px; z-index: 3;
          display: flex; justify-content: space-between; align-items: center; perspective: 680px;
          pointer-events: none; overflow: hidden;
        }}
        .wing {{
          width: 450px; display: flex; flex-direction: column; gap: 6px;
          font-family: 'Anton', 'Montserrat', sans-serif; font-size: 112px; line-height: 0.93;
          text-transform: uppercase;
        }}
        .w-l {{ transform: rotateY(34deg) translateX(-16px); text-align: left; color: rgba(21,128,61,0.86); }}
        .w-r {{ transform: rotateY(-34deg) translateX(16px); text-align: right; color: rgba(200,30,30,0.82); }}
        .prod-burst {{
          position: absolute; left: 50%; top: 350px; transform: translateX(-52%); z-index: 7;
          width: 620px; height: 690px; display: flex; align-items: center; justify-content: center;
        }}
        .prod-burst img {{
          max-width: 100%; max-height: 100%; object-fit: contain;
          filter: drop-shadow(0 36px 46px rgba(15,23,42,0.5));
        }}
        .pill-row {{
          position: absolute; left: 36px; right: 64px; bottom: 124px; z-index: 8;
          display: grid; grid-template-columns: 1fr 1fr; gap: 14px;
        }}
        .p-card {{
          background: rgba(255,255,255,0.92); border-left: 6px solid #15803D;
          border-radius: 14px; padding: 13px 16px; font-size: 17px; font-weight: 700; color: #0F172A;
          box-shadow: 0 10px 24px rgba(15,23,42,0.12);
        }}
        .p-card.c2 {{ border-left-color: #E31818; }}
        </style></head><body>
          <div class="veil"></div>
          <div class="head">
            <div class="big">{keyword}</div>
            <div class="sub">{pname}</div>
          </div>
          <div class="tunnel">
            <div class="wing w-l"><div>{keyword}</div><div>{keyword}</div><div>{keyword}</div><div>{keyword}</div></div>
            <div class="wing w-r"><div>{keyword}</div><div>{keyword}</div><div>{keyword}</div><div>{keyword}</div></div>
          </div>
          <div class="prod-burst"><img src="{prod_uri}" alt="{pname}"></div>
          <div class="pill-row">
            <div class="p-card">✓ {b1}</div>
            <div class="p-card c2">✓ {b2}</div>
          </div>
        </body></html>"""

    # L3. LIGHT EDITORIAL CARD POP (Inspirado en NOODLE/FRIED RICE invertido: fondo CGI luminoso + tarjeta oscura flotante + texto vertical)
    elif tpl == "light_editorial_card_pop":
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
        {COMMON_FONTS_CSS}
        body {{
          width: 1080px; height: 1350px; position: relative; color: #0F172A;
          background: url('{scene_uri}') center/cover no-repeat;
        }}
        .veil {{
          position: absolute; inset: 0;
          background: linear-gradient(160deg, rgba(255,255,255,0.82) 0%, rgba(255,255,255,0.52) 50%, rgba(255,255,255,0.84) 100%);
        }}
        .vtxt {{
          position: absolute; top: 185px; bottom: 150px; z-index: 3;
          font-family: 'Anton', 'Montserrat', sans-serif; font-size: 152px; line-height: 0.9;
          letter-spacing: 5px; text-transform: uppercase;
          display: flex; align-items: center; justify-content: center;
        }}
        .vleft {{
          left: 34px; writing-mode: vertical-rl; transform: rotate(180deg);
          color: rgba(15,23,42,0.85); text-shadow: 0 8px 22px rgba(255,255,255,0.92);
        }}
        .vright {{
          right: 74px; writing-mode: vertical-rl;
          color: #C81E1E; text-shadow: 0 8px 22px rgba(255,255,255,0.92);
        }}
        .dark-card {{
          position: absolute; left: 50%; top: 185px; transform: translateX(-52%); z-index: 4;
          width: 490px; height: 970px; border-radius: 40px;
          background: linear-gradient(180deg, rgba(255,255,255,0.96) 0%, rgba(248,244,236,0.94) 100%);
          border: 4px solid rgba(15,118,110,0.42);
          box-shadow: 0 28px 60px rgba(15,23,42,0.18);
          display: flex; flex-direction: column; justify-content: space-between; align-items: center;
          padding: 34px 28px 30px; text-align: center; color: #0F172A;
        }}
        .dc-cat {{
          background: #0F5132; color: #FFFFFF; font-family: 'Montserrat', sans-serif;
          font-weight: 900; font-size: 15px; padding: 9px 20px; border-radius: 999px;
        }}
        .dc-name {{
          font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 32px; line-height: 1.08;
          color: #0F172A; margin-top: 12px;
        }}
        .dc-bottom {{ width: 100%; display: flex; flex-direction: column; gap: 10px; }}
        .dc-hook {{ font-size: 18px; font-weight: 800; color: #B91C1C; line-height: 1.28; }}
        .dc-ben {{
          background: rgba(15,118,110,0.09); border: 1.5px solid rgba(15,118,110,0.28);
          color: #0F172A; font-size: 16px; font-weight: 700; padding: 12px 14px; border-radius: 14px;
        }}
        .prod-pop {{
          position: absolute; left: 50%; top: 385px; transform: translateX(-52%); z-index: 7;
          width: 600px; height: 550px; display: flex; align-items: center; justify-content: center;
        }}
        .prod-pop img {{
          max-width: 100%; max-height: 100%; object-fit: contain;
          filter: drop-shadow(0 26px 38px rgba(15,23,42,0.34));
        }}
        </style></head><body>
          <div class="veil"></div>
          <div class="vtxt vleft">{keyword}</div>
          <div class="vtxt vright">{keyword}</div>
          <div class="dark-card">
            <div>
              <div class="dc-cat">{cat}</div>
              <div class="dc-name">{pname}</div>
            </div>
            <div class="dc-bottom">
              <div class="dc-hook">{headline}</div>
              <div class="dc-ben">✓ {b1}</div>
            </div>
          </div>
          <div class="prod-pop"><img src="{prod_uri}" alt="{pname}"></div>
        </body></html>"""

    # L4. LIGHT HUD CLEAN GALLERY (Contraparte luminosa de Blinda-Grietas: CGI luminoso + líneas conectoras técnicas oscuras/doradas)
    else:
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
        {COMMON_FONTS_CSS}
        body {{
          width: 1080px; height: 1350px; position: relative; color: #0F172A;
          background: url('{scene_uri}') center/cover no-repeat;
        }}
        .veil {{
          position: absolute; inset: 0;
          background: linear-gradient(180deg, rgba(255,255,255,0.68) 0%, rgba(255,255,255,0.16) 34%, rgba(255,255,255,0.14) 70%, rgba(255,255,255,0.74) 100%);
        }}
        .head {{
          position: absolute; top: 146px; left: 44px; right: 78px; z-index: 5; text-align: center;
        }}
        .cat {{
          display: inline-block; color: #B91C1C; font-family: 'Montserrat', sans-serif;
          font-weight: 900; font-size: 18px; letter-spacing: 3px; text-transform: uppercase;
        }}
        .pname {{
          font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: {tsize + 4}px;
          line-height: 1.03; margin-top: 6px; color: #0F172A;
          text-shadow: 0 6px 20px rgba(255,255,255,0.85);
        }}
        .prod-stage {{
          position: absolute; left: 50%; bottom: 135px; transform: translateX(-52%); z-index: 6;
          width: 580px; height: 670px; display: flex; align-items: flex-end; justify-content: center;
        }}
        .prod-stage img {{
          max-width: 100%; max-height: 640px; object-fit: contain;
          filter: drop-shadow(0 32px 44px rgba(15,23,42,0.44));
        }}
        .hud-svg {{ position: absolute; inset: 0; width: 1080px; height: 1350px; z-index: 7; pointer-events: none; }}
        .hud-card {{
          position: absolute; z-index: 8; width: 315px;
          background: rgba(15, 23, 42, 0.88); border: 1.5px solid #C89B3C;
          backdrop-filter: blur(10px); padding: 16px 18px; border-radius: 12px; color: #FFFFFF;
          box-shadow: 0 14px 32px rgba(15,23,42,0.28);
        }}
        .hud-tag {{
          font-family: 'Montserrat', sans-serif; font-size: 13px; font-weight: 900;
          letter-spacing: 1.6px; color: #FFD000; margin-bottom: 6px; text-transform: uppercase;
        }}
        .hud-txt {{ font-size: 17.5px; font-weight: 700; line-height: 1.28; }}
        .h1 {{ top: 350px; left: 36px; }}
        .h2 {{ top: 370px; right: 70px; }}
        .h3 {{ top: 830px; left: 36px; width: 340px; background: rgba(255,255,255,0.94); color: #0F172A; border: 2px solid #0F172A; }}
        .h3 .hud-tag {{ color: #E31818; }}
        </style></head><body>
          <div class="veil"></div>
          <div class="head">
            <div class="cat">◆ FICHA TÉCNICA • {cat} ◆</div>
            <div class="pname">{pname}</div>
          </div>
          <div class="prod-stage"><img src="{prod_uri}" alt="{pname}"></div>
          <svg class="hud-svg" viewBox="0 0 1080 1350" fill="none">
            <polyline points="351,425 430,425 468,530" stroke="#0F172A" stroke-width="2.6"/>
            <circle cx="468" cy="530" r="6.5" fill="#E31818"/>
            <polyline points="695,455 628,455 595,555" stroke="#0F172A" stroke-width="2.6"/>
            <circle cx="595" cy="555" r="6.5" fill="#E31818"/>
            <polyline points="376,900 442,900 475,830" stroke="#0F172A" stroke-width="2.6"/>
            <circle cx="475" cy="830" r="6.5" fill="#C89B3C"/>
          </svg>
          <div class="hud-card h1"><div class="hud-tag">01 // CALIDAD PREMIUM</div><div class="hud-txt">{b1}</div></div>
          <div class="hud-card h2"><div class="hud-tag">02 // ACABADO SUPERIOR</div><div class="hud-txt">{b2}</div></div>
          <div class="hud-card h3"><div class="hud-tag">03 // ALTO RENDIMIENTO</div><div class="hud-txt">{b3}</div></div>
        </body></html>"""


def build_story_html(pkg: dict) -> str:
    """Historia vertical 1080x1920 con escena CGI real, tipografía 3D gigante, firma RIF/Síguenos y temporada."""
    from copywriter import get_season_theme

    season = pkg.get("season") or get_season_theme()
    season_id = season.get("id", "navidad")
    tpl = pkg.get("design_template") or DEFAULT_SLOT_TEMPLATES.get(pkg.get("slot_index", 1), "light_giant_stacked_3d")
    is_light = tpl.startswith("light_") or pkg.get("grid_polarity") == "light"

    prod = pkg["product"]
    st = pkg["story"]
    c = pkg["flyer_design_copy"]
    logo_uri = img_to_data_uri(
        (LOGO_TRANSPARENT_PATH if LOGO_TRANSPARENT_PATH.exists() else LOGO_BORDER_PATH)
        if is_light
        else (LOGO_BORDER_PATH if LOGO_BORDER_PATH.exists() else LOGO_PATH)
    )
    prod_uri = img_to_data_uri(prod["local_images"][0])
    scene_uri = _resolve_scene_uri(pkg, is_light=is_light)
    keyword = esc(_hero_keyword(c["product_name"]))
    ink = "#0F172A" if is_light else "#FFFFFF"
    veil_top = "rgba(255,255,255,0.72)" if is_light else "rgba(8,14,26,0.82)"
    veil_mid = "rgba(255,255,255,0.18)" if is_light else "rgba(8,14,26,0.34)"
    chip_bg = "#0F172A" if is_light else "#FFD000"
    chip_ink = "#FFD000" if is_light else "#0F172A"
    seas_css, seas_html = _seasonal_layer(season_id, is_light=is_light)

    raw = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    {COMMON_FONTS_CSS}
    body {{
      width: 1080px; height: 1920px; position: relative; color: {ink};
      background: url('{scene_uri}') center/cover no-repeat;
      display: flex; flex-direction: column; justify-content: space-between;
      padding: 205px 62px 225px 62px; text-align: center;
    }}
    .veil {{
      position: absolute; inset: 0;
      background: linear-gradient(180deg, {veil_top} 0%, {veil_mid} 48%, {veil_top} 100%);
    }}
    .giant-word {{
      position: absolute; top: 580px; left: 20px; right: 20px; z-index: 1;
      font-family: 'Anton', 'Montserrat', sans-serif; font-size: 196px; line-height: 0.9;
      letter-spacing: 4px; text-transform: uppercase;
      color: {'rgba(15,23,42,0.14)' if is_light else 'rgba(255,208,0,0.22)'};
      user-select: none;
    }}
    .z {{ position: relative; z-index: 3; }}
    .rif {{
      position: absolute; top: 155px; left: 62px; z-index: 5; font-size: 19px; font-weight: 700;
      letter-spacing: 1.2px; opacity: 0.85;
    }}
    .logo-top {{ display: flex; flex-direction: column; align-items: center; gap: 12px; }}
    .logo-top img {{ height: 102px; filter: drop-shadow(0 8px 20px rgba(0,0,0,{'0.18' if is_light else '0.55'})); }}
    .season-pill {{
      display: inline-block; background: #E31818; color: #FFFFFF;
      font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 17px;
      padding: 9px 22px; border-radius: 999px; letter-spacing: 0.8px;
    }}
    .question-chip {{
      background: {chip_bg}; color: {chip_ink}; font-family: 'Montserrat', sans-serif;
      font-weight: 900; font-size: 34px; line-height: 1.18;
      padding: 22px 30px; border-radius: 26px;
      box-shadow: 0 18px 36px rgba(0,0,0,0.28);
    }}
    .hero-stage {{ display: flex; flex-direction: column; align-items: center; gap: 18px; }}
    .hero-stage img {{
      height: 570px; max-width: 82%; object-fit: contain;
      filter: drop-shadow(0 32px 46px rgba(0,0,0,0.62));
    }}
    .info-glass {{
      background: rgba(15,23,42,0.88); color: #FFFFFF; border: 1.5px solid rgba(255,208,0,0.45);
      backdrop-filter: blur(12px); border-radius: 28px; padding: 24px 28px; width: 100%;
    }}
    .pname {{ font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 36px; line-height: 1.1; margin-bottom: 8px; }}
    .pben {{ font-size: 23px; font-weight: 600; color: rgba(255,255,255,0.92); line-height: 1.3; }}
    .cta-stack {{ display: flex; flex-direction: column; gap: 14px; }}
    .wa-btn {{
      background: #25D366; color: #052611; font-family: 'Montserrat', sans-serif;
      font-weight: 900; font-size: 30px; padding: 24px 28px; border-radius: 24px;
      box-shadow: 0 18px 40px rgba(37,211,102,0.4);
    }}
    .wa-sub {{ font-size: 22px; font-weight: 800; color: {ink}; letter-spacing: 0.4px; }}
    </style></head><body>
      <div class="veil"></div>
      <div class="giant-word">{keyword}</div>
      <div class="rif">{BRAND_RIF}</div>
      <div class="z logo-top">
        <img src="{logo_uri}" alt="Betel Colores">
        <div class="season-pill">{esc(season.get('badge', c['sub_badge']))}</div>
      </div>
      <div class="z question-chip">{esc(st['question'])}</div>
      <div class="z hero-stage">
        <img src="{prod_uri}" alt="{esc(c['product_name'])}">
        <div class="info-glass">
          <div class="pname">{esc(c['product_name'])}</div>
          <div class="pben">✅ {esc(st['benefit_highlight'])}</div>
        </div>
      </div>
      <div class="z cta-stack">
        <div class="wa-btn">💬 ASESORÍA GRATIS: {esc(c['whatsapp'])}</div>
        <div class="wa-sub">🌐 www.{esc(c['website'])} • 🚚 Delivery GRATIS Maracay</div>
      </div>
    </body></html>"""
    return _inject_layers(raw, seas_css, seas_html)


def build_video_scene_html(video_pkg: dict, scene: dict) -> str:
    """Renderiza cada escena (1080x1920) del video tutorial diario para el hogar."""
    prod = video_pkg["product"]
    logo_uri = img_to_data_uri(LOGO_PATH)
    prod_uri = img_to_data_uri(prod["local_images"][0])
    sid = scene["id"]

    # Barra de progreso de 5 segmentos arriba
    prog = "".join(
        f'<div class="seg {"on" if i <= sid else ""}"></div>' for i in range(1, 6)
    )

    if sid == 1:
        body_inner = f"""
        <div class="pill-alert">🚨 SOLUCIÓN PARA TU HOGAR</div>
        <div class="hero-q">{esc(scene['title'])}</div>
        <div class="sub-line">{esc(scene['subtitle'])}</div>
        <div class="teaser-box">
          <img src="{prod_uri}" alt="{esc(prod['name'])}">
          <div class="teaser-tag">¡MIRA CÓMO SOLUCIONARLO HOY! 👇</div>
        </div>
        """
    elif sid == 2:
        body_inner = f"""
        <div class="pill-gold">✨ PRODUCTO DEL DÍA • BETEL COLORES</div>
        <div class="prod-stage">
          <img src="{prod_uri}" alt="{esc(prod['name'])}">
        </div>
        <div class="prod-title">{esc(scene['title'])}</div>
        <div class="sol-box">{esc(scene['subtitle'])}</div>
        """
    elif sid == 3:
        steps_html = "".join(
            f"""<div class="step-card">
              <div class="step-num">{esc(s['num'])}</div>
              <div class="step-txt">
                <div class="st-t">{esc(s['title'])}</div>
                <div class="st-d">{esc(s['detail'])}</div>
              </div>
            </div>"""
            for s in scene["steps"]
        )
        body_inner = f"""
        <div class="pill-gold">🛠️ GUÍA PRÁCTICA EN CASA</div>
        <div class="section-h">{esc(scene['title'])}</div>
        <div class="mini-prod">
          <img src="{prod_uri}" alt="{esc(prod['name'])}">
          <div>
            <small>PRODUCTO EN USO</small>
            <strong>{esc(prod['name'])}</strong>
          </div>
        </div>
        <div class="steps-wrap">{steps_html}</div>
        """
    elif sid == 4:
        bens_html = "".join(
            f'<div class="ben-card"><span class="ok">✅</span><span>{esc(b)}</span></div>'
            for b in scene["benefits"]
        )
        body_inner = f"""
        <div class="pill-green">🏠 BENEFICIOS PARA TU HOGAR</div>
        <div class="section-h">¿POR QUÉ USARLO?</div>
        <div class="bens-wrap">{bens_html}</div>
        <div class="mini-prod">
          <img src="{prod_uri}" alt="{esc(prod['name'])}">
          <div>
            <small>DISPONIBLE EN BETEL COLORES</small>
            <strong>{esc(prod['name'])}</strong>
          </div>
        </div>
        """
    else:
        body_inner = f"""
        <div class="logo-big"><img src="{logo_uri}" alt="Betel Colores"></div>
        <div class="cta-h">¿NO SABES CUÁNTO NECESITAS PARA TU HOGAR?</div>
        <div class="cta-wa-card">
          <div class="cta-free">💬 ASESORÍA TÉCNICA 100% GRATIS</div>
          <div class="cta-phone">+58 414-297-2056</div>
          <div class="cta-hint">Escríbenos por WhatsApp ahora mismo</div>
        </div>
        <div class="cta-web-card">
          <div>🌐 VISITA NUESTRA TIENDA ONLINE</div>
          <strong>betelcolores.com</strong>
          <small>🚚 Delivery GRATIS en todo Maracay</small>
        </div>
        """

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    {COMMON_FONTS_CSS}
    body {{
      width: 1080px; height: 1920px;
      background: radial-gradient(circle at 50% 18%, #991B1B 0%, #141927 46%, #090C14 100%);
      color: #FFFFFF;
      display: flex; flex-direction: column; justify-content: space-between;
      padding: 130px 58px 230px 58px;
      position: relative;
    }}
    .top-meta {{
      display: flex; flex-direction: column; gap: 20px; align-items: center;
    }}
    .prog-bar {{ width: 100%; display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; }}
    .seg {{ height: 10px; border-radius: 99px; background: rgba(255,255,255,0.2); }}
    .seg.on {{ background: #FFD000; }}
    .brand-mini {{
      display: flex; align-items: center; justify-content: space-between; width: 100%;
    }}
    .brand-mini .b-logo {{ background: #FFF; padding: 8px 18px; border-radius: 14px; }}
    .brand-mini .b-logo img {{ height: 52px; }}
    .brand-mini .b-tag {{
      background: rgba(255,255,255,0.12); padding: 10px 20px; border-radius: 999px;
      font-weight: 800; font-size: 20px; color: #FFD000;
    }}
    .main {{
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      gap: 28px; flex: 1; text-align: center;
    }}
    .pill-alert {{
      background: #E31818; color: #FFF; font-family: 'Montserrat', sans-serif;
      font-weight: 900; font-size: 26px; padding: 14px 30px; border-radius: 999px;
      box-shadow: 0 12px 28px rgba(227,24,24,0.45);
    }}
    .pill-gold {{
      background: #FFD000; color: #111520; font-family: 'Montserrat', sans-serif;
      font-weight: 900; font-size: 25px; padding: 14px 30px; border-radius: 999px;
    }}
    .pill-green {{
      background: #25D366; color: #052611; font-family: 'Montserrat', sans-serif;
      font-weight: 900; font-size: 25px; padding: 14px 30px; border-radius: 999px;
    }}
    .hero-q {{
      font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 64px;
      line-height: 1.08; text-shadow: 0 8px 28px rgba(0,0,0,0.5);
    }}
    .sub-line {{ font-size: 32px; font-weight: 700; color: #FFD000; }}
    .teaser-box {{
      background: #FFFFFF; border-radius: 38px; padding: 28px; width: 760px;
      display: flex; flex-direction: column; align-items: center; gap: 18px;
      box-shadow: 0 28px 65px rgba(0,0,0,0.55);
    }}
    .teaser-box img {{ height: 480px; max-width: 100%; object-fit: contain; }}
    .teaser-tag {{
      background: #111520; color: #FFD000; font-weight: 900; font-size: 24px;
      padding: 14px 28px; border-radius: 16px; width: 100%;
    }}
    .prod-stage {{
      background: #FFFFFF; border-radius: 42px; padding: 34px; width: 760px; height: 640px;
      display: flex; align-items: center; justify-content: center;
      box-shadow: 0 30px 70px rgba(0,0,0,0.55), 0 0 0 6px #FFD000;
    }}
    .prod-stage img {{ max-width: 100%; max-height: 100%; object-fit: contain; }}
    .prod-title {{
      font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 52px;
      color: #FFD000; line-height: 1.1;
    }}
    .sol-box {{
      background: rgba(255,255,255,0.1); border: 2px solid rgba(255,255,255,0.2);
      border-radius: 26px; padding: 26px 32px; font-size: 31px; font-weight: 700; line-height: 1.3;
    }}
    .section-h {{
      font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 52px; line-height: 1.1;
    }}
    .mini-prod {{
      display: flex; align-items: center; gap: 24px; background: #FFFFFF; color: #111520;
      padding: 18px 28px; border-radius: 26px; width: 100%; text-align: left;
      box-shadow: 0 18px 40px rgba(0,0,0,0.4);
    }}
    .mini-prod img {{ height: 130px; width: 130px; object-fit: contain; flex-shrink: 0; }}
    .mini-prod small {{ display: block; font-size: 18px; font-weight: 800; color: #E31818; }}
    .mini-prod strong {{ font-family: 'Montserrat', sans-serif; font-size: 30px; font-weight: 900; }}
    .steps-wrap {{ display: flex; flex-direction: column; gap: 22px; width: 100%; text-align: left; }}
    .step-card {{
      display: flex; gap: 22px; align-items: flex-start;
      background: rgba(255,255,255,0.09); border: 2px solid rgba(255,208,0,0.35);
      border-radius: 26px; padding: 24px 26px;
    }}
    .step-num {{
      width: 74px; height: 74px; border-radius: 20px; background: #FFD000; color: #111520;
      font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 34px;
      display: flex; align-items: center; justify-content: center; flex-shrink: 0;
    }}
    .st-t {{ font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 25px; color: #FFD000; margin-bottom: 6px; }}
    .st-d {{ font-size: 25px; font-weight: 600; line-height: 1.3; color: #F3F4F6; }}
    .bens-wrap {{ display: flex; flex-direction: column; gap: 22px; width: 100%; text-align: left; }}
    .ben-card {{
      display: flex; gap: 20px; align-items: center;
      background: rgba(255,255,255,0.1); border-left: 8px solid #25D366;
      border-radius: 22px; padding: 26px 28px; font-size: 29px; font-weight: 700; line-height: 1.3;
    }}
    .ok {{ font-size: 34px; flex-shrink: 0; }}
    .logo-big {{
      background: #FFFFFF; padding: 24px 44px; border-radius: 34px;
      box-shadow: 0 24px 55px rgba(0,0,0,0.5);
    }}
    .logo-big img {{ height: 150px; }}
    .cta-h {{
      font-family: 'Montserrat', sans-serif; font-weight: 900; font-size: 46px; line-height: 1.12;
    }}
    .cta-wa-card {{
      background: #25D366; color: #062511; border-radius: 34px; padding: 34px 40px; width: 100%;
      box-shadow: 0 22px 50px rgba(37,211,102,0.45);
    }}
    .cta-free {{ font-size: 24px; font-weight: 900; letter-spacing: 0.6px; }}
    .cta-phone {{ font-family: 'Montserrat', sans-serif; font-size: 56px; font-weight: 900; margin: 8px 0; }}
    .cta-hint {{ font-size: 24px; font-weight: 800; }}
    .cta-web-card {{
      background: #FFFFFF; color: #111520; border-radius: 30px; padding: 28px 36px; width: 100%;
      display: flex; flex-direction: column; gap: 6px;
    }}
    .cta-web-card div {{ font-size: 20px; font-weight: 800; color: #E31818; }}
    .cta-web-card strong {{ font-family: 'Montserrat', sans-serif; font-size: 44px; font-weight: 900; }}
    .cta-web-card small {{ font-size: 23px; font-weight: 700; color: #374151; }}
    .caption-bar {{
      background: rgba(0,0,0,0.72); border: 2px solid rgba(255,208,0,0.65);
      border-radius: 22px; padding: 18px 26px; text-align: center;
      font-size: 26px; font-weight: 800; color: #FFFFFF;
    }}
    </style></head><body>
      <div class="top-meta">
        <div class="prog-bar">{prog}</div>
        <div class="brand-mini">
          <div class="b-logo"><img src="{logo_uri}" alt="Betel Colores"></div>
          <div class="b-tag">{esc(scene['tag'])}</div>
        </div>
      </div>
      <div class="main">{body_inner}</div>
      <div class="caption-bar">{esc(scene['caption'])}</div>
    </body></html>"""


def render_html_batch(jobs: list[dict]) -> None:
    """
    jobs: lista de dicts { 'html': str, 'out_path': Path, 'width': int, 'height': int }
    Usa una sola instancia de Chromium para renderizar súper rápido y limpio.
    """
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for job in jobs:
            page = browser.new_page(
                viewport={"width": job["width"], "height": job["height"]},
                device_scale_factor=1,
            )
            page.set_content(job["html"], wait_until="networkidle")
            page.wait_for_timeout(250)
            out_path = Path(job["out_path"])
            out_path.parent.mkdir(parents=True, exist_ok=True)
            if out_path.suffix.lower() in (".jpg", ".jpeg"):
                page.screenshot(path=str(out_path), type="jpeg", quality=95)
            else:
                page.screenshot(path=str(out_path), type="png")
            page.close()
        browser.close()
