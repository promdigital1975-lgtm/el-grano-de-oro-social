#!/usr/bin/env python3
"""
Publicador directo de videos a TikTok vía Buffer GraphQL + Media Upload API (Plan Free $0/mes).

Sin Make.com, sin Zapier y sin límite de 5 MB:
  1. Auto-detecta la organización y el canal TikTok (@betel_colores) usando BUFFER_API_KEY.
  2. Sube el archivo MP4 directamente a https://uploads.buffer.com/uploads (Tus 1.0.0, hasta 100 MB).
  3. Publica automáticamente en TikTok (mode: shareNow, schedulingType: automatic) vía https://api.buffer.com.

Uso CLI:
  python3 tiktok_buffer_publisher.py --check
  python3 tiktok_buffer_publisher.py --video output/.../reel.mp4 --caption "Texto..." [--draft]
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

BUFFER_GRAPHQL_URL = "https://api.buffer.com"
BUFFER_UPLOAD_URL = "https://uploads.buffer.com/uploads"
TIKTOK_MAX_CAPTION_CHARS = 2200


class BufferTikTokError(RuntimeError):
    """Error controlado en la comunicación con Buffer API."""


def _get_api_key(api_key: str | None = None) -> str:
    key = (api_key or os.environ.get("BUFFER_API_KEY") or "").strip()
    if not key:
        raise BufferTikTokError("BUFFER_API_KEY no está configurada en el entorno.")
    return key


def _gql_request(query: str, api_key: str, timeout: int = 45) -> dict[str, Any]:
    payload = json.dumps({"query": query}).encode("utf-8")
    req = urllib.request.Request(
        BUFFER_GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "BetelColoresBot/2.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:400]
        raise BufferTikTokError(f"Buffer GraphQL HTTP {exc.code}: {body}") from exc
    except Exception as exc:
        raise BufferTikTokError(f"Error de red conectando con Buffer GraphQL: {exc}") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BufferTikTokError(f"Respuesta no JSON desde Buffer GraphQL: {raw[:250]}") from exc

    if data.get("errors"):
        msgs = "; ".join(str(e.get("message", e)) for e in data["errors"])
        raise BufferTikTokError(f"Buffer GraphQL error: {msgs}")
    return data.get("data") or {}


def get_organization_and_channels(api_key: str | None = None) -> tuple[str, list[dict[str, Any]]]:
    """Obtiene el primer organizationId de la cuenta y todos sus canales conectados."""
    key = _get_api_key(api_key)
    org_data = _gql_request("query { account { organizations { id } } }", key)
    orgs = ((org_data.get("account") or {}).get("organizations") or [])
    if not orgs:
        raise BufferTikTokError("No se encontró ninguna organización en tu cuenta de Buffer.")
    org_id = str(orgs[0]["id"])

    ch_query = (
        "query { channels(input: { organizationId: "
        + json.dumps(org_id)
        + " }) { id name displayName service isQueuePaused } }"
    )
    ch_data = _gql_request(ch_query, key)
    channels = ch_data.get("channels") or []
    return org_id, channels


def resolve_tiktok_channel(
    channels: list[dict[str, Any]],
    preferred_channel_id: str | None = None,
) -> dict[str, Any]:
    """Selecciona el canal TikTok (@betel_colores) dentro de los canales conectados en Buffer."""
    target_id = (preferred_channel_id or os.environ.get("BUFFER_TIKTOK_CHANNEL_ID") or "").strip()
    if target_id:
        for ch in channels:
            if str(ch.get("id")) == target_id:
                return ch
        raise BufferTikTokError(f"BUFFER_TIKTOK_CHANNEL_ID={target_id} no existe en Buffer.")

    tiktok_channels = [
        ch for ch in channels if str(ch.get("service") or "").strip().lower() == "tiktok"
    ]
    if not tiktok_channels:
        connected = [f"{c.get('service')}:{c.get('name')}" for c in channels]
        raise BufferTikTokError(
            "No hay ningún canal de TikTok conectado en Buffer. "
            f"Canales encontrados: {connected or 'ninguno'}."
        )

    from brand_config import get_social

    match_kw = str(get_social().get("tiktok_match_keyword") or "betel").strip().lower()
    for ch in tiktok_channels:
        label = f"{ch.get('name', '')} {ch.get('displayName', '')}".lower()
        if match_kw and match_kw in label:
            return ch
    return tiktok_channels[0]


def upload_video_asset(
    video_mp4: Path,
    organization_id: str,
    api_key: str | None = None,
    timeout: int = 180,
) -> dict[str, Any]:
    """Sube un video MP4 directamente a Buffer Upload Service (Tus 1.0.0 en 1 sola petición, <= 100 MB)."""
    key = _get_api_key(api_key)
    video_path = Path(video_mp4)
    if not video_path.exists():
        raise BufferTikTokError(f"Archivo de video no encontrado: {video_path}")

    video_bytes = video_path.read_bytes()
    size_bytes = len(video_bytes)
    if size_bytes == 0:
        raise BufferTikTokError(f"El archivo de video está vacío: {video_path}")
    if size_bytes > 100 * 1024 * 1024:
        raise BufferTikTokError(
            f"El video pesa {size_bytes / (1024 * 1024):.1f} MB y supera el límite de 100 MB en 1 petición."
        )

    fn_b64 = base64.b64encode(video_path.name.encode("utf-8")).decode("ascii")
    org_b64 = base64.b64encode(organization_id.encode("utf-8")).decode("ascii")
    upload_meta = f"filename {fn_b64},organizationId {org_b64}"

    req = urllib.request.Request(
        BUFFER_UPLOAD_URL,
        data=video_bytes,
        headers={
            "Authorization": f"Bearer {key}",
            "Tus-Resumable": "1.0.0",
            "Content-Type": "application/offset+octet-stream",
            "Upload-Length": str(size_bytes),
            "Upload-Metadata": upload_meta,
            "User-Agent": "BetelColoresBot/2.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:400]
        hint = ""
        if exc.code == 403:
            hint = " (Verifica que tu BUFFER_API_KEY tenga los permisos assets:write y assets:read)."
        raise BufferTikTokError(f"Buffer Upload HTTP {exc.code}: {body}{hint}") from exc
    except Exception as exc:
        raise BufferTikTokError(f"Error de red subiendo video a Buffer: {exc}") from exc

    try:
        asset = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BufferTikTokError(f"Respuesta inesperada de Buffer Upload: {raw[:250]}") from exc

    asset_id = asset.get("id")
    if not asset_id:
        raise BufferTikTokError(f"Buffer Upload no devolvió asset id: {asset}")

    # Si Buffer aún procesa el asset, esperar brevemente hasta que esté listo
    status = str(asset.get("status") or "ready").lower()
    if status == "processing":
        asset = _wait_for_asset_ready(organization_id, str(asset_id), key)

    return asset


def _wait_for_asset_ready(
    organization_id: str,
    asset_id: str,
    api_key: str,
    max_attempts: int = 8,
) -> dict[str, Any]:
    delay = 3.0
    for _ in range(max_attempts):
        time.sleep(delay)
        q = (
            "query { assets(input: { organizationId: "
            + json.dumps(organization_id)
            + ", ids: ["
            + json.dumps(asset_id)
            + "] }) { edges { node { id status type } } } }"
        )
        data = _gql_request(q, api_key)
        edges = ((data.get("assets") or {}).get("edges") or [])
        if edges:
            node = edges[0].get("node") or {}
            st = str(node.get("status") or "").lower()
            if st == "ready":
                return node
            if st == "failed":
                raise BufferTikTokError(f"Buffer no pudo procesar el video (asset {asset_id}).")
        delay = min(delay * 1.6, 15.0)
    raise BufferTikTokError(f"Tiempo de espera agotado procesando el video en Buffer (asset {asset_id}).")


def sanitize_tiktok_caption(caption: str) -> str:
    """Ajusta el copy al límite de TikTok (2.200 caracteres) preservando saltos y hashtags."""
    clean = (caption or "").strip()
    if len(clean) <= TIKTOK_MAX_CAPTION_CHARS:
        return clean
    return clean[: TIKTOK_MAX_CAPTION_CHARS - 1].rstrip() + "…"


def publish_video_to_tiktok_buffer(
    video_mp4: Path,
    caption: str,
    *,
    thumbnail_offset_ms: int = 100,
    save_to_draft: bool = False,
    api_key: str | None = None,
    channel_id: str | None = None,
) -> dict[str, Any]:
    """
    Sube un MP4 y lo publica automáticamente en TikTok (@betel_colores) vía Buffer API.

    Devuelve un dict estructurado con el resultado (post_id, channel, asset_id, status)
    o {"error": "..."} si falla, para que nunca bloquee Instagram/Facebook.
    """
    key = (api_key or os.environ.get("BUFFER_API_KEY") or "").strip()
    if not key:
        return {"skipped": True, "reason": "BUFFER_API_KEY no configurada"}

    try:
        org_id, channels = get_organization_and_channels(key)
        tt_channel = resolve_tiktok_channel(channels, preferred_channel_id=channel_id)
        asset = upload_video_asset(Path(video_mp4), org_id, api_key=key)
        asset_id = str(asset["id"])
        clean_text = sanitize_tiktok_caption(caption)

        draft_field = "saveToDraft: true\n" if save_to_draft else ""
        mode_value = "addToQueue" if save_to_draft else "shareNow"

        mutation = f"""
        mutation CreateTikTokPost {{
          createPost(
            input: {{
              text: {json.dumps(clean_text, ensure_ascii=False)}
              channelId: {json.dumps(str(tt_channel['id']))}
              schedulingType: automatic
              mode: {mode_value}
              {draft_field}assets: [
                {{
                  video: {{
                    id: {json.dumps(asset_id)}
                    metadata: {{ thumbnailOffset: {int(max(0, thumbnail_offset_ms))} }}
                  }}
                }}
              ]
            }}
          ) {{
            ... on PostActionSuccess {{
              post {{
                id
                status
                text
              }}
            }}
            ... on MutationError {{
              message
            }}
          }}
        }}
        """
        data = _gql_request(mutation, key)
        res = data.get("createPost") or {}
        if res.get("message") and not res.get("post"):
            return {
                "ok": False,
                "provider": "buffer_tiktok",
                "channel_id": tt_channel["id"],
                "channel_name": tt_channel.get("name") or tt_channel.get("displayName"),
                "asset_id": asset_id,
                "error": res["message"],
            }

        post = res.get("post") or {}
        return {
            "ok": True,
            "provider": "buffer_tiktok",
            "organization_id": org_id,
            "channel_id": tt_channel["id"],
            "channel_name": tt_channel.get("name") or tt_channel.get("displayName"),
            "asset_id": asset_id,
            "post_id": post.get("id"),
            "status": post.get("status") or ("draft" if save_to_draft else "sent"),
            "draft": save_to_draft,
        }
    except Exception as exc:
        return {"ok": False, "provider": "buffer_tiktok", "error": str(exc)}


def check_buffer_tiktok_connection(api_key: str | None = None) -> dict[str, Any]:
    """Verifica conexión con Buffer API y confirma que el canal TikTok está listo (sin publicar nada)."""
    try:
        org_id, channels = get_organization_and_channels(api_key)
        tt_channel = resolve_tiktok_channel(channels)
        return {
            "ok": True,
            "organization_id": org_id,
            "tiktok_channel": tt_channel,
            "all_channels": [
                {
                    "id": c.get("id"),
                    "service": c.get("service"),
                    "name": c.get("name"),
                    "displayName": c.get("displayName"),
                }
                for c in channels
            ],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Publicador TikTok directo vía Buffer API (Betel Colores)")
    parser.add_argument("--check", action="store_true", help="Verifica API Key y canal TikTok conectado")
    parser.add_argument("--video", type=str, help="Ruta al archivo MP4 a publicar")
    parser.add_argument("--caption", type=str, default="", help="Texto/copy para TikTok")
    parser.add_argument("--draft", action="store_true", help="Guarda como borrador en Buffer en vez de publicar")
    args = parser.parse_args()

    if args.check:
        out = check_buffer_tiktok_connection()
        print(json.dumps(out, ensure_ascii=False, indent=2))
        raise SystemExit(0 if out.get("ok") else 1)

    if not args.video:
        parser.error("Debes pasar --check o --video <ruta.mp4>")

    out = publish_video_to_tiktok_buffer(
        Path(args.video),
        args.caption,
        save_to_draft=args.draft,
    )
    print(json.dumps(out, ensure_ascii=False, indent=2))
    raise SystemExit(0 if out.get("ok") else 1)


if __name__ == "__main__":
    main()
