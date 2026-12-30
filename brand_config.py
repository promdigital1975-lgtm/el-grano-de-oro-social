#!/usr/bin/env python3
"""
Cargador centralizado de configuración de marca (Plantilla Multi-Cliente).

Lee `brand.json` (o la ruta definida en `BRAND_CONFIG_PATH`) y expone helpers
seguros para que todo el motor (flyers, carruseles, Reels hiperrealistas, voz,
rotación y publicadores de Meta/Buffer) funcione para cualquier cliente sin
editar el código fuente.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent
DEFAULT_BRAND_JSON = REPO_ROOT / "brand.json"


@lru_cache(maxsize=4)
def load_brand_config(config_path: str | None = None) -> dict[str, Any]:
    path = Path(config_path or os.environ.get("BRAND_CONFIG_PATH") or DEFAULT_BRAND_JSON)
    if not path.exists():
        raise FileNotFoundError(f"No se encontró el archivo de marca: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def get_brand(config_path: str | None = None) -> dict[str, Any]:
    return load_brand_config(config_path).get("brand") or {}


def get_social(config_path: str | None = None) -> dict[str, Any]:
    return load_brand_config(config_path).get("social") or {}


def get_catalog_cfg(config_path: str | None = None) -> dict[str, Any]:
    return load_brand_config(config_path).get("catalog") or {}


def get_assets_cfg(config_path: str | None = None) -> dict[str, Any]:
    return load_brand_config(config_path).get("assets") or {}


def get_voice_cfg(config_path: str | None = None) -> dict[str, Any]:
    return load_brand_config(config_path).get("voice") or {}


def get_rules_cfg(config_path: str | None = None) -> dict[str, Any]:
    return load_brand_config(config_path).get("rules") or {}


def brand_asset_path(key: str, default_rel: str, config_path: str | None = None) -> Path:
    rel = str(get_assets_cfg(config_path).get(key) or default_rel).strip()
    p = Path(rel)
    return p if p.is_absolute() else (REPO_ROOT / p)


def get_copywriter_brand_dict(config_path: str | None = None) -> dict[str, str]:
    """Devuelve el diccionario BRAND compatible con copywriter.py y carousel_builder.py."""
    b = get_brand(config_path)
    s = get_social(config_path)
    return {
        "name": b.get("name", "Betel Colores"),
        "short_name": b.get("short_name", "Betel"),
        "tagline": b.get("tagline", "Tu aliado en el color"),
        "rif": b.get("rif", ""),
        "city": b.get("city", "Maracay"),
        "country": b.get("country", "Venezuela"),
        "website": b.get("website", "https://betelcolores.com/"),
        "website_domain": b.get("website_domain", "betelcolores.com"),
        "website_spoken": b.get("website_spoken", "betelcolores punto com"),
        "whatsapp_display": b.get("whatsapp_display", "+58 414-297-2056"),
        "whatsapp_e164": b.get("whatsapp_e164", "584142972056"),
        "location": b.get("location", ""),
        "instagram": s.get("instagram_handle", "@betelcolores"),
        "tiktok": s.get("tiktok_handle", "@betel_colores"),
        "promo_line": b.get("promo_line", ""),
        "delivery_line": b.get("delivery_line", ""),
        "delivery_short": b.get("delivery_short", ""),
        "cta_spoken": b.get("cta_spoken", ""),
    }
