#!/usr/bin/env python3
"""
Renderizador determinístico paralelo 1080x1920 (9:16) @ 30fps para Reels 3D de Betel Colores.
Usa servidor HTTP local efímero + N workers Playwright Chromium (WebGL2) en paralelo
+ FFmpeg concat lossless + mezcla final con audio masterizado.
"""

import argparse
import concurrent.futures
import functools
import http.server
import json
import os
import socketserver
import subprocess
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_local_server(root_dir: Path) -> tuple[http.server.ThreadingHTTPServer, int]:
    handler = functools.partial(_QuietHandler, directory=str(root_dir))
    http.server.ThreadingHTTPServer.allow_reuse_address = True
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    httpd.daemon_threads = True
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def _render_worker_chunk(args: tuple) -> tuple[int, str, list[str]]:
    worker_id, url, start_frame, end_frame, fps, scale_factor, seg_path_str, cover_path_str, cover_frame_idx = args
    seg_path = Path(seg_path_str)
    console_errors: list[str] = []
    t0 = time.time()

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-webgl",
                "--ignore-gpu-blocklist",
                "--disable-dev-shm-usage",
            ],
        )
        context = browser.new_context(
            viewport={"width": 540, "height": 960},
            device_scale_factor=scale_factor,
        )
        page = context.new_page()
        page.on("pageerror", lambda err: console_errors.append(f"W{worker_id} PAGEERROR: {err}"))
        page.on(
            "console",
            lambda msg: console_errors.append(f"W{worker_id} CONSOLE[{msg.type}]: {msg.text}")
            if msg.type == "error"
            else None,
        )

        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_function("() => window.__SCENE_READY === true", timeout=45000)
        page.evaluate(
            """async () => {
                const imgs = Array.from(document.querySelectorAll('img'));
                await Promise.all(imgs.map(img => img.complete ? Promise.resolve() : new Promise(r => { img.onload = img.onerror = r; })));
            }"""
        )

        vf = "scale=1080:1920:flags=lanczos" if abs(scale_factor - 2.0) > 1e-3 else "null"
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-f", "image2pipe",
            "-vcodec", "mjpeg",
            "-framerate", str(fps),
            "-i", "pipe:0",
            "-vf", vf,
            "-c:v", "libx264",
            "-profile:v", "high",
            "-level", "4.1",
            "-pix_fmt", "yuv420p",
            "-preset", "medium",
            "-crf", "22",
            "-maxrate", "3000k",
            "-bufsize", "6000k",
            "-r", str(fps),
            str(seg_path),
        ]
        proc = subprocess.Popen(
            ffmpeg_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        assert proc.stdin is not None

        n_chunk = end_frame - start_frame
        for idx, frame_i in enumerate(range(start_frame, end_frame)):
            ts = frame_i / fps
            page.evaluate(f"window.renderAtTime({ts:.5f})")
            frame_bytes = page.screenshot(type="jpeg", quality=92)
            if cover_path_str and frame_i == cover_frame_idx:
                Path(cover_path_str).write_bytes(frame_bytes)
            proc.stdin.write(frame_bytes)
            if (idx + 1) % 60 == 0 or idx == n_chunk - 1:
                elapsed = time.time() - t0
                print(
                    f"  [W{worker_id}] {idx + 1}/{n_chunk} frames "
                    f"({(idx + 1) * 100 / n_chunk:5.1f}%) | {(idx + 1) / max(0.01, elapsed):.2f} fps",
                    flush=True,
                )

        proc.stdin.close()
        stderr = proc.stderr.read() if proc.stderr else b""
        proc.wait()
        browser.close()
        if proc.returncode != 0:
            raise RuntimeError(f"Worker {worker_id} FFmpeg failed:\n{stderr.decode('utf-8', errors='replace')}")

    return worker_id, str(seg_path), console_errors


def render_reel(
    scene_rel_url: str,
    timeline_path: Path,
    audio_path: Path,
    out_mp4: Path,
    fps: int = 30,
    workers: int = 4,
    scale_factor: float = 1.5,
    keyframes_only: bool = False,
    cover_out: Path | None = None,
    cover_time: float = 0.0,
) -> None:
    tl = json.loads(timeline_path.read_text(encoding="utf-8"))
    duration = float(tl["duration"])
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    httpd, port = start_local_server(REPO_ROOT)
    url = f"http://127.0.0.1:{port}/{scene_rel_url.lstrip('/')}"

    try:
        if keyframes_only:
            console_errors: list[str] = []
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True,
                    args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"],
                )
                page = browser.new_page(viewport={"width": 540, "height": 960}, device_scale_factor=2)
                page.on("pageerror", lambda err: console_errors.append(f"PAGEERROR: {err}"))
                page.goto(url, wait_until="networkidle", timeout=30000)
                page.wait_for_function("() => window.__SCENE_READY === true", timeout=20000)
                page.evaluate(
                    """async () => {
                        const imgs = Array.from(document.querySelectorAll('img'));
                        await Promise.all(imgs.map(img => img.complete ? Promise.resolve() : new Promise(r => { img.onload = img.onerror = r; })));
                    }"""
                )
                kf_dir = out_mp4.parent / "keyframes"
                kf_dir.mkdir(parents=True, exist_ok=True)
                samples = []
                for idx, b in enumerate(tl["beats"], start=1):
                    frac = 0.08 if idx == 1 else 0.52
                    ts = round(b["start"] + (b["end"] - b["start"]) * frac, 3)
                    samples.append((f"{idx:02d}_{b['id']}", ts))
                for label, ts in samples:
                    page.evaluate(f"window.renderAtTime({ts:.4f})")
                    jpg_path = kf_dir / f"{label}.jpg"
                    page.screenshot(path=str(jpg_path), type="jpeg", quality=92)
                    print(f"Keyframe {label:16s} @ t={ts:6.2f}s -> {jpg_path}")
                browser.close()
            if console_errors:
                print("CONSOLE ERRORS:", "\n".join(console_errors))
            return

        total_frames = int(round(duration * fps))
        n_workers = max(1, min(workers, os.cpu_count() or 2, total_frames))
        print(
            f"Rendering {total_frames} frames @ {fps}fps ({duration:.2f}s) "
            f"using {n_workers} parallel workers (scale={scale_factor}x -> 1080x1920)..."
        )
        t0 = time.time()

        seg_dir = out_mp4.parent / "_render_chunks"
        seg_dir.mkdir(parents=True, exist_ok=True)
        cover_path = Path(cover_out) if cover_out else out_mp4.with_name(f"{out_mp4.stem}_cover.jpg")
        cover_path.parent.mkdir(parents=True, exist_ok=True)
        cover_frame_idx = max(0, min(total_frames - 1, int(round(cover_time * fps))))

        chunk_size = (total_frames + n_workers - 1) // n_workers
        jobs = []
        for w in range(n_workers):
            s = w * chunk_size
            e = min(total_frames, (w + 1) * chunk_size)
            if s >= e:
                continue
            seg_file = seg_dir / f"chunk_{w:02d}.mp4"
            want_cover = str(cover_path) if (s <= cover_frame_idx < e) else ""
            jobs.append((w, url, s, e, fps, scale_factor, str(seg_file), want_cover, cover_frame_idx))

        results = []
        with concurrent.futures.ProcessPoolExecutor(max_workers=n_workers) as ex:
            for res in ex.map(_render_worker_chunk, jobs):
                results.append(res)

        results.sort(key=lambda x: x[0])
        all_errors = [err for _, _, errs in results for err in errs]
        if all_errors:
            print("CONSOLE ERRORS:", "\n".join(all_errors))

        # Lossless concat of parallel video chunks + mux mastered audio
        concat_txt = seg_dir / "chunks.txt"
        concat_txt.write_text(
            "\n".join(f"file '{Path(seg).resolve()}'" for _, seg, _ in results),
            encoding="utf-8",
        )
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0", "-i", str(concat_txt),
                "-i", str(audio_path),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy",
                "-c:a", "copy",
                "-movflags", "+faststart",
                "-shortest",
                str(out_mp4),
            ],
            capture_output=True,
            text=True,
            check=True,
        )

        # Clean up temp chunk files
        for _, seg, _ in results:
            Path(seg).unlink(missing_ok=True)
        concat_txt.unlink(missing_ok=True)

        # Upscale cover to exact 1080x1920 if scale_factor != 2.0
        if cover_path.exists() and abs(scale_factor - 2.0) > 1e-3:
            tmp_cov = cover_path.with_name("_cover_1080.jpg")
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(cover_path), "-vf", "scale=1080:1920:flags=lanczos", "-q:v", "2", str(tmp_cov)],
                capture_output=True,
                check=True,
            )
            tmp_cov.replace(cover_path)

        elapsed = time.time() - t0
        print(
            f"SUCCESS: {out_mp4} ({out_mp4.stat().st_size / (1024*1024):.2f} MB) "
            f"in {elapsed:.1f}s ({total_frames / max(0.01, elapsed):.1f} effective fps)"
        )
    finally:
        httpd.shutdown()
        httpd.server_close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scene", default="reel3d_studio/scenes/blinda_grietas_xray.html")
    parser.add_argument("--timeline", default="output/reel3d_blinda_grietas/timeline.json")
    parser.add_argument("--audio", default="output/reel3d_blinda_grietas/audio_mix.m4a")
    parser.add_argument("--out", default="output/reel3d_blinda_grietas/reel_blinda_grietas_3d_xray.mp4")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--scale", type=float, default=1.5)
    parser.add_argument("--keyframes-only", action="store_true")
    args = parser.parse_args()

    render_reel(
        scene_rel_url=args.scene,
        timeline_path=REPO_ROOT / args.timeline,
        audio_path=REPO_ROOT / args.audio,
        out_mp4=REPO_ROOT / args.out,
        fps=args.fps,
        workers=args.workers,
        scale_factor=args.scale,
        keyframes_only=args.keyframes_only,
    )


if __name__ == "__main__":
    main()
