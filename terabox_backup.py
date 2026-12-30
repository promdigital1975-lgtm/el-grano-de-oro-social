#!/usr/bin/env python3
"""
Respaldo automático en TeraBox para flyers, carruseles y videos generados por Betel Colores.

Usa la cookie de sesión `TERABOX_NDUS_COOKIE` (guardada en GitHub Secrets).
Es 100% no-bloqueante: si la cookie falta o caduca, devuelve {"ok": False, ...}
sin interrumpir las publicaciones en Instagram, Facebook o TikTok.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

TERABOX_BASE = "https://www.terabox.com"
TERABOX_UPLOAD_HOST = "https://c-jp.terabox.com"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"


def _get_ndus_cookie(ndus: str | None = None) -> str:
    raw = (ndus or os.environ.get("TERABOX_NDUS_COOKIE") or "").strip()
    if raw.startswith("ndus="):
        raw = raw[5:]
    return raw


def _tb_request(
    url: str,
    cookie_ndus: str,
    *,
    method: str = "GET",
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 60,
) -> tuple[int, str]:
    hdrs = {
        "Cookie": f"ndus={cookie_ndus}",
        "User-Agent": USER_AGENT,
        "Referer": f"{TERABOX_BASE}/main",
    }
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")[:400]


def _fetch_js_token(cookie_ndus: str) -> str:
    status, html_body = _tb_request(f"{TERABOX_BASE}/main", cookie_ndus, timeout=30)
    if status >= 400:
        raise RuntimeError(f"TeraBox HTTP {status} al obtener jsToken")
    m = re.search(r'fn%28%22([A-Fa-f0-9]{32,})%22%29', html_body) or re.search(
        r'"jsToken"\s*:\s*"([A-Fa-f0-9]{32,})"', html_body
    )
    if not m:
        raise RuntimeError("No se encontró jsToken en TeraBox (verifica si TERABOX_NDUS_COOKIE caducó).")
    return m.group(1)


def upload_file_to_terabox(
    local_path: Path,
    remote_dir: str = "/BetelColores",
    *,
    ndus: str | None = None,
) -> dict[str, Any]:
    """Sube un archivo local (PNG, JPG, MP4) a TeraBox dentro de `remote_dir`."""
    cookie_ndus = _get_ndus_cookie(ndus)
    if not cookie_ndus:
        return {"skipped": True, "reason": "TERABOX_NDUS_COOKIE no configurada"}

    file_path = Path(local_path)
    if not file_path.exists():
        return {"ok": False, "error": f"Archivo no encontrado: {file_path}"}

    try:
        raw_bytes = file_path.read_bytes()
        size_bytes = len(raw_bytes)
        file_md5 = hashlib.md5(raw_bytes).hexdigest()
        remote_path = f"{remote_dir.rstrip('/')}/{file_path.name}"
        js_token = _fetch_js_token(cookie_ndus)

        # 1. Precreate
        pre_url = (
            f"{TERABOX_BASE}/api/precreate?app_id=250528&web=1&channel=dubox&clienttype=0"
            f"&jsToken={urllib.parse.quote(js_token)}"
        )
        pre_form = urllib.parse.urlencode(
            {
                "path": remote_path,
                "size": str(size_bytes),
                "isdir": "0",
                "autoinit": "1",
                "rtype": "3",
                "block_list": json.dumps([file_md5]),
            }
        ).encode("utf-8")
        st, pre_raw = _tb_request(
            pre_url,
            cookie_ndus,
            method="POST",
            data=pre_form,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        pre_json = json.loads(pre_raw)
        if pre_json.get("errno") not in (0, None):
            return {"ok": False, "step": "precreate", "errno": pre_json.get("errno"), "raw": pre_raw[:250]}

        upload_id = pre_json.get("uploadid", "")

        # 2. Upload part 0 (si no fue instant-upload)
        if pre_json.get("return_type") != 2:
            boundary = f"----TeraBoxBoundary{uuid.uuid4().hex}"
            body = bytearray()
            body.extend(f"--{boundary}\r\n".encode())
            body.extend(
                f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
                f"Content-Type: application/octet-stream\r\n\r\n".encode()
            )
            body.extend(raw_bytes)
            body.extend(f"\r\n--{boundary}--\r\n".encode())

            up_url = (
                f"{TERABOX_UPLOAD_HOST}/rest/2.0/pcs/superfile2?method=upload&app_id=250528"
                f"&channel=dubox&clienttype=0&web=1&path={urllib.parse.quote(remote_path)}"
                f"&uploadid={urllib.parse.quote(upload_id)}&partseq=0"
            )
            up_st, up_raw = _tb_request(
                up_url,
                cookie_ndus,
                method="POST",
                data=bytes(body),
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                timeout=180,
            )
            if up_st >= 400:
                return {"ok": False, "step": "superfile2", "status": up_st, "raw": up_raw[:250]}

        # 3. Create file
        cr_url = (
            f"{TERABOX_BASE}/api/create?isdir=0&rtype=3&app_id=250528&web=1&channel=dubox&clienttype=0"
            f"&jsToken={urllib.parse.quote(js_token)}"
        )
        cr_form = urllib.parse.urlencode(
            {
                "path": remote_path,
                "size": str(size_bytes),
                "isdir": "0",
                "uploadid": upload_id,
                "block_list": json.dumps([file_md5]),
            }
        ).encode("utf-8")
        _, cr_raw = _tb_request(
            cr_url,
            cookie_ndus,
            method="POST",
            data=cr_form,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        cr_json = json.loads(cr_raw)
        if cr_json.get("errno") not in (0, None):
            return {"ok": False, "step": "create", "errno": cr_json.get("errno"), "raw": cr_raw[:250]}

        return {
            "ok": True,
            "provider": "terabox",
            "remote_path": remote_path,
            "size_bytes": size_bytes,
            "fs_id": cr_json.get("fs_id"),
        }
    except Exception as exc:
        return {"ok": False, "provider": "terabox", "error": str(exc)}


def backup_files_to_terabox(files: list[Path], date_str: str, subfolder: str = "") -> list[dict[str, Any]]:
    """Respalda una lista de archivos en `/ElGranoDeOro/<date_str>/<subfolder>` si TERABOX_NDUS_COOKIE existe."""
    if not _get_ndus_cookie():
        return []
    remote_dir = f"/ElGranoDeOro/{date_str}"
    if subfolder:
        remote_dir = f"{remote_dir}/{subfolder.strip('/')}"
    return [upload_file_to_terabox(Path(f), remote_dir=remote_dir) for f in files if Path(f).exists()]
