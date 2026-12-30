#!/usr/bin/env python3
"""
Sincronizador en vivo del catálogo y blog de El Grano de Oro desde Firestore.
Descarga automáticamente:
  - data/catalog.json      (colección catalogItems donde available == true)
  - data/blog_recetas.json (colección blogPosts donde published == true y category == 'Recetas')
  - data/blog_salud.json   (colección blogPosts donde published == true y category == 'Salud')
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
ASSETS_MEDIA_DIR = BASE_DIR / "assets" / "media"

PROJECT_ID = "tenacious-collector-zc43l"
DATABASE_ID = "el-grano-de-oro-db"
BASE_SITE_URL = "https://granodeoro-menu.cloud.run"
FIRESTORE_QUERY_URL = (
    f"https://firestore.googleapis.com/v1/projects/{PROJECT_ID}"
    f"/databases/{DATABASE_ID}/documents:runQuery"
)


def _decode_firestore_value(val: dict[str, Any]) -> Any:
    if "stringValue" in val:
        return val["stringValue"]
    if "integerValue" in val:
        return int(val["integerValue"])
    if "doubleValue" in val:
        return float(val["doubleValue"])
    if "booleanValue" in val:
        return bool(val["booleanValue"])
    if "timestampValue" in val:
        return val["timestampValue"]
    if "nullValue" in val:
        return None
    if "arrayValue" in val:
        return [_decode_firestore_value(v) for v in val["arrayValue"].get("values", [])]
    if "mapValue" in val:
        return {k: _decode_firestore_value(v) for k, v in val["mapValue"].get("fields", {}).items()}
    return None


def _decode_doc(doc: dict[str, Any]) -> dict[str, Any]:
    doc_id = doc.get("name", "").rsplit("/", 1)[-1]
    fields = doc.get("fields", {})
    out = {"doc_id": doc_id}
    for k, v in fields.items():
        out[k] = _decode_firestore_value(v)
    return out


def _run_query(collection: str, bool_field: str) -> list[dict[str, Any]]:
    payload = {
        "structuredQuery": {
            "from": [{"collectionId": collection}],
            "where": {
                "fieldFilter": {
                    "field": {"fieldPath": bool_field},
                    "op": "EQUAL",
                    "value": {"booleanValue": True},
                }
            },
        }
    }
    req = urllib.request.Request(
        FIRESTORE_QUERY_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        rows = json.loads(resp.read().decode("utf-8"))
    return [_decode_doc(r["document"]) for r in rows if "document" in r]


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "").lower()).strip("-")
    return s or "item"


def fetch_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ElGranoDeOroBot/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def sync(download_images: bool = False) -> dict[str, list[dict[str, Any]]]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS_MEDIA_DIR.mkdir(parents=True, exist_ok=True)

    raw_catalog = _run_query("catalogItems", "available")
    raw_blogs = _run_query("blogPosts", "published")

    catalog_items: list[dict[str, Any]] = []
    for item in sorted(raw_catalog, key=lambda x: (not bool(x.get("featured")), str(x.get("title", "")))):
        slug = _slugify(item.get("title") or item["doc_id"])
        media_url = str(item.get("mediaUrl") or "").strip()
        price = item.get("price")
        currency = str(item.get("currency") or "USD")
        entry = {
            "id": item["doc_id"],
            "slug": slug,
            "content_type": "catalog",
            "name": str(item.get("title") or "").strip(),
            "categories": [str(item.get("category") or "Catálogo").strip()],
            "short_description": str(item.get("description") or "").strip(),
            "description": str(item.get("description") or "").strip(),
            "price": price,
            "currency": currency,
            "featured": bool(item.get("featured")),
            "image_urls": [media_url] if media_url else [],
            "permalink": f"{BASE_SITE_URL}/#catalogo",
        }
        if download_images and media_url:
            img_path = ASSETS_MEDIA_DIR / f"catalog_{slug[:40]}.jpg"
            if not img_path.exists():
                img_path.write_bytes(fetch_bytes(media_url))
            entry["local_images"] = [str(img_path.relative_to(BASE_DIR))]
        catalog_items.append(entry)

    recetas_items: list[dict[str, Any]] = []
    salud_items: list[dict[str, Any]] = []

    for post in sorted(raw_blogs, key=lambda x: str(x.get("slug") or x["doc_id"])):
        cat = str(post.get("category") or "").strip()
        slug = str(post.get("slug") or post["doc_id"]).strip()
        cover_url = str(post.get("coverImageUrl") or "").strip()
        ctype = "recetas" if cat.lower() == "recetas" else "salud"
        entry = {
            "id": slug,
            "slug": slug,
            "content_type": ctype,
            "name": str(post.get("title") or "").strip(),
            "categories": [cat or ("Recetas" if ctype == "recetas" else "Salud")],
            "short_description": str(post.get("excerpt") or post.get("seoDescription") or "").strip(),
            "description": str(post.get("content") or post.get("excerpt") or "").strip(),
            "seo_description": str(post.get("seoDescription") or "").strip(),
            "read_time": str(post.get("readTime") or "3 min").strip(),
            "keywords": post.get("keywords") or [],
            "image_urls": [cover_url] if cover_url else [],
            "permalink": f"{BASE_SITE_URL}/blog/{urllib.parse.quote(slug)}",
        }
        if download_images and cover_url:
            img_path = ASSETS_MEDIA_DIR / f"{ctype}_{slug[:40]}.jpg"
            if not img_path.exists():
                img_path.write_bytes(fetch_bytes(cover_url))
            entry["local_images"] = [str(img_path.relative_to(BASE_DIR))]
        if ctype == "recetas":
            recetas_items.append(entry)
        else:
            salud_items.append(entry)

    (DATA_DIR / "catalog.json").write_text(
        json.dumps(catalog_items, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (DATA_DIR / "blog_recetas.json").write_text(
        json.dumps(recetas_items, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (DATA_DIR / "blog_salud.json").write_text(
        json.dumps(salud_items, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return {
        "catalog": catalog_items,
        "recetas": recetas_items,
        "salud": salud_items,
    }


if __name__ == "__main__":
    res = sync(download_images=False)
    print(
        json.dumps(
            {
                "ok": True,
                "catalog_count": len(res["catalog"]),
                "recetas_count": len(res["recetas"]),
                "salud_count": len(res["salud"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
