#!/usr/bin/env python3
"""
Puente de Animación Corporal/Facial Realista y Sincronización Labial (Lip-Sync) para Avatares Virtuales.

Soporta 4 modos en cascada automática sin romper el pipeline 24/7:
  1. Clip pre-animado local (`scene["video"]`) proveniente de Google Flow (Veo 3) o Colab.
  2. Motor 100% GRATUITO por API (`Hugging Face ZeroGPU — Ditto TalkingHead`, $0, sin tarjeta):
     - Anima rostro, gestos de cabeza, parpadeo y sincronización labial exacta en español
       conservando la resolución vertical HD (756x1344) y el logo del uniforme sin deformaciones.
     - Soporta opcionalmente `HF_TOKEN` (cuenta gratuita de Hugging Face) para mayor cuota diaria.
  3. API opcional ByteDance OmniHuman (`FAL_KEY` en el entorno / GitHub Secrets) si se habilita.
  4. Fallback seguro: devuelve `None` para que el motor cinematográfico (`still-to-film` / cámara orgánica)
     continúe sin detener la automatización.
"""

import base64
import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

FAL_OMNIHUMAN_ENDPOINT = os.getenv("FAL_OMNIHUMAN_MODEL", "fal-ai/bytedance/omnihuman/v1.5")
HF_DITTO_SPACE = os.getenv("HF_AVATAR_SPACE", "Acuna-personal/ditto-talkinghead")


def _file_to_data_uri(path: Path, mime: str) -> str:
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def animate_with_free_zerogpu(
    image_path: Path,
    audio_path: Path,
    out_mp4: Path,
    space_id: str = HF_DITTO_SPACE,
) -> Path | None:
    """
    Genera un clip de avatar hablando con lip-sync exacto + gestos de cabeza y parpadeo
    en GPU NVIDIA gratuita (Hugging Face ZeroGPU — Ditto TalkingHead, $0 sin tarjeta).
    """
    try:
        from gradio_client import Client, handle_file
    except ImportError:
        return None

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    wav_16k = out_mp4.with_name(f"{out_mp4.stem}_16k.wav")
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(audio_path), "-ar", "16000", "-ac", "1", str(wav_16k)],
        capture_output=True,
        check=True,
    )

    hf_token = os.getenv("HF_TOKEN", "").strip() or None
    try:
        client = Client(space_id, token=hf_token, verbose=False)
        res = client.predict(
            audio_file=handle_file(str(wav_16k)),
            source_image=handle_file(str(image_path)),
            avatar_token="",
            use_resolution_optimization=False,
            use_inference_cache=False,
            use_parallel_processing=True,
            api_name="/process_talking_head_optimized",
        )
        v = res[0] if isinstance(res, (list, tuple)) else res
        vpath = v.get("video") if isinstance(v, dict) else v
        if isinstance(vpath, dict):
            vpath = vpath.get("path") or vpath.get("url")
        if vpath and Path(str(vpath)).exists():
            shutil.copy2(str(vpath), out_mp4)
            return out_mp4
    except Exception as exc:
        print(f"[avatar_animator] ZeroGPU fallback ({space_id}): {exc}")
    finally:
        wav_16k.unlink(missing_ok=True)
    return None


