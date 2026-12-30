#!/usr/bin/env python3
"""
Auto-respondedor inteligente de comentarios en Instagram y Facebook para Betel Colores.

Lee comentarios recientes en @betelcolores (IG) y Betel Colores (FB),
consulta la ficha real del producto en `product_qa.py` y responde automáticamente:
  - Si pregunta por un producto: responde con coherencia usando el contenido real de la web.
  - Si pregunta precio/costo: lo envía al WhatsApp publicado o a llamar al número publicado.

Guarda los IDs respondidos en `data/replied_comments.json` para no responder dos veces.
"""
from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from brand_config import get_social
from product_qa import answer_customer_question, load_catalog

BASE_DIR = Path(__file__).resolve().parent
REPLIED_FILE = BASE_DIR / "data" / "replied_comments.json"
GRAPH_BASE = "https://graph.facebook.com/v21.0"


def _load_replied() -> set[str]:
    if not REPLIED_FILE.exists():
        return set()
    try:
        return set(json.loads(REPLIED_FILE.read_text(encoding="utf-8")))
    except Exception:
        return set()


def _save_replied(ids: set[str]) -> None:
    REPLIED_FILE.parent.mkdir(parents=True, exist_ok=True)
    # Mantener últimos 1000 IDs
    REPLIED_FILE.write_text(json.dumps(sorted(ids)[-1000:], indent=2), encoding="utf-8")


def _graph_get(path: str, token: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    q = dict(params or {})
    q["access_token"] = token
    url = f"{GRAPH_BASE}/{path.lstrip('/')}?{urllib.parse.urlencode(q)}"
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _graph_post(path: str, token: str, data: dict[str, Any]) -> dict[str, Any]:
    payload = dict(data)
    payload["access_token"] = token
    encoded = urllib.parse.urlencode(payload).encode("utf-8")
    req = urllib.request.Request(f"{GRAPH_BASE}/{path.lstrip('/')}", data=encoded, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_page_token(user_or_page_token: str, page_id: str) -> str:
    try:
        data = _graph_get(page_id, user_or_page_token, {"fields": "access_token"})
        return data.get("access_token") or user_or_page_token
    except Exception:
        return user_or_page_token


def _reply_text_for_comment(comment_text: str, post_caption: str, catalog: list[dict[str, Any]]) -> str:
    # Si el comentario no menciona el producto, combinar brevemente con el título del post para contexto
    combined = f"{comment_text} {post_caption[:120]}" if post_caption else comment_text
    res = answer_customer_question(comment_text, catalog=catalog)
    if res.get("intent") == "general" and post_caption:
        res = answer_customer_question(combined, catalog=catalog)
    return res["answer"]


def process_comments(dry_run: bool = False, limit_posts: int = 8) -> dict[str, Any]:
    token = (os.environ.get("META_ACCESS_TOKEN") or "").strip()
    if not token:
        return {"skipped": True, "reason": "META_ACCESS_TOKEN no configurado"}

    social = get_social()
    ig_id = str(social.get("instagram_id") or "17841428549817375")
    fb_page_id = str(social.get("facebook_page_id") or "1322985280905300")
    ig_handle = str(social.get("instagram_handle") or "@betelcolores").lstrip("@").lower()

    catalog = load_catalog()
    replied = _load_replied()
    actions: list[dict[str, Any]] = []

    # 1. Instagram Comments
    try:
        ig_media = _graph_get(
            f"{ig_id}/media",
            token,
            {"fields": "id,caption,comments.limit(10){id,text,username,replies{id,username}}", "limit": limit_posts},
        )
        for post in ig_media.get("data") or []:
            post_cap = post.get("caption") or ""
            for c in ((post.get("comments") or {}).get("data") or []):
                cid = str(c.get("id") or "")
                user = str(c.get("username") or "").lower()
                text = str(c.get("text") or "").strip()
                if not cid or not text or cid in replied or user == ig_handle:
                    continue
                existing_replies = ((c.get("replies") or {}).get("data") or [])
                if any(str(r.get("username") or "").lower() == ig_handle for r in existing_replies):
                    replied.add(cid)
                    continue
                reply_msg = _reply_text_for_comment(text, post_cap, catalog)
                if dry_run:
                    actions.append({"platform": "instagram", "comment_id": cid, "question": text, "reply": reply_msg})
                else:
                    _graph_post(f"{cid}/replies", token, {"message": reply_msg})
                    replied.add(cid)
                    actions.append({"platform": "instagram", "comment_id": cid, "status": "replied"})
    except Exception as exc:
        actions.append({"platform": "instagram", "error": str(exc)})

    # 2. Facebook Page Comments
    try:
        page_token = _get_page_token(token, fb_page_id)
        fb_posts = _graph_get(
            f"{fb_page_id}/posts",
            page_token,
            {"fields": "id,message,comments.limit(10){id,message,from,comments{id,from}}", "limit": limit_posts},
        )
        for post in fb_posts.get("data") or []:
            post_msg = post.get("message") or ""
            for c in ((post.get("comments") or {}).get("data") or []):
                cid = str(c.get("id") or "")
                from_id = str(((c.get("from") or {}).get("id")) or "")
                text = str(c.get("message") or "").strip()
                if not cid or not text or cid in replied or from_id == fb_page_id:
                    continue
                existing_replies = ((c.get("comments") or {}).get("data") or [])
                if any(str(((r.get("from") or {}).get("id")) or "") == fb_page_id for r in existing_replies):
                    replied.add(cid)
                    continue
                reply_msg = _reply_text_for_comment(text, post_msg, catalog)
                if dry_run:
                    actions.append({"platform": "facebook", "comment_id": cid, "question": text, "reply": reply_msg})
                else:
                    _graph_post(f"{cid}/comments", page_token, {"message": reply_msg})
                    replied.add(cid)
                    actions.append({"platform": "facebook", "comment_id": cid, "status": "replied"})
    except Exception as exc:
        actions.append({"platform": "facebook", "error": str(exc)})

    if not dry_run:
        _save_replied(replied)

    return {"ok": True, "dry_run": dry_run, "actions": actions}


def main() -> None:
    parser = argparse.ArgumentParser(description="Auto-respondedor de comentarios IG + FB (Betel Colores)")
    parser.add_argument("--dry-run", action="store_true", help="Simula respuestas sin publicar en Meta")
    args = parser.parse_args()
    print(json.dumps(process_comments(dry_run=args.dry_run), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
