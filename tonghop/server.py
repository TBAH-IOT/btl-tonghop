from __future__ import annotations

import argparse
import json
import mimetypes
import os
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .settings import ROOT, SettingsError, load_settings, resolve

ASSETS = Path(__file__).with_name("web")
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'")


class Runtime:
    def __init__(self, engine, camera, jpeg_quality=80):
        self.engine, self.camera, self.jpeg_quality = engine, camera, int(jpeg_quality)
        self.key = secrets.token_urlsafe(24)
        self.condition = threading.Condition()
        self.jpeg = None
        self.sequence = 0
        self.message = "Đang mở camera…"
        self.error = None
        self.running = True
        self.thread = threading.Thread(target=self._loop, name="tonghop-engine", daemon=True)

    def start(self):
        self.thread.start()

    def _loop(self):
        import cv2
        from .overlay import draw
        last_id = 0
        try:
            while self.running:
                packet = self.camera.read(last_id)
                if packet is None:
                    self.engine.idle()
                    if not self.camera.running:
                        self.error = self.camera.error or "Camera đã dừng"
                        break
                    time.sleep(0.004)
                    continue
                last_id, captured_at, frame = packet
                self.engine.step(frame, captured_at)
                image = draw(frame, self.engine.view)
                ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality])
                if ok:
                    with self.condition:
                        self.jpeg = encoded.tobytes()
                        self.sequence += 1
                        self.message = ""
                        self.condition.notify_all()
        except Exception as error:
            self.error = f"{type(error).__name__}: {error}"
        finally:
            self.running = False
            try:
                self.engine.action("stop")
            except Exception:
                pass
            with self.condition:
                self.condition.notify_all()

    def state(self):
        state = dict(self.engine.state)
        state.update({"key": self.key, "message": self.message, "error": self.error,
                      "running": self.running, "version": "1.0.0"})
        return state

    def next_frame(self, after, timeout=2.0):
        with self.condition:
            if self.sequence <= after and self.running:
                self.condition.wait(timeout)
            if self.jpeg is None or self.sequence <= after:
                return after, None
            return self.sequence, self.jpeg

    def close(self):
        self.running = False
        self.thread.join(timeout=3)
        self.camera.close()
        self.engine.close()


def make_server(runtime, host, port):
    local_only = host in ("127.0.0.1", "localhost")

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def allowed(self):
            if not local_only:
                return True
            return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}",
                                                f"localhost:{self.server.server_port}"}

        def reply(self, code, body, content_type="application/json; charset=utf-8"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def stream(self):
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            sequence = 0
            try:
                while runtime.running:
                    sequence, jpeg = runtime.next_frame(sequence)
                    if jpeg is None:
                        continue
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                     + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

        def do_GET(self):
            if not self.allowed():
                return self.reply(403, {"error": "Chỉ truy cập từ máy này."})
            path = self.path.split("?")[0]
            if path == "/api/state":
                return self.reply(200, runtime.state())
            if path == "/api/glyph.png":
                return self.reply(200, runtime.engine.glyph_png, "image/png")
            if path == "/stream.mjpg":
                return self.stream()
            if path == "/favicon.ico":
                return self.reply(204, b"", "image/x-icon")
            name = {"/": "index.html", "/app.js": "app.js", "/style.css": "style.css"}.get(path)
            if name is None:
                return self.reply(404, {"error": "Không tìm thấy."})
            self.reply(200, (ASSETS / name).read_bytes(), mimetypes.guess_type(name)[0] + "; charset=utf-8")

        def do_POST(self):
            if not self.allowed():
                return self.reply(403, {"error": "Chỉ truy cập từ máy này."})
            if not secrets.compare_digest(self.headers.get("X-Tonghop-Key", ""), runtime.key):
                return self.reply(403, {"error": "Phiên web đã đổi. Hãy tải lại trang."})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 4096:
                    return self.reply(413, {"error": "Yêu cầu không hợp lệ."})
                payload = json.loads(self.rfile.read(size))
                if self.path != "/api/action":
                    return self.reply(404, {"error": "Không tìm thấy."})
                runtime.engine.action(payload.get("action"))
                self.reply(200, runtime.state())
            except (ValueError, TypeError) as error:
                self.reply(400, {"error": str(error)})

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def note(text):
    try:
        path = ROOT / "runs" / "last_run.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as stream:
            stream.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except OSError:
        pass


def main(argv=None):
    parser = argparse.ArgumentParser(description="BTL tổng hợp: khuôn mặt → khung người → viết chữ trên không → SPI")
    parser.add_argument("--config", default=str(ROOT / "config/system.json"))
    parser.add_argument("--face", choices=("off", "passive", "challenge"), help="Ghi đè face.mode")
    parser.add_argument("--source", help="Chỉ số webcam, đường dẫn video hoặc URL camera")
    parser.add_argument("--rtsp-env", help="Tên biến môi trường chứa URL RTSP của IP camera")
    parser.add_argument("--port", type=int)
    parser.add_argument("--host")
    parser.add_argument("--keepalive", choices=("hand", "person", "off"))
    parser.add_argument("--spi", action="store_true", help="Phát SPI thật qua spidev (mặc định chỉ mô phỏng)")
    parser.add_argument("--open", action="store_true", help="Tự mở trình duyệt khi sẵn sàng")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    overrides = {}
    if args.face:
        overrides["face"] = {"mode": args.face}
    if args.keepalive:
        overrides["spi"] = {"keepalive": args.keepalive}
    web = {k: v for k, v in (("port", args.port), ("host", args.host)) if v is not None}
    if web:
        overrides["web"] = web
    try:
        settings = load_settings(args.config, overrides)
        source = args.source or settings["camera"]["source"]
        env_name = args.rtsp_env or (settings["camera"]["rtsp_env"] if not args.source else None)
        if env_name and os.environ.get(env_name):
            source = os.environ[env_name]
        from .camera import Camera
        from .engine import build_engine
        print("Đang nạp model…", flush=True)
        note(f"start face={settings['face']['mode']} spi={'real' if args.spi else 'dry_run'}")
        engine = build_engine(settings, spi_real=args.spi)
    except (SettingsError, ValueError, OSError, ImportError, RuntimeError) as error:
        print(f"Lỗi: {error}", file=sys.stderr)
        note(f"error {type(error).__name__}: {error}")
        return 2
    try:
        camera = Camera(source, settings["camera"]["width"], settings["camera"]["height"])
    except RuntimeError as error:
        engine.close()
        print(f"Lỗi: {error}", file=sys.stderr)
        note(f"error camera: {error}")
        return 2
    runtime = Runtime(engine, camera, settings["web"]["jpeg_quality"])
    host, port = settings["web"]["host"], settings["web"]["port"]
    server = make_server(runtime, host, port)
    runtime.start()
    shown = "127.0.0.1" if host in ("0.0.0.0", "") else host
    print(f"Mở trình duyệt: http://{shown}:{server.server_port}/", flush=True)
    print(f"Xác thực khuôn mặt: {settings['face']['mode']} | SPI: {'THẬT' if args.spi else 'mô phỏng'}"
          f" | keepalive: {settings['spi']['keepalive']}", flush=True)
    if host not in ("127.0.0.1", "localhost"):
        print("Cảnh báo: web đang mở cho máy khác trong mạng nội bộ truy cập.", flush=True)
    note(f"serving http://{shown}:{server.server_port}/")
    if args.open:
        import webbrowser
        webbrowser.open(f"http://{shown}:{server.server_port}/")
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        runtime.close()
        note(f"stopped error={runtime.error}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
