#!/usr/bin/env python3
"""
Publicador automático en vivo para Betel Colores (Meta Graph API: Facebook Fan Page + Instagram Business).
- Sube archivos locales directamente a Facebook Fan Page por multipart/form-data (sin servidor externo).
- Obtiene la URL pública HTTPS JPEG desde la propia CDN de Meta y publica el mismo post en Instagram Feed
  (e Historias si se solicita), devolviendo los enlaces reales de ambas publicaciones.

Uso:
  python3 publish_social.py --check-auth
  python3 publish_social.py --publish-image <ruta.jpg> --fb-caption <txt> --ig-caption <txt> [--story-image <ruta_story.jpg>]
"""

import argparse
import json
import mimetypes
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from brand_config import get_social

GRAPH_BASE = "https://graph.facebook.com/v21.0"
DEFAULT_FB_PAGE_ID = str(get_social().get("facebook_page_id") or "1322985280905300")


def _handle_request(req: urllib.request.Request) -> dict:
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Meta Graph API HTTP {exc.code}: {body}") from exc


def api_get(path: str, token: str, params: dict | None = None) -> dict:
    q = urllib.parse.urlencode(params or {})
    url = f"{GRAPH_BASE}/{path.lstrip('/')}" + (f"?{q}" if q else "")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    return _handle_request(req)


def api_post_form(path: str, token: str, data: dict) -> dict:
    encoded = urllib.parse.urlencode(data).encode("utf-8")
    url = f"{GRAPH_BASE}/{path.lstrip('/')}"
    req = urllib.request.Request(
        url,
        data=encoded,
        method="POST",
        headers={"Authorization": f"Bearer {token}"},
    )
    return _handle_request(req)


