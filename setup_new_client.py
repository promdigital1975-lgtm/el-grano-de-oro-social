#!/usr/bin/env python3
"""
Validador e inicializador rápido para clonar el sistema hacia un nuevo cliente.

Uso:
  python3 setup_new_client.py --check
  python3 setup_new_client.py --reset-state   # Limpia historial de rotación al iniciar un repo nuevo
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from brand_config import REPO_ROOT, brand_asset_path, load_brand_config


def check_client_setup() -> dict:
    cfg = load_brand_config()
    brand = cfg.get("brand") or {}
    social = cfg.get("social") or {}
    assets = cfg.get("assets") or {}

    issues: list[str] = []
    if not brand.get("name") or "Nombre del Cliente" in str(brand.get("name")):
        issues.append("Falta actualizar brand.name en brand.json")
    if "PEGAR_" in str(social.get("instagram_id", "")):
        issues.append("Falta social.instagram_id en brand.json")
    if "PEGAR_" in str(social.get("facebook_page_id", "")):
        issues.append("Falta social.facebook_page_id en brand.json")

    for key in ("logo_default", "logo_transparent", "logo_white_border", "avatar_default"):
        p = brand_asset_path(key, str(assets.get(key) or ""))
        if not p.exists():
            issues.append(f"Archivo de marca faltante ({key}): {p.relative_to(REPO_ROOT)}")

    return {
        "ok": len(issues) == 0,
        "brand_name": brand.get("name"),
        "instagram": social.get("instagram_handle"),
        "tiktok": social.get("tiktok_handle"),
        "issues": issues,
    }


def reset_rotation_state() -> Path:
    state_file = REPO_ROOT / "data" / "rotation_state.json"
    state_file.parent.mkdir(parents=True, exist_ok=True)
    fresh = {
        "cycle_used": [],
        "video_cycle_used": [],
        "carousel_cycle_used": [],
        "last_video_product_id": None,
        "last_video_had_avatar": False,
        "last_carousel_product_id": None,
        "last_grid_polarity": "light",
        "history": [],
    }
    state_file.write_text(json.dumps(fresh, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return state_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Validador y clonador Multi-Cliente")
    parser.add_argument("--check", action="store_true", help="Verifica brand.json y archivos de marca")
    parser.add_argument("--reset-state", action="store_true", help="Reinicia data/rotation_state.json para cliente nuevo")
    args = parser.parse_args()

    if args.reset_state:
        p = reset_rotation_state()
        print(f"OK: Estado reiniciado en {p}")
    res = check_client_setup()
    print(json.dumps(res, ensure_ascii=False, indent=2))
    raise SystemExit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