def animate_with_omnihuman(
    image_path: Path,
    audio_path: Path,
    out_mp4: Path,
    motion_prompt: str = (
        "Natural expressive commercial presenter speaking clearly to camera, "
        "subtle realistic body breathing, natural head nods, warm eye contact, "
        "authentic hand gestures, crisp lip synchronization, steady camera, no warping."
    ),
    resolution: str = "720p",
    timeout_sec: int = 240,
) -> Path | None:
    """Llama a ByteDance OmniHuman en fal.ai (opcional, solo si FAL_KEY está configurado)."""
    fal_key = os.getenv("FAL_KEY", "").strip()
    if not fal_key:
        return None

    img_mime = "image/png" if image_path.suffix.lower() == ".png" else "image/jpeg"
    aud_mime = "audio/wav" if audio_path.suffix.lower() == ".wav" else "audio/mpeg"

    payload = json.dumps(
        {
            "image_url": _file_to_data_uri(image_path, img_mime),
            "audio_url": _file_to_data_uri(audio_path, aud_mime),
            "prompt": motion_prompt,
            "resolution": resolution,
        }
    ).encode("utf-8")

    headers = {
        "Authorization": f"Key {fal_key}",
        "Content-Type": "application/json",
    }

    submit_url = f"https://queue.fal.run/{FAL_OMNIHUMAN_ENDPOINT}"
    req = urllib.request.Request(submit_url, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        job = json.loads(resp.read().decode("utf-8"))

    status_url = job.get("status_url")
    response_url = job.get("response_url")
    if not status_url or not response_url:
        raise RuntimeError(f"Respuesta inesperada de fal.ai OmniHuman: {job}")

    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        sreq = urllib.request.Request(status_url, headers={"Authorization": f"Key {fal_key}"})
        with urllib.request.urlopen(sreq, timeout=30) as sresp:
            st = json.loads(sresp.read().decode("utf-8"))
        state = st.get("status", "").upper()
        if state == "COMPLETED":
            break
        if state in ("FAILED", "CANCELLED"):
            raise RuntimeError(f"OmniHuman falló: {st}")
        time.sleep(5)
    else:
        raise TimeoutError(f"OmniHuman excedió {timeout_sec}s esperando resultado")

    rreq = urllib.request.Request(response_url, headers={"Authorization": f"Key {fal_key}"})
    with urllib.request.urlopen(rreq, timeout=60) as rresp:
        result = json.loads(rresp.read().decode("utf-8"))

    video_url = (result.get("video") or {}).get("url")
    if not video_url:
        raise RuntimeError(f"OmniHuman completó sin URL de video: {result}")

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(video_url, timeout=120) as vresp:
        out_mp4.write_bytes(vresp.read())
    return out_mp4


def resolve_animated_scene_clip(
    scene: dict,
    audio_path: Path,
    work_dir: Path,
    scene_idx: int,
) -> Path | None:
    """
    Resuelve el clip animado de avatar hablando en orden de prioridad (gratis primero):
      1. Clip local ya suministrado en `scene["video"]`.
      2. Motor gratuito Hugging Face ZeroGPU (Ditto TalkingHead, $0 sin tarjeta).
      3. OmniHuman vía fal.ai solo si `FAL_KEY` está configurado explícitamente.
      4. None -> fallback seguro al motor cinematográfico sin detener la automatización.
    """
    existing = scene.get("video")
    if existing:
        p = Path(existing)
        if p.exists() and p.stat().st_size > 10_000:
            return p

    if not scene.get("animate_avatar", True):
        return None

    img_path = Path(scene["image"])

    # Prioridad 1 (Solo opt-in manual): ZeroGPU Ditto desactivado por defecto (calidad inferior a Veo 3 / OmniHuman)
    if os.getenv("ENABLE_FREE_ZEROGPU_AVATAR", "").strip() == "1":
        out_free = work_dir / f"s{scene_idx}_ditto_free.mp4"
        clip = animate_with_free_zerogpu(img_path, audio_path, out_free)
        if clip and clip.exists() and clip.stat().st_size > 10_000:
            return clip

    # Prioridad 2 (Opcional): OmniHuman si el usuario activó FAL_KEY
    if os.getenv("FAL_KEY", "").strip():
        out_clip = work_dir / f"s{scene_idx}_omnihuman.mp4"
        motion_prompt = scene.get("motion_prompt") or (
            "Natural realistic commercial presenter speaking Spanish to camera, "
            "organic shoulder breathing, authentic hand and head gestures, exact lip sync, "
            "preserve clothing logo and product label cleanly."
        )
        return animate_with_omnihuman(
            image_path=img_path,
            audio_path=audio_path,
            out_mp4=out_clip,
            motion_prompt=motion_prompt,
        )

    return None
