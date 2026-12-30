#!/usr/bin/env python3
"""
Sincronizador del catálogo oficial de Betel Colores (https://betelcolores.com/).
Extrae productos, imágenes oficiales, categorías y fichas técnicas desde la
WooCommerce Store API y los normaliza para generar flyers, historias y videos.
"""

import html
import json
import os
import re
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
IMG_DIR = BASE_DIR / "assets" / "products"
BRAND_DIR = BASE_DIR / "assets" / "brand"

from brand_config import get_catalog_cfg

_CATALOG_CFG = get_catalog_cfg()
STORE_API = str(_CATALOG_CFG.get("woocommerce_store_api") or "https://betelcolores.com/wp-json/wc/store/v1/products")
LOGO_URL = str(_CATALOG_CFG.get("logo_url") or "https://betelcolores.com/wp-content/uploads/2026/08/Logo-Betel.png")
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) BetelColoresSocialEngine/1.0"

# Categorías ideales para soluciones residenciales / hogares en el video diario
HOME_CATEGORIES = {
    "Pinturas arquitectónicas",
    "Ciudad Jardín",
    "Impermeabilizantes",
    "Paredes",
    "Sistema de preparación y acabados en pisos y paredes",
    "Pasta profesional",
    "Fondo antialcalino",
    "Esmaltes fondos alquídicos",
}

# Excluir productos estrictamente industriales/viales del pool de videos para hogares
INDUSTRIAL_KEYWORDS = ("tráfico", "trafico", "asfalto", "cancha", "acricancha", "ultracapa", "cromato")


def fetch_bytes(url: str, timeout: int = 12) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _download_one(task: tuple[str, Path]) -> tuple[str, bool]:
    img_url, fpath = task
    if fpath.exists() and fpath.stat().st_size > 500:
        return (str(fpath), True)
    try:
        fpath.write_bytes(fetch_bytes(img_url, timeout=12))
        return (str(fpath), True)
    except Exception as exc:
        print(f"Aviso: no se pudo descargar {img_url}: {exc}", flush=True)
        return (str(fpath), False)


