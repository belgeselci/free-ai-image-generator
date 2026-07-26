"""
RankiTube Pro — Render Modulu
Bagimsiz, sade gorsel uretim araci. ComfyUI (DirectML/CUDA/MPS) motoruna baglanir.
- Coklu prompt kuyrugu (biri bitince digeri baslar)
- Tekli / ciftli gorsel
- Her is icin "bagli/bagimsiz" ayari
- Uretilen gorseller images/ klasorunde toplanir
Sadece Python (ek kurulum gerektirmez). Calistir: python server.py
"""
import http.server, socketserver, json, os, sys, time, webbrowser, threading
import urllib.request, urllib.parse
from pathlib import Path

BASE   = Path(__file__).resolve().parent
IMAGES = BASE / "images"
IMAGES.mkdir(exist_ok=True)

COMFY = os.environ.get("COMFY_URL", "http://127.0.0.1:8188")
PORT  = int(os.environ.get("RENDER_PORT", "8200"))


def comfy_get(path, timeout=10):
    with urllib.request.urlopen(COMFY + path, timeout=timeout) as r:
        return r.read()


def comfy_post(path, data, timeout=30):
    req = urllib.request.Request(
        COMFY + path, data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path in ("/", "/index.html"):
            self._send(200, (BASE / "index.html").read_bytes(), "text/html; charset=utf-8")
            return
        if u.path == "/health":
            try:
                comfy_get("/system_stats", timeout=3)
                info = json.loads(comfy_get("/object_info/CheckpointLoaderSimple", timeout=6))
                ckpts = info["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
                self._send(200, json.dumps({"comfy": True, "checkpoints": ckpts}))
            except Exception as e:
                self._send(200, json.dumps({"comfy": False, "checkpoints": [], "error": str(e)}))
            return
        if u.path == "/history":
            q = urllib.parse.parse_qs(u.query)
            pid = q.get("id", [""])[0]
            try:
                self._send(200, comfy_get("/history/" + pid, timeout=10))
            except Exception:
                self._send(200, json.dumps({}))
            return
        if u.path.startswith("/images/"):
            name = urllib.parse.unquote(u.path[len("/images/"):])
            f = IMAGES / name
            if f.exists() and f.is_file():
                self._send(200, f.read_bytes(), "image/png")
            else:
                self._send(404, b"not found", "text/plain")
            return
        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw or b"{}")
        except Exception:
            data = {}
        if u.path == "/prompt":
            try:
                resp = comfy_post("/prompt", {"prompt": data["workflow"]})
                self._send(200, resp)
            except Exception as e:
                self._send(500, json.dumps({"error": str(e)}))
            return
        if u.path == "/save":
            try:
                fn  = data["filename"]
                sub = data.get("subfolder", "")
                typ = data.get("type", "output")
                url = ("/view?filename=" + urllib.parse.quote(fn) +
                       "&subfolder=" + urllib.parse.quote(sub) + "&type=" + typ)
                blob = comfy_get(url, timeout=60)
                (IMAGES / fn).write_bytes(blob)
                self._send(200, json.dumps({"url": "/images/" + urllib.parse.quote(fn), "name": fn}))
            except Exception as e:
                self._send(500, json.dumps({"error": str(e)}))
            return
        self._send(404, b"{}")

    def log_message(self, *a):
        pass  # sessiz


def open_browser():
    time.sleep(1.0)
    try:
        webbrowser.open(f"http://127.0.0.1:{PORT}")
    except Exception:
        pass


if __name__ == "__main__":
    os.chdir(BASE)
    print("=" * 52)
    print("  RankiTube Pro - Render Modulu")
    print("=" * 52)
    print(f"  Arayuz   : http://127.0.0.1:{PORT}")
    print(f"  ComfyUI  : {COMFY}")
    print(f"  Gorseller: {IMAGES}")
    print("  (Kapatmak icin bu pencereyi kapatin)")
    print("=" * 52)
    threading.Thread(target=open_browser, daemon=True).start()
    try:
        with socketserver.ThreadingTCPServer(("127.0.0.1", PORT), Handler) as httpd:
            httpd.allow_reuse_address = True
            httpd.serve_forever()
    except OSError as e:
        print(f"HATA: Port {PORT} kullanimda olabilir. {e}")
        input("Cikmak icin Enter...")