def api_post_multipart(path: str, token: str, fields: dict, file_field: str, file_path: Path) -> dict:
    boundary = f"----BetelBoundary{uuid.uuid4().hex}"
    body = bytearray()

    for key, val in fields.items():
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"))
        body.extend(str(val).encode("utf-8"))
        body.extend(b"\r\n")

    mime = mimetypes.guess_type(str(file_path))[0] or "image/jpeg"
    body.extend(f"--{boundary}\r\n".encode("utf-8"))
    body.extend(
        f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'.encode("utf-8")
    )
    body.extend(f"Content-Type: {mime}\r\n\r\n".encode("utf-8"))
    body.extend(file_path.read_bytes())
    body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode("utf-8"))

    url = f"{GRAPH_BASE}/{path.lstrip('/')}"
    req = urllib.request.Request(
        url,
        data=bytes(body),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    return _handle_request(req)


def discover_accounts(token: str, page_id: str) -> dict:
    """Obtiene automáticamente el Page Access Token y la cuenta de Instagram Business vinculada."""
    accounts = api_get(
        "me/accounts",
        token,
        {"fields": "id,name,access_token,instagram_business_account{id,username,name}"},
    )
    pages = accounts.get("data", [])
    page = next((p for p in pages if p.get("id") == page_id), None) or (pages[0] if pages else None)
    if not page:
        raise RuntimeError("No se encontraron páginas de Facebook asignadas al token.")
    ig = page.get("instagram_business_account") or {}
    return {
        "fb_page_id": page["id"],
        "fb_page_name": page.get("name"),
        "page_token": page.get("access_token") or token,
        "ig_id": ig.get("id"),
        "ig_username": ig.get("username"),
    }


def upload_fb_photo_and_get_cdn(
    page_id: str, page_token: str, image_path: Path, message: str = "", published: bool = True
) -> dict:
    """Sube una imagen local a Facebook (publicada o sin publicar) y recupera su URL HTTPS JPEG de Meta CDN."""
    fields = {"published": "true" if published else "false"}
    if message and published:
        fields["message"] = message
    res = api_post_multipart(f"{page_id}/photos", page_token, fields, "source", image_path)
    photo_id = res["id"]
    post_id = res.get("post_id")

    info = api_get(photo_id, page_token, {"fields": "id,link,images"})
    images = info.get("images") or []
    # Elegir la variante de mayor resolución
    best_url = max(images, key=lambda x: x.get("width", 0)).get("source") if images else None

    return {
        "photo_id": photo_id,
        "post_id": post_id,
        "fb_link": info.get("link") or (f"https://www.facebook.com/{post_id}" if post_id else None),
        "cdn_image_url": best_url,
    }


def wait_ig_container(container_id: str, token: str, timeout_sec: int = 180) -> str:
    start = time.time()
    while time.time() - start < timeout_sec:
        st = api_get(container_id, token, {"fields": "status_code,status"})
        code = st.get("status_code")
        if code in ("FINISHED", "PUBLISHED"):
            return code
        if code == "ERROR":
            raise RuntimeError(f"Error procesando contenedor IG {container_id}: {st}")
        time.sleep(10)
    return "TIMEOUT"


def publish_ig_photo(ig_id: str, token: str, image_url: str, caption: str) -> dict:
    container = api_post_form(
        f"{ig_id}/media",
        token,
        {"image_url": image_url, "caption": caption},
    )
    cid = container["id"]
    wait_ig_container(cid, token)
    pub = api_post_form(f"{ig_id}/media_publish", token, {"creation_id": cid})
    media_id = pub["id"]
    details = api_get(media_id, token, {"fields": "id,permalink,timestamp"})
    return {"ig_media_id": media_id, "ig_permalink": details.get("permalink")}


def publish_ig_story(ig_id: str, token: str, image_url: str) -> dict:
    container = api_post_form(
        f"{ig_id}/media",
        token,
        {"image_url": image_url, "media_type": "STORIES"},
    )
    cid = container["id"]
    wait_ig_container(cid, token)
    pub = api_post_form(f"{ig_id}/media_publish", token, {"creation_id": cid})
    media_id = pub["id"]
    details = api_get(media_id, token, {"fields": "id,permalink,timestamp"})
    return {"ig_story_id": media_id, "ig_story_permalink": details.get("permalink")}


def publish_live_flyer(
    flyer_jpg: Path,
    fb_caption: str,
    ig_caption: str,
    story_jpg: Path | None = None,
) -> dict:
    token = os.environ.get("META_ACCESS_TOKEN")
    if not token:
        raise SystemExit("META_ACCESS_TOKEN no está configurado.")
    fb_page = os.environ.get("FB_PAGE_ID", DEFAULT_FB_PAGE_ID)
    acc = discover_accounts(token, fb_page)

    # 1. Publicar Flyer en Facebook Fan Page y obtener URL CDN de Meta
    fb_res = upload_fb_photo_and_get_cdn(
        acc["fb_page_id"], acc["page_token"], flyer_jpg, message=fb_caption, published=True
    )

    result = {
        "fb_page_name": acc["fb_page_name"],
        "ig_username": acc["ig_username"],
        "facebook_post": {
            "photo_id": fb_res["photo_id"],
            "post_id": fb_res["post_id"],
            "link": fb_res["fb_link"],
        },
        "instagram_post": None,
        "instagram_story": None,
    }

    # 2. Publicar el mismo Flyer en Instagram Feed usando la URL HTTPS de Meta CDN
    if acc["ig_id"] and fb_res.get("cdn_image_url"):
        result["instagram_post"] = publish_ig_photo(
            acc["ig_id"], token, fb_res["cdn_image_url"], ig_caption
        )

    # 3. Opcional: Publicar Historia en Instagram (subiendo sin publicar al feed de FB para obtener CDN)
    if story_jpg and story_jpg.exists() and acc["ig_id"]:
        st_cdn = upload_fb_photo_and_get_cdn(
            acc["fb_page_id"], acc["page_token"], story_jpg, published=False
        )
        if st_cdn.get("cdn_image_url"):
            result["instagram_story"] = publish_ig_story(acc["ig_id"], token, st_cdn["cdn_image_url"])

    return result


def publish_ig_reel_resumable(
    ig_id: str,
    token: str,
    video_mp4: Path,
    caption: str,
    cover_url: str | None = None,
    thumb_offset_ms: int = 7500,
) -> dict:
    """Sube un MP4 local directamente a Meta rupload.facebook.com con portada personalizada (cover_url o thumb_offset)."""
    import subprocess

    payload = {
        "media_type": "REELS",
        "upload_type": "resumable",
        "caption": caption,
        "share_to_feed": "true",
    }
    if cover_url:
        payload["cover_url"] = cover_url
    else:
        payload["thumb_offset"] = str(max(1000, thumb_offset_ms))

    container = api_post_form(f"{ig_id}/media", token, payload)
    cid = container["id"]
    upload_uri = container["uri"]
    rupload_token = os.environ.get("META_RUPLOAD_TOKEN") or token
    fsize = video_mp4.stat().st_size
    curl_cfg = (
        f'url = "{upload_uri}"\n'
        f'header = "Authorization: Bearer {rupload_token}"\n'
        f'header = "Content-Type: application/octet-stream"\n'
        f'header = "Expect:"\n'
        f'header = "offset: 0"\n'
        f'header = "file_size: {fsize}"\n'
    )
    up = subprocess.run(
        ["curl", "-sS", "--http1.1", "-X", "POST", "-K", "-", "--data-binary", f"@{video_mp4}"],
        input=curl_cfg,
        capture_output=True,
        text=True,
        timeout=180,
    )
    if up.returncode != 0 or '"success":true' not in up.stdout.replace(" ", ""):
        raise RuntimeError(f"Error subiendo binario a rupload.facebook.com: {up.stdout} {up.stderr}")
    print(f"Uploaded binary cleanly to Instagram container {cid}", flush=True)
    # Esperar procesamiento interno de Meta sin sondear GET /{cid} (evita límite horario code 4)
    time.sleep(35)
    pub = None
    for _ in range(5):
        try:
            pub = api_post_form(f"{ig_id}/media_publish", token, {"creation_id": cid})
            break
        except RuntimeError as exc:
            if "9007" in str(exc) or "2207027" in str(exc):
                time.sleep(15)
                continue
            raise
    if not pub:
        raise RuntimeError(f"No se pudo publicar el Reel IG tras esperar procesamiento (container {cid}).")
    media_id = pub["id"]
    details = api_get(media_id, token, {"fields": "id,permalink,timestamp"})
    return {"ig_reel_id": media_id, "ig_reel_permalink": details.get("permalink")}


def publish_live_reel(
    video_mp4: Path,
    fb_caption: str,
    ig_caption: str,
    title: str = "",
    cover_jpg: Path | None = None,
    thumb_offset_ms: int = 7500,
    skip_fb: bool = False,
) -> dict:
    token = os.environ.get("META_ACCESS_TOKEN")
    if not token:
        raise SystemExit("META_ACCESS_TOKEN no está configurado.")
    fb_page = os.environ.get("FB_PAGE_ID", DEFAULT_FB_PAGE_ID)
    acc = discover_accounts(token, fb_page)

    result = {
        "fb_page_name": acc["fb_page_name"],
        "ig_username": acc["ig_username"],
        "facebook_video": None,
        "instagram_reel": None,
    }

    if not skip_fb:
        fields = {"description": fb_caption}
        if title:
            fields["title"] = title
        fb_up = api_post_multipart(f"{acc['fb_page_id']}/videos", acc["page_token"], fields, "source", video_mp4)
        vid_id = fb_up["id"]

        fb_link = None
        for _ in range(5):
            info = api_get(vid_id, acc["page_token"], {"fields": "id,permalink_url"})
            fb_link = info.get("permalink_url")
            if fb_link:
                break
            time.sleep(4)
        result["facebook_video"] = {
            "video_id": vid_id,
            "link": f"https://www.facebook.com{fb_link}" if fb_link and fb_link.startswith("/") else fb_link,
        }

    # Subir portada personalizada sin publicar al feed de FB para obtener URL CDN segura de Meta
    cover_url = None
    if cover_jpg and cover_jpg.exists():
        c_cdn = upload_fb_photo_and_get_cdn(
            acc["fb_page_id"], acc["page_token"], cover_jpg, published=False
        )
        cover_url = c_cdn.get("cdn_image_url")

    if acc["ig_id"]:
        result["instagram_reel"] = publish_ig_reel_resumable(
            acc["ig_id"],
            token,
            video_mp4,
            ig_caption,
            cover_url=cover_url,
            thumb_offset_ms=thumb_offset_ms,
        )

    return result


def publish_ig_carousel(ig_id: str, token: str, image_urls: list[str], caption: str) -> dict:
    """Publica un Carrusel de múltiples imágenes (4:5 JPEG) en Instagram Feed mediante Graph API."""
    children = []
    for url in image_urls:
        item = api_post_form(
            f"{ig_id}/media",
            token,
            {"image_url": url, "is_carousel_item": "true"},
        )
        children.append(item["id"])
        time.sleep(1.5)

    # Esperar brevemente a que Meta procese las láminas hijas antes de crear el contenedor CAROUSEL
    time.sleep(4)
    carousel = api_post_form(
        f"{ig_id}/media",
        token,
        {
            "media_type": "CAROUSEL",
            "children": ",".join(children),
            "caption": caption,
        },
    )
    cid = carousel["id"]
    time.sleep(6)

    pub = None
    last_err = None
    for attempt in range(5):
        try:
            pub = api_post_form(f"{ig_id}/media_publish", token, {"creation_id": cid})
            break
        except RuntimeError as exc:
            last_err = exc
            if "9007" in str(exc) or "2207027" in str(exc) or "not ready" in str(exc).lower():
                time.sleep(6 + attempt * 3)
                continue
            raise
    if not pub:
        raise RuntimeError(f"No se pudo publicar el carrusel IG: {last_err}")

    media_id = pub["id"]
    details = api_get(media_id, token, {"fields": "id,permalink,timestamp"})
    return {
        "ig_carousel_id": media_id,
        "ig_carousel_permalink": details.get("permalink"),
        "slides_count": len(children),
    }


def publish_live_carousel(
    slide_paths: list[Path],
    fb_caption: str,
    ig_caption: str,
    skip_fb: bool = False,
) -> dict:
    """
    Sube cada lámina (4:5 JPEG) una sola vez a Facebook (sin publicar) para obtener
    media_fbid + URL CDN de Meta, y publica el Carrusel simultáneamente en Facebook (multi-foto)
    e Instagram (CAROUSEL).
    """
    token = os.environ.get("META_ACCESS_TOKEN")
    if not token:
        raise SystemExit("META_ACCESS_TOKEN no está configurado.")
    fb_page = os.environ.get("FB_PAGE_ID", DEFAULT_FB_PAGE_ID)
    acc = discover_accounts(token, fb_page)

    uploaded = []
    for sp in slide_paths:
        up = upload_fb_photo_and_get_cdn(acc["fb_page_id"], acc["page_token"], sp, published=False)
        uploaded.append(up)
        time.sleep(1.0)

    result = {
        "fb_page_name": acc["fb_page_name"],
        "ig_username": acc["ig_username"],
        "slides_count": len(uploaded),
        "facebook_carousel": None,
        "instagram_carousel": None,
    }

    if not skip_fb:
        fb_fields = {"message": fb_caption}
        for i, up in enumerate(uploaded):
            fb_fields[f"attached_media[{i}]"] = json.dumps({"media_fbid": up["photo_id"]})
        fb_post = api_post_form(f"{acc['fb_page_id']}/feed", acc["page_token"], fb_fields)
        post_id = fb_post["id"]
        info = api_get(post_id, acc["page_token"], {"fields": "id,permalink_url"})
        result["facebook_carousel"] = {
            "post_id": post_id,
            "link": info.get("permalink_url"),
        }

    if acc["ig_id"]:
        cdn_urls = [u["cdn_image_url"] for u in uploaded if u.get("cdn_image_url")]
        result["instagram_carousel"] = publish_ig_carousel(acc["ig_id"], token, cdn_urls, ig_caption)

    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Publicador en vivo de Betel Colores (FB + IG)")
    parser.add_argument("--check-auth", action="store_true", help="Verifica token y detecta cuentas")
    parser.add_argument("--publish-image", help="Ruta local al flyer .jpg")
    parser.add_argument("--story-image", help="Ruta local opcional a la historia .jpg")
    parser.add_argument("--publish-video", help="Ruta local al video Reel .mp4")
    parser.add_argument("--cover-image", help="Ruta local opcional a la portada JPEG (9:16) del Reel")
    parser.add_argument("--thumb-offset", type=int, default=7500, help="Milisegundo de portada si no se pasa --cover-image")
    parser.add_argument("--skip-fb", action="store_true", help="Publicar solo en Instagram Reels")
    parser.add_argument("--title", default="", help="Título opcional para video en Facebook")
    parser.add_argument("--fb-caption-file", help="Archivo de texto con copy para Facebook")
    parser.add_argument("--ig-caption-file", help="Archivo de texto con copy para Instagram")
    args = parser.parse_args()

    token = os.environ.get("META_ACCESS_TOKEN")
    fb_page = os.environ.get("FB_PAGE_ID", DEFAULT_FB_PAGE_ID)

    if args.check_auth:
        if not token:
            raise SystemExit("META_ACCESS_TOKEN no está configurado.")
        acc = discover_accounts(token, fb_page)
        print(
            json.dumps(
                {
                    "status": "OK",
                    "fb_page_id": acc["fb_page_id"],
                    "fb_page_name": acc["fb_page_name"],
                    "ig_id": acc["ig_id"],
                    "ig_username": acc["ig_username"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return

    if args.publish_video:
        fb_cap = Path(args.fb_caption_file).read_text(encoding="utf-8") if args.fb_caption_file else ""
        ig_cap = Path(args.ig_caption_file).read_text(encoding="utf-8") if args.ig_caption_file else fb_cap
        cov_path = Path(args.cover_image) if args.cover_image else None
        out = publish_live_reel(
            Path(args.publish_video),
            fb_cap,
            ig_cap,
            title=args.title,
            cover_jpg=cov_path,
            thumb_offset_ms=args.thumb_offset,
            skip_fb=args.skip_fb,
        )
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return

    if args.publish_image:
        fb_cap = Path(args.fb_caption_file).read_text(encoding="utf-8") if args.fb_caption_file else ""
        ig_cap = Path(args.ig_caption_file).read_text(encoding="utf-8") if args.ig_caption_file else fb_cap
        st_path = Path(args.story_image) if args.story_image else None
        out = publish_live_flyer(Path(args.publish_image), fb_cap, ig_cap, story_jpg=st_path)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return

    parser.print_help()


if __name__ == "__main__":
    main()