def clean_html_lines(raw_html: str) -> list[str]:
    if not raw_html:
        return []
    text = re.sub(r"<br\s*/?>", "\n", raw_html, flags=re.I)
    text = re.sub(r"</(?:p|li|h[1-6]|div|tr)>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    lines = []
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        line = line.lstrip("•·-–—* ").strip()
        if line and line != "&nbsp;":
            lines.append(line)
    return lines


def parse_sections(lines: list[str]) -> dict:
    """Extrae secciones clave (descripción, beneficios, aplicación, rendimiento, recomendaciones)."""
    sections = {
        "intro": [],
        "benefits": [],
        "application": [],
        "yield": [],
        "recommendations": [],
        "presentation": [],
    }
    current = "intro"
    heading_map = [
        (r"descripci[oó]n\s+general", "intro"),
        (r"propiedades|beneficios|ventajas|caracter[ií]sticas", "benefits"),
        (r"aplicaci[oó]n|modo\s+de\s+uso|uso\s+recomendado|instrucciones|preparaci[oó]n", "application"),
        (r"rendimiento", "yield"),
        (r"recomendaci|almacenamiento|precauci|seguridad", "recommendations"),
        (r"presentaci[oó]n|composici[oó]n", "presentation"),
    ]

    for line in lines:
        low = line.lower()
        # Quitar emojis al inicio para detectar encabezados
        stripped = re.sub(r"^[^\wáéíóúñÁÉÍÓÚÑ]+", "", low).strip()
        matched_section = None
        if len(stripped) < 55:
            for pattern, key in heading_map:
                if re.search(pattern, stripped):
                    matched_section = key
                    break
        if matched_section:
            current = matched_section
            # Si trae texto tras ':' en la misma línea, guárdalo
            if ":" in line:
                after = line.split(":", 1)[1].strip()
                if len(after) > 15:
                    sections[current].append(after)
            continue
        sections[current].append(line)

    return sections


def sanitize_filename(slug: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", slug)[:60]


def infer_home_problem(name: str, categories: list[str], intro: str) -> dict:
    """Detecta el problema del hogar que resuelve el producto para el video educativo."""
    blob = f"{name} {' '.join(categories)} {intro}".lower()
    if any(k in blob for k in ("inyect", "capilar", "ascendente", "salitre", "antihumedad", "humedad")):
        return {
            "hook": "¿Tus paredes tienen humedad, salitre o pintura soplada?",
            "problem_title": "Humedad y salitre en casa",
            "solution_angle": "Bloquea la humedad desde la raíz y recupera tus paredes para siempre",
            "home_zone": "Paredes interiores y exteriores",
        }
    if any(k in blob for k in ("grieta", "fisura", "antigoteo", "gotera")):
        return {
            "hook": "¿Grietas o filtraciones dañando tu techo o pared?",
            "problem_title": "Grietas y goteras molestas",
            "solution_angle": "Sella fisuras profundas con máxima elasticidad y cero filtraciones",
            "home_zone": "Techos, placas y paredes",
        }
    if any(k in blob for k in ("impermeabiliz", "betelflex", "morteroflex", "implastic", "malla")):
        return {
            "hook": "¿Cansado de las goteras cada vez que llueve en casa?",
            "problem_title": "Filtraciones en techos y muros",
            "solution_angle": "Crea una barrera impermeable de larga duración pensada para el clima venezolano",
            "home_zone": "Techos, losas y terrazas",
        }
    if any(k in blob for k in ("microcemento", "bet-kreto", "estuco", "epox")):
        return {
            "hook": "¿Quieres renovar tus pisos o paredes SIN romper ni hacer escombros?",
            "problem_title": "Espacios viejos o desgastados",
            "solution_angle": "Transforma tus pisos y paredes con un acabado moderno, continuo y súper resistente",
            "home_zone": "Salas, cocinas, baños y fachadas",
        }
    if any(k in blob for k in ("pasta profesional", "antialcalino", "primer")):
        return {
            "hook": "¿Tu pintura se descascara o no queda lisa como de revista?",
            "problem_title": "Paredes ásperas o mal selladas",
            "solution_angle": "Prepara y alisa tus paredes como un profesional para que la pintura dure años",
            "home_zone": "Paredes antes de pintar",
        }
    if any(k in blob for k in ("fachad", "exterior")):
        return {
            "hook": "¿El sol y la lluvia opacaron la fachada de tu casa?",
            "problem_title": "Fachadas desgastadas por el clima",
            "solution_angle": "Protege y dale vida a tus exteriores con máxima resistencia al sol y la lluvia",
            "home_zone": "Fachadas y muros exteriores",
        }
    if any(k in blob for k in ("esmalte", "esmalt", "herreria", "anticorrosivo")):
        return {
            "hook": "¿Rejas, portones o metales oxidados en tu hogar?",
            "problem_title": "Óxido y desgaste en metales",
            "solution_angle": "Protege y renueva tus rejas, puertas y herrería con brillo y resistencia",
            "home_zone": "Rejas, portones, madera y herrería",
        }
    if any(k in blob for k in ("tráfico", "trafico", "asfalto", "vialidad")):
        return {
            "hook": "¿Necesitas demarcación vial duradera y de alta visibilidad?",
            "problem_title": "Señalización vial desgastada",
            "solution_angle": "Demarcación de alto tráfico con secado rápido y máxima resistencia al desgaste",
            "home_zone": "Estacionamientos, condominios, vías y zonas industriales",
        }
    if any(k in blob for k in ("cancha", "acricancha", "ultracapa", "deportiva")):
        return {
            "hook": "¿Tu cancha o área deportiva necesita color y agarre profesional?",
            "problem_title": "Canchas desgastadas por el sol y el uso",
            "solution_angle": "Acabado antideslizante, resistente a rayos UV y de gran durabilidad deportiva",
            "home_zone": "Canchas deportivas, clubes, escuelas y áreas recreativas",
        }
    return {
        "hook": "¿Quieres renovar tu hogar con colores vivos y acabado profesional?",
        "problem_title": "Paredes opacas y sin vida",
        "solution_angle": "Dale color, frescura y alto cubrimiento a cada espacio de tu casa",
        "home_zone": "Salas, habitaciones y áreas del hogar",
    }


def is_home_solution(name: str, categories: list[str]) -> bool:
    low_name = name.lower()
    if any(k in low_name for k in INDUSTRIAL_KEYWORDS):
        return False
    return any(c in HOME_CATEGORIES for c in categories)


def sync(download_images: bool = True) -> list[dict]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    BRAND_DIR.mkdir(parents=True, exist_ok=True)

    # Descargar logo oficial si no existe
    logo_path = BRAND_DIR / "logo-betel.png"
    if not logo_path.exists():
        logo_path.write_bytes(fetch_bytes(LOGO_URL))

    raw_products = []
    page = 1
    while True:
        url = f"{STORE_API}?per_page=50&page={page}"
        batch = json.loads(fetch_bytes(url).decode("utf-8"))
        if not batch:
            break
        raw_products.extend(batch)
        if len(batch) < 50:
            break
        page += 1

    from concurrent.futures import ThreadPoolExecutor
    import urllib.parse

    download_tasks = []
    product_image_targets = {}
    for p in raw_products:
        pid = p["id"]
        slug = p["slug"]
        image_urls = [img["src"] for img in p.get("images", []) if img.get("src")]
        targets = []
        if download_images and image_urls:
            img_url = image_urls[0]
            ext = Path(urllib.parse.urlparse(img_url).path).suffix or ".jpg"
            fname = f"{pid}_{sanitize_filename(slug)}_0{ext}"
            fpath = IMG_DIR / fname
            download_tasks.append((img_url, fpath))
            targets.append(fpath)
        product_image_targets[pid] = targets

    ok_paths = set()
    if download_tasks:
        with ThreadPoolExecutor(max_workers=10) as pool:
            for path_str, ok in pool.map(_download_one, download_tasks):
                if ok:
                    ok_paths.add(path_str)

    catalog = []
    for p in raw_products:
        pid = p["id"]
        name = html.unescape(p["name"]).strip()
        slug = p["slug"]
        permalink = p["permalink"]
        categories = [html.unescape(c["name"]).strip() for c in p.get("categories", [])]

        desc_lines = clean_html_lines(p.get("description", ""))
        short_lines = clean_html_lines(p.get("short_description", ""))
        sections = parse_sections(desc_lines)
        short_sections = parse_sections(short_lines)

        recs = sections["recommendations"] or short_sections["recommendations"] or short_lines[:3]
        intro_text = " ".join(sections["intro"][:3]) if sections["intro"] else (desc_lines[0] if desc_lines else "")
        home_meta = infer_home_problem(name, categories, intro_text)
        image_urls = [img["src"] for img in p.get("images", []) if img.get("src")]
        local_images = [
            fp.relative_to(BASE_DIR).as_posix()
            for fp in product_image_targets.get(pid, [])
            if str(fp) in ok_paths
        ]

        catalog.append(
            {
                "id": pid,
                "name": name,
                "slug": slug,
                "permalink": permalink,
                "categories": categories,
                "is_home_solution": is_home_solution(name, categories),
                "image_urls": image_urls,
                "local_images": local_images,
                "summary": intro_text[:450],
                "benefits": sections["benefits"][:6],
                "application": sections["application"][:6],
                "yield": sections["yield"][:3],
                "recommendations": recs[:4],
                "home_problem": home_meta,
            }
        )

    out_file = DATA_DIR / "catalog.json"
    out_file.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    home_count = sum(1 for x in catalog if x["is_home_solution"])
    print(f"Catálogo sincronizado: {len(catalog)} productos totales ({home_count} ideales para soluciones del hogar).")
    return catalog


if __name__ == "__main__":
    sync(download_images=True)
