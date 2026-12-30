#!/usr/bin/env python3
"""
Motor de Respuestas Coherentes sobre Productos (consultando el contenido real de la página).

Reglas:
  1. Consulta el catálogo sincronizado desde la web oficial (`data/catalog.json` / WooCommerce Store API).
  2. Responde con coherencia lo que el cliente pregunte sobre el producto (uso, superficie,
     beneficios, rendimiento, presentación) usando únicamente la información real de la ficha.
  3. Si el cliente pregunta por PRECIO / COSTO / COTIZACIÓN:
     - Lo envía directamente al WhatsApp publicado (`brand.json`) con enlace directo.
     - Si no tiene WhatsApp, le indica llamar al número publicado (`whatsapp_display`).
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
import urllib.parse
from pathlib import Path
from typing import Any

from brand_config import get_brand

BASE_DIR = Path(__file__).resolve().parent
CATALOG_FILE = BASE_DIR / "data" / "catalog.json"

PRICE_KEYWORDS = (
    "precio",
    "precios",
    "cuesta",
    "costa",
    "costo",
    "costos",
    "valor",
    "vale",
    "cuanto",
    "cuánto",
    "presupuesto",
    "cotizacion",
    "cotización",
    "tarifa",
    "monto",
    "bolivar",
    "bolívares",
    "dolares",
    "dólares",
    "bs",
    "$",
)


def _norm(text: str) -> str:
    s = unicodedata.normalize("NFKD", (text or "").lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s).strip()


def load_catalog() -> list[dict[str, Any]]:
    if not CATALOG_FILE.exists():
        return []
    return json.loads(CATALOG_FILE.read_text(encoding="utf-8"))


def is_price_question(question: str) -> bool:
    q = _norm(question)
    return any(k in q for k in PRICE_KEYWORDS)


def find_matching_product(question: str, catalog: list[dict[str, Any]]) -> dict[str, Any] | None:
    q = _norm(question)
    q_tokens = {t for t in re.findall(r"[a-z0-9]+", q) if len(t) >= 3}
    if not q_tokens:
        return None

    best_prod = None
    best_score = 0
    for prod in catalog:
        name_n = _norm(prod.get("name", ""))
        slug_n = _norm(prod.get("slug", "").replace("-", " "))
        cats_n = _norm(" ".join(prod.get("categories") or []))
        score = 0
        if name_n and name_n in q:
            score += 50
        for tok in re.findall(r"[a-z0-9]+", name_n):
            if len(tok) >= 3 and tok in q_tokens:
                score += 10
        for tok in re.findall(r"[a-z0-9]+", slug_n):
            if len(tok) >= 3 and tok in q_tokens:
                score += 5
        for tok in re.findall(r"[a-z0-9]+", cats_n):
            if len(tok) >= 4 and tok in q_tokens:
                score += 2
        if score > best_score:
            best_score = score
            best_prod = prod
    return best_prod if best_score >= 8 else None


def build_contact_cta(product_name: str | None = None) -> str:
    b = get_brand()
    wa_display = b.get("whatsapp_display", "+58 414-297-2056")
    wa_e164 = b.get("whatsapp_e164", "584142972056")
    brand_name = b.get("name", "Betel Colores")
    msg = (
        f"Hola {brand_name}! Quiero consultar el precio y disponibilidad de {product_name}."
        if product_name
        else f"Hola {brand_name}! Quiero consultar precios y asesoría sobre sus productos."
    )
    wa_url = f"https://wa.me/{wa_e164}?text={urllib.parse.quote(msg)}"
    return (
        f"📲 Escríbenos directamente por WhatsApp aquí: {wa_url}\n"
        f"📞 Si no tienes WhatsApp, puedes llamarnos directamente al {wa_display}."
    )


def answer_customer_question(question: str, catalog: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Genera una respuesta coherente consultando el contenido real de la página."""
    cat = catalog if catalog is not None else load_catalog()
    prod = find_matching_product(question, cat)
    asking_price = is_price_question(question)
    b = get_brand()
    website = b.get("website", "https://betelcolores.com/")

    if asking_price:
        prod_name = prod["name"] if prod else None
        intro = (
            f"Con gusto te ayudamos con el precio de **{prod_name}**."
            if prod_name
            else "Con gusto te ayudamos con los precios y cotizaciones de nuestros productos."
        )
        answer = f"{intro}\n\n{build_contact_cta(prod_name)}"
        return {
            "intent": "price",
            "product": prod_name,
            "answer": answer,
        }

    if not prod:
        answer = (
            f"¡Hola! Puedes ver todo nuestro catálogo y fichas técnicas en {website}.\n\n"
            f"Si buscas un producto específico o asesoría personalizada:\n{build_contact_cta()}"
        )
        return {
            "intent": "general",
            "product": None,
            "answer": answer,
        }

    name = prod["name"]
    cats = ", ".join(prod.get("categories") or [])
    short_desc = re.sub(r"\s+", " ", (prod.get("short_description") or "")).strip()
    benefits = [b_item.strip() for b_item in (prod.get("benefits") or []) if b_item and len(b_item.strip()) > 3]
    yields = [y.strip() for y in (prod.get("yield") or []) if y and len(y.strip()) > 4]
    permalink = prod.get("permalink") or website

    parts = [f"**{name}**" + (f" ({cats})" if cats else "") + ":"]
    if short_desc:
        parts.append(short_desc)
    if benefits:
        parts.append("Beneficios principales: " + "; ".join(benefits[:4]) + ".")
    if yields:
        parts.append("Rendimiento / aplicación: " + "; ".join(yields[:2]) + ".")
    parts.append(f"🌐 Ficha completa en la web: {permalink}")
    parts.append(build_contact_cta(name))

    return {
        "intent": "product_info",
        "product": name,
        "permalink": permalink,
        "answer": "\n\n".join(parts),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Consultor de productos Betel Colores")
    parser.add_argument("--ask", required=True, help="Pregunta del cliente")
    args = parser.parse_args()
    res = answer_customer_question(args.ask)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
