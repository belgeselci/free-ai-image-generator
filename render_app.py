# -*- coding: utf-8 -*-
"""
RankiTube Pro - Render Modulu  (Masaustu Uygulamasi)
Bagimsiz gorsel uretim araci. ComfyUI (DirectML/CUDA/MPS) motorunu kullanir.
- Coklu prompt kuyrugu (biri bitince digeri)
- Tekli / ciftli gorsel + her is icin bagli/bagimsiz
- Gorseller images/ klasorunde toplanir
- Gereksinimler sekmesi: ekran karti otomatik taninir, eksikler listelenir,
  surum numaralariyla indirme baglantilari + mumkun olanlar otomatik kurulur
Sadece Python (Tkinter yerlesik) - ek kurulum gerektirmez.
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading, queue, json, os, sys, time, ssl, subprocess, webbrowser
import urllib.request, urllib.parse
from pathlib import Path

BASE   = Path(__file__).resolve().parent
IMAGES = BASE / "images"; IMAGES.mkdir(exist_ok=True)
CFG    = BASE / "config.json"
COMFY  = "http://127.0.0.1:8188"

# Surum bilgileri (Gereksinimler sekmesinde gosterilir)
REQ = {
    "python":  {"ver": "3.12.x  (3.10 - 3.12 arasi; 3.13/3.14 OLMAZ)",
                "url": "https://www.python.org/downloads/release/python-3127/"},
    "comfyui": {"ver": "guncel",
                "url": "https://github.com/comfyanonymous/ComfyUI"},
    "model":   {"ver": "sd_xl_base_1.0.safetensors  (~6.5 GB)",
                "url": "https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/sd_xl_base_1.0.safetensors",
                "dl":  "https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors"},
    "torch_amd":    "pip install torch-directml",
    "torch_nvidia": "pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121",
    "torch_mac":    "pip install torch torchvision",
}
NEG_DEFAULT = "blurry, low quality, watermark, deformed, ugly, bad anatomy, text, signature, oversaturated"

# ── Tema renkleri (ana RankiTube Pro paleti) ────────────────────
PALETTES = {
    "dark":  {"bg": "#0F1117", "surf": "#171921", "surf2": "#1A1D26", "border": "#262a36",
              "txt": "#E5E7EB", "dim": "#9CA3AF", "header": "#111318", "primary": "#5B7BF7"},
    "light": {"bg": "#F2F3F7", "surf": "#FFFFFF", "surf2": "#F0F2F7", "border": "#E5E7EB",
              "txt": "#111827", "dim": "#6B7280", "header": "#FFFFFF", "primary": "#4F6EF7"},
}
# Aktif renkler (tema değişince güncellenen modül globalleri)
BG = SURF = SURF2 = BORDER = TXT = DIM = HEADER = PRIMARY = "#000000"
GREEN, RED, AMBER = "#10B981", "#EF4444", "#F59E0B"

def set_palette(name):
    global BG, SURF, SURF2, BORDER, TXT, DIM, HEADER, PRIMARY
    p = PALETTES.get(name, PALETTES["dark"])
    BG, SURF, SURF2, BORDER = p["bg"], p["surf"], p["surf2"], p["border"]
    TXT, DIM, HEADER, PRIMARY = p["txt"], p["dim"], p["header"], p["primary"]

set_palette("dark")


# ── ComfyUI yardimcilari ────────────────────────────────────────
def comfy_get(path, timeout=10):
    with urllib.request.urlopen(COMFY + path, timeout=timeout) as r:
        return r.read()

def comfy_post(path, data, timeout=30):
    req = urllib.request.Request(COMFY + path, data=json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def comfy_alive():
    try:
        comfy_get("/system_stats", timeout=3); return True
    except Exception:
        return False

def comfy_checkpoints():
    try:
        info = json.loads(comfy_get("/object_info/CheckpointLoaderSimple", timeout=6))
        return info["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
    except Exception:
        return []


# ── Ekran karti tespiti ─────────────────────────────────────────
def detect_gpu():
    name = "Bilinmiyor"
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_VideoController | Select-Object Name | ConvertTo-Json"],
            capture_output=True, text=True, timeout=15).stdout
        data = json.loads(out)
        if isinstance(data, dict):
            data = [data]
        names = [d.get("Name", "") for d in data if d.get("Name")]
        # Oncelik: AMD/NVIDIA ayrik karti; yoksa ilk
        disc = next((n for n in names if any(k in n.lower() for k in ("radeon", "rx ", "geforce", "rtx", "gtx", "nvidia"))), None)
        name = disc or (names[0] if names else "Bilinmiyor")
    except Exception:
        pass
    n = name.lower()
    if any(k in n for k in ("radeon", "rx ", "amd")):
        return {"name": name, "vendor": "AMD", "backend": "DirectML", "torch": REQ["torch_amd"], "flag": "--directml"}
    if any(k in n for k in ("geforce", "nvidia", "rtx", "gtx")):
        return {"name": name, "vendor": "NVIDIA", "backend": "CUDA", "torch": REQ["torch_nvidia"], "flag": ""}
    if "intel" in n:
        return {"name": name, "vendor": "Intel", "backend": "DirectML", "torch": REQ["torch_amd"], "flag": "--directml"}
    return {"name": name, "vendor": "Bilinmiyor", "backend": "CPU", "torch": REQ["torch_nvidia"], "flag": "--cpu"}


def load_cfg():
    try:
        return json.loads(CFG.read_text(encoding="utf-8"))
    except Exception:
        return {}

def save_cfg(d):
    try:
        CFG.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def build_workflow(prompt, neg, w, h, steps, seed, ckpt):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg or NEG_DEFAULT, "clip": ["4", 1]}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "3": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": steps, "cfg": 7.0,
              "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 1.0,
              "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": "rkt_render"}},
    }


class RenderApp:
    def __init__(self, root):
        self.root = root
        self.cfg = load_cfg()
        self.gpu = {"name": "taranıyor…", "vendor": "?", "backend": "?", "torch": "", "flag": ""}
        self.jobs = []          # kuyruk
        self.gallery = []       # üretilen görsel yolları
        self.processing = False
        self.ckpts = []
        self.thumbs = []        # PhotoImage referanslarını tut (GC engelle)
        self.ui_q = queue.Queue()
        self._build_ui()
        self._load_existing_gallery()   # diskteki görselleri bir kez yükle
        self.root.after(150, self._poll_ui)
        threading.Thread(target=self._startup_checks, daemon=True).start()

    # ───────── UI ─────────
    def _build_ui(self):
        self.root.title("RankiTube Pro — Render Modülü")
        self.root.geometry("1080x720")
        self.root.minsize(900, 600)
        self.theme = "dark"
        self.root.configure(bg=BG)
        self.style = ttk.Style(); self.style.theme_use("clam")
        self._active_tab = "gen"
        self._style()
        self._build_shell()

    def _style(self):
        st = self.style
        st.configure(".", background=SURF, foreground=TXT, fieldbackground=SURF2, bordercolor=BORDER)
        st.configure("Primary.TButton", background=PRIMARY, foreground="#fff", borderwidth=0, padding=[14, 8], font=("Segoe UI", 10, "bold"))
        st.map("Primary.TButton", background=[("active", PRIMARY)])
        st.configure("Ghost.TButton", background=SURF2, foreground=TXT, borderwidth=1, padding=[12, 7])
        st.map("Ghost.TButton", background=[("active", SURF)])
        st.configure("TCombobox", fieldbackground=SURF2, background=SURF2, foreground=TXT, arrowcolor=TXT)
        st.configure("Vertical.TScrollbar", background=SURF2, troughcolor=BG, bordercolor=BG, arrowcolor=DIM)

    TABS = [("gen", "Üret"), ("queue", "Kuyruk"), ("gallery", "Galeri"),
            ("req", "Gereksinimler"), ("guide", "Rehber"), ("help", "Yardım")]

    def _build_shell(self):
        for attr in ("hdr", "tabbar", "content"):
            w = getattr(self, attr, None)
            if w:
                w.destroy()
        # Header
        self.hdr = tk.Frame(self.root, bg=HEADER, height=58); self.hdr.pack(fill="x"); self.hdr.pack_propagate(False)
        tk.Label(self.hdr, text="R", bg=PRIMARY, fg="#ffffff", font=("Segoe UI", 16, "bold"), width=3).pack(side="left", padx=(16, 10), pady=10)
        tk.Label(self.hdr, text="RankiTube Pro — Render Modülü", bg=HEADER, fg=TXT, font=("Segoe UI", 14, "bold")).pack(side="left", pady=(10, 0), anchor="w")
        self.status_lbl = tk.Label(self.hdr, text="● ComfyUI kontrol ediliyor…", bg=HEADER, fg=AMBER, font=("Segoe UI", 10))
        self.status_lbl.pack(side="right", padx=(8, 18))
        self.theme_btn = tk.Button(self.hdr, text=("☀ Açık Tema" if self.theme == "dark" else "🌙 Koyu Tema"),
                                   bg=HEADER, fg=DIM, relief="flat", bd=0, cursor="hand2",
                                   activebackground=HEADER, activeforeground=PRIMARY, font=("Segoe UI", 10), command=self._toggle_theme)
        self.theme_btn.pack(side="right", padx=6)

        # Özel sekme çubuğu (ttk yerine — tam kontrol)
        self.tabbar = tk.Frame(self.root, bg=BG); self.tabbar.pack(fill="x", padx=10, pady=(8, 0))
        self.tabbtns = {}
        for key, label in self.TABS:
            b = tk.Button(self.tabbar, text=label, bg=BG, fg=DIM, relief="flat", bd=0, cursor="hand2",
                          padx=18, pady=10, font=("Segoe UI", 10), activebackground=SURF, activeforeground=TXT,
                          command=lambda k=key: self._show_tab(k))
            b.pack(side="left"); self.tabbtns[key] = b

        # İçerik
        self.content = tk.Frame(self.root, bg=SURF); self.content.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.tab_gen   = tk.Frame(self.content, bg=SURF)
        self.tab_q     = tk.Frame(self.content, bg=SURF)
        self.tab_gal   = tk.Frame(self.content, bg=SURF)
        self.tab_req   = tk.Frame(self.content, bg=SURF)
        self.tab_guide = tk.Frame(self.content, bg=SURF)
        self.tab_help  = tk.Frame(self.content, bg=SURF)
        self.tabframes = {"gen": self.tab_gen, "queue": self.tab_q, "gallery": self.tab_gal,
                          "req": self.tab_req, "guide": self.tab_guide, "help": self.tab_help}
        self._build_gen(); self._build_queue(); self._build_gallery(); self._build_req(); self._build_guide(); self._build_help()
        self._show_tab(self._active_tab)

    def _show_tab(self, key):
        self._active_tab = key
        for f in self.tabframes.values():
            f.pack_forget()
        self.tabframes[key].pack(fill="both", expand=True)
        for k, b in self.tabbtns.items():
            if k == key:
                b.config(fg=PRIMARY, bg=SURF, font=("Segoe UI", 10, "bold"))
            else:
                b.config(fg=DIM, bg=BG, font=("Segoe UI", 10))

    def _toggle_theme(self):
        self.theme = "light" if self.theme == "dark" else "dark"
        set_palette(self.theme)
        self.root.configure(bg=BG)
        self._style()
        self._build_shell()
        # durum + içerikleri yeniden doldur
        self.ui_q.put(("gpu", self.gpu))
        threading.Thread(target=self._refresh_status, daemon=True).start()
        threading.Thread(target=self._scan_requirements, daemon=True).start()

    def _build_gen(self):
        f = self.tab_gen
        tk.Label(f, text="Görsel Promptları  (her satır ayrı bir iş — İngilizce önerilir)", bg=SURF, fg=DIM, font=("Segoe UI", 10)).pack(anchor="w", padx=16, pady=(14, 4))
        self.txt_prompts = tk.Text(f, height=6, bg=SURF2, fg=TXT, insertbackground=TXT, relief="flat", font=("Segoe UI", 10), padx=10, pady=8)
        self.txt_prompts.pack(fill="x", padx=16)

        tk.Label(f, text="Negatif Prompt", bg=SURF, fg=DIM).pack(anchor="w", padx=16, pady=(12, 4))
        self.ent_neg = tk.Entry(f, bg=SURF2, fg=TXT, insertbackground=TXT, relief="flat", font=("Segoe UI", 10))
        self.ent_neg.insert(0, NEG_DEFAULT); self.ent_neg.pack(fill="x", padx=16, ipady=6)

        opts = tk.Frame(f, bg=SURF); opts.pack(fill="x", padx=16, pady=14)
        # Mod
        self.count_var = tk.IntVar(value=1)
        tk.Label(opts, text="Mod:", bg=SURF, fg=DIM).grid(row=0, column=0, sticky="w")
        tk.Radiobutton(opts, text="Tekli görsel", variable=self.count_var, value=1, bg=SURF, fg=TXT, selectcolor=SURF2, activebackground=SURF, command=self._toggle_linked).grid(row=0, column=1, padx=6)
        tk.Radiobutton(opts, text="Çiftli görsel", variable=self.count_var, value=2, bg=SURF, fg=TXT, selectcolor=SURF2, activebackground=SURF, command=self._toggle_linked).grid(row=0, column=2, padx=6)
        # Bagli
        self.linked_var = tk.BooleanVar(value=True)
        self.linked_chk = tk.Checkbutton(opts, text="Görseller birbirine bağlı (aynı seed · tutarlı sahne)", variable=self.linked_var, bg=SURF, fg=TXT, selectcolor=SURF2, activebackground=SURF)
        self.linked_chk.grid(row=0, column=3, padx=18)
        self._toggle_linked()

        row2 = tk.Frame(f, bg=SURF); row2.pack(fill="x", padx=16)
        tk.Label(row2, text="Model:", bg=SURF, fg=DIM).grid(row=0, column=0, sticky="w", pady=4)
        self.cmb_model = ttk.Combobox(row2, state="readonly", width=34, values=["yükleniyor…"]); self.cmb_model.grid(row=0, column=1, padx=8)
        tk.Label(row2, text="Boyut:", bg=SURF, fg=DIM).grid(row=0, column=2, sticky="w", padx=(14, 0))
        self.cmb_size = ttk.Combobox(row2, state="readonly", width=22, values=[
            "1344x768  (16:9 yatay)", "768x1344  (9:16 dikey)", "1024x1024  (kare)", "1216x832  (3:2)"])
        self.cmb_size.current(0); self.cmb_size.grid(row=0, column=3, padx=8)
        tk.Label(row2, text="Adım:", bg=SURF, fg=DIM).grid(row=0, column=4, sticky="w", padx=(14, 0))
        self.spin_steps = tk.Spinbox(row2, from_=8, to=40, width=5, bg=SURF2, fg=TXT, relief="flat"); self.spin_steps.delete(0, "end"); self.spin_steps.insert(0, "24"); self.spin_steps.grid(row=0, column=5, padx=8)

        act = tk.Frame(f, bg=SURF); act.pack(fill="x", padx=16, pady=16)
        ttk.Button(act, text="＋ Kuyruğa Ekle", style="Primary.TButton", command=self._add_to_queue).pack(side="left")
        ttk.Button(act, text="▶ Kuyruğu Başlat", style="Ghost.TButton", command=self._start_queue).pack(side="left", padx=8)
        tk.Label(f, text="İpucu: Birden fazla satır = birden fazla iş. Başlat deyince biri bitince diğeri otomatik başlar (ilk üretim ~1-2 dk).",
                 bg=SURF, fg=DIM, font=("Segoe UI", 9), wraplength=900, justify="left").pack(anchor="w", padx=16)

    def _toggle_linked(self):
        self.linked_chk.config(state="normal" if self.count_var.get() == 2 else "disabled")

    def _build_queue(self):
        f = self.tab_q
        bar = tk.Frame(f, bg=SURF); bar.pack(fill="x", padx=16, pady=12)
        ttk.Button(bar, text="▶ Kuyruğu Başlat", style="Primary.TButton", command=self._start_queue).pack(side="left")
        ttk.Button(bar, text="Bitenleri Temizle", style="Ghost.TButton", command=self._clear_done).pack(side="left", padx=8)
        ttk.Button(bar, text="Tümünü Temizle", style="Ghost.TButton", command=self._clear_all).pack(side="left")
        self.q_canvas = tk.Canvas(f, bg=SURF, highlightthickness=0); self.q_canvas.pack(fill="both", expand=True, side="left", padx=(16, 0))
        sb = ttk.Scrollbar(f, orient="vertical", command=self.q_canvas.yview); sb.pack(side="right", fill="y")
        self.q_inner = tk.Frame(self.q_canvas, bg=SURF)
        self.q_canvas.create_window((0, 0), window=self.q_inner, anchor="nw", width=1000)
        self.q_canvas.configure(yscrollcommand=sb.set)
        self.q_inner.bind("<Configure>", lambda e: self.q_canvas.configure(scrollregion=self.q_canvas.bbox("all")))
        self._render_queue()

    def _build_gallery(self):
        f = self.tab_gal
        tk.Label(f, text="Üretilen görseller images/ klasöründe toplanır. Tıkla → büyüt.", bg=SURF, fg=DIM).pack(anchor="w", padx=16, pady=10)
        self.g_canvas = tk.Canvas(f, bg=SURF, highlightthickness=0); self.g_canvas.pack(fill="both", expand=True, side="left", padx=(16, 0))
        gsb = ttk.Scrollbar(f, orient="vertical", command=self.g_canvas.yview); gsb.pack(side="right", fill="y")
        self.g_inner = tk.Frame(self.g_canvas, bg=SURF)
        self.g_canvas.create_window((0, 0), window=self.g_inner, anchor="nw")
        self.g_canvas.configure(yscrollcommand=gsb.set)
        self.g_inner.bind("<Configure>", lambda e: self.g_canvas.configure(scrollregion=self.g_canvas.bbox("all")))
        self._render_gallery()

    def _build_req(self):
        f = self.tab_req
        canvas = tk.Canvas(f, bg=SURF, highlightthickness=0); canvas.pack(fill="both", expand=True, side="left")
        sb = ttk.Scrollbar(f, orient="vertical", command=canvas.yview); sb.pack(side="right", fill="y")
        inner = tk.Frame(canvas, bg=SURF); canvas.create_window((0, 0), window=inner, anchor="nw", width=1020)
        canvas.configure(yscrollcommand=sb.set)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        self.req_inner = inner

        # GPU karti
        gcard = tk.Frame(inner, bg=SURF2); gcard.pack(fill="x", padx=16, pady=(14, 8))
        tk.Label(gcard, text="🎮 Ekran Kartı", bg=SURF2, fg=PRIMARY, font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=14, pady=(12, 2))
        self.gpu_lbl = tk.Label(gcard, text="taranıyor…", bg=SURF2, fg=TXT, font=("Segoe UI", 11)); self.gpu_lbl.pack(anchor="w", padx=14)
        self.gpu_back = tk.Label(gcard, text="", bg=SURF2, fg=DIM, font=("Segoe UI", 10)); self.gpu_back.pack(anchor="w", padx=14, pady=(0, 12))

        # ComfyUI klasoru
        ccard = tk.Frame(inner, bg=SURF2); ccard.pack(fill="x", padx=16, pady=8)
        tk.Label(ccard, text="📁 ComfyUI Klasörü", bg=SURF2, fg=PRIMARY, font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=14, pady=(12, 2))
        self.comfy_path_lbl = tk.Label(ccard, text=self.cfg.get("comfy_path", "(seçilmedi — otomatik kurulum için gerekli)"), bg=SURF2, fg=TXT, font=("Segoe UI", 10), wraplength=900, justify="left"); self.comfy_path_lbl.pack(anchor="w", padx=14)
        ttk.Button(ccard, text="ComfyUI klasörünü seç", style="Ghost.TButton", command=self._pick_comfy).pack(anchor="w", padx=14, pady=10)

        # Gereksinim listesi
        self.req_list = tk.Frame(inner, bg=SURF); self.req_list.pack(fill="x", padx=16, pady=8)
        ttk.Button(inner, text="🔄 Gereksinimleri Yeniden Tara", style="Primary.TButton", command=lambda: threading.Thread(target=self._scan_requirements, daemon=True).start()).pack(anchor="w", padx=16, pady=10)
        self.req_log = tk.Label(inner, text="", bg=SURF, fg=DIM, font=("Segoe UI", 9), wraplength=960, justify="left"); self.req_log.pack(anchor="w", padx=16, pady=(0, 16))

    def _build_guide(self):
        f = self.tab_guide
        wrap = tk.Frame(f, bg=SURF); wrap.pack(fill="both", expand=True)
        t = tk.Text(wrap, bg=SURF, fg=TXT, relief="flat", font=("Segoe UI", 10), padx=22, pady=16, wrap="word", spacing1=2, spacing3=4)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview); sb.pack(side="right", fill="y")
        t.configure(yscrollcommand=sb.set); t.pack(side="left", fill="both", expand=True)
        t.tag_configure("h1", font=("Segoe UI", 15, "bold"), foreground=PRIMARY, spacing1=14, spacing3=8)
        t.tag_configure("h2", font=("Segoe UI", 12, "bold"), foreground=TXT, spacing1=12, spacing3=4)
        t.tag_configure("b",  font=("Segoe UI", 10, "bold"))
        self.guide_text = t

        def H1(s): t.insert("end", s + "\n", "h1")
        def H2(s): t.insert("end", s + "\n", "h2")
        def P(s):  t.insert("end", s + "\n")

        H1("AI Görsel Üretimi — A’dan Z’ye Rehber")
        P("Bu program, bilgisayarındaki ekran kartını (GPU) kullanarak yazdığın metinden (prompt) görsel üretir. "
          "Aşağıda hem işin nasıl çalıştığını hem de bu programı nasıl kullanacağını adım adım bulacaksın.")

        H2("1) Görsel nasıl ‘üretiliyor’? (Difüzyon mantığı)")
        P("Yapay zekâ görseli kopyalamaz, sıfırdan ‘çizer’. Süreç şöyle:")
        P("• Başlangıç: Ekran tamamen rastgele GÜRÜLTÜdür (karlı TV görüntüsü gibi).")
        P("• Adım adım temizleme: Model, senin promptuna bakarak her adımda gürültüyü biraz azaltır. "
          "20-24 adım sonunda gürültü tamamen anlamlı bir görsele dönüşür.")
        P("• Yani ‘adım’ sayısı = kaç kez rötuş yapılacağı. Az adım = hızlı ama kaba; çok adım = yavaş ama net. "
          "SDXL için 24 ideal dengedir.")

        H2("2) Zincirin parçaları")
        P("Prompt yazıp ‘üret’ dediğinde arka planda şu boru hattı çalışır:")
        P("Model (checkpoint)  →  metni sayıya çeviren kodlayıcı (CLIP)  →  boş tuval (latent)  →  "
          "KSampler (asıl üretim/denoising)  →  VAE (latent’i piksele çevirir)  →  PNG kaydet")

        H2("3) Anahtar kavramlar")
        P("• MODEL / CHECKPOINT: Yapay zekânın ‘beyni’. Biz SDXL Base 1.0 kullanıyoruz (kaliteli, çok yönlü).")
        P("• PROMPT (olumlu): Ne istediğin. İngilizce ve betimleyici yaz: ‘a lone astronaut on a red planet, "
          "cinematic, photorealistic, dramatic lighting, 8k’.")
        P("• NEGATİF PROMPT: İSTEMEDİĞİN şeyler (bulanık, fazladan parmak, yazı, filigran...). Kaliteyi belirgin artırır.")
        P("• SEED (tohum): Üretimin rastgelelik numarası. Aynı seed + aynı prompt = aynı görsel. "
          "Farklı seed = farklı varyasyon.")
        P("• ADIM (steps): Rötuş sayısı (24 önerilir).")
        P("• CFG: Modelin prompta ne kadar sıkı bağlı kalacağı (biz 7 kullanıyoruz — dengeli).")
        P("• SAMPLER + SCHEDULER: Gürültü temizleme yöntemi. Biz dpmpp_2m + karras kullanıyoruz "
          "(SDXL’de en temiz sonuç; yanlış sampler çizgili/anlamsız görsel verir).")
        P("• ÇÖZÜNÜRLÜK: SDXL doğal boyutlarda en iyidir — 1344×768 (yatay), 768×1344 (dikey), 1024×1024 (kare).")

        H2("4) GPU’nun rolü")
        P("Tüm hesap ekran kartında yapılır. Markaya göre farklı teknoloji kullanılır:")
        P("• AMD (Windows) → DirectML   • NVIDIA → CUDA   • Apple Silicon → Metal (MPS)")
        P("‘Gereksinimler’ sekmesi ekran kartını otomatik tanır ve doğru olanı önerir.")

        H2("5) Bu programı kullanma — adım adım")
        P("1. ‘Gereksinimler’ sekmesine git. Ekran kartın ve eksikler listelenir; gerekenleri kur (buton ile).")
        P("2. ComfyUI’yi başlat (Gereksinimler’deki ‘ComfyUI’yi başlat’ butonu veya elle). Sağ üstteki nokta YEŞİL olmalı.")
        P("3. ‘Üret’ sekmesine geç. Her satıra bir prompt yaz (birden çok satır = birden çok iş).")
        P("4. Mod seç: Tekli (1 görsel) veya Çiftli (2 görsel).")
        P("5. Çiftli’de ‘bağlı’ kutusu: işaretliyse 2 görsel aynı sahnenin geniş + yakın çekimi (tutarlı); "
          "işaretsizse 2 bağımsız varyasyon.")
        P("6. Model, boyut, adım seç → ‘Kuyruğa Ekle’ → ‘Kuyruğu Başlat’.")
        P("7. İşler sırayla üretilir; biri bitince diğeri başlar. Üretilenler ‘Galeri’de ve images/ klasöründe toplanır.")

        H2("6) İyi prompt ipuçları")
        P("• Konu + ortam + ışık + stil + kalite sırasıyla yaz: ‘a wolf in a snowy forest, morning light, "
          "cinematic, highly detailed, 8k’.")
        P("• Net ol; soyut kelimeler soyut sonuç verir.")
        P("• Aynı sahnenin farklı hâllerini istiyorsan Çiftli + bağlı kullan.")
        P("• Beğenmediğin görseli, aynı promptla tekrar üreterek (farklı seed) yenileyebilirsin.")

        H2("7) Sık sorunlar")
        P("• Nokta kırmızı / ‘ComfyUI kapalı’: Önce ComfyUI’yi başlat.")
        P("• Görsel çizgili/anlamsız: Sampler/çözünürlük yanlış olabilir — bu program zaten doğru ayarı (dpmpp_2m+karras, "
          "SDXL doğal boyut) kullanır.")
        P("• Çok yavaş veya çöküyor: Aynı anda tek görsel üretiyoruz (kuyruk) — bu, ekran kartı belleği taşmasını önler.")
        P("• İlk üretim uzun: Model belleğe ilk kez yüklenirken ~1-2 dk normaldir.")

        t.config(state="disabled")

    def _build_help(self):
        f = self.tab_help
        t = tk.Text(f, bg=SURF, fg=TXT, relief="flat", font=("Segoe UI", 10), padx=18, pady=14, wrap="word")
        t.pack(fill="both", expand=True)
        guide = (
            "RankiTube Pro — Render Modülü\n"
            "Bilgisayarındaki ComfyUI + Stable Diffusion XL motorunu kullanarak promptlardan sıralı görsel üretir. "
            "İnternete çıkmaz, ücretsizdir, tüm işlem ekran kartında (GPU) yapılır.\n\n"
            "KULLANIM\n"
            "1) 'Gereksinimler' sekmesinden ekran kartını ve eksikleri kontrol et, gerekenleri kur.\n"
            "2) ComfyUI'yi başlat (Gereksinimler sekmesindeki buton veya elle).\n"
            "3) 'Üret' sekmesinde promptları yaz (her satır ayrı iş) → 'Kuyruğa Ekle' → 'Kuyruğu Başlat'.\n"
            "4) Üretilen görseller images/ klasöründe ve 'Galeri' sekmesinde toplanır.\n\n"
            "TEKLİ / ÇİFTLİ\n"
            "- Tekli: her iş 1 görsel.\n"
            "- Çiftli: her iş 2 görsel. 'Bağlı' işaretliyse aynı seed + geniş/yakın kadraj (tutarlı sahne); "
            "işaretsizse farklı seed (2 bağımsız varyasyon).\n\n"
            "SORUN GİDERME\n"
            "- Sağ üstteki nokta kırmızıysa ComfyUI kapalıdır. Önce onu başlat.\n"
            "- İlk üretim modeli belleğe yüklediği için ~1-2 dk sürebilir.\n"
            "- AMD ekran kartında ComfyUI '--directml' ile başlatılmalıdır."
        )
        t.insert("1.0", guide); t.config(state="disabled")

    # ───────── İş kuyruğu ─────────
    def _add_to_queue(self):
        lines = [l.strip() for l in self.txt_prompts.get("1.0", "end").split("\n") if l.strip()]
        if not lines:
            messagebox.showwarning("Uyarı", "En az bir prompt yaz."); return
        w, h = self.cmb_size.get().split("  ")[0].split("x")
        steps = int(self.spin_steps.get() or 24)
        neg = self.ent_neg.get()
        ckpt = self.cmb_model.get()
        if ckpt in ("yükleniyor…", "model yok", ""):
            messagebox.showwarning("Uyarı", "Geçerli bir model seçili değil. ComfyUI çalışıyor mu?"); return
        cnt = self.count_var.get(); linked = self.linked_var.get()
        for p in lines:
            self.jobs.append({"id": len(self.jobs) + 1, "prompt": p, "neg": neg, "w": int(w), "h": int(h),
                              "steps": steps, "ckpt": ckpt, "count": cnt, "linked": linked,
                              "status": "pending", "images": [], "error": ""})
        self.txt_prompts.delete("1.0", "end")
        self._render_queue(); self._show_tab("queue")

    def _start_queue(self):
        if self.processing:
            return
        if not comfy_alive():
            messagebox.showerror("ComfyUI kapalı", "Önce ComfyUI'yi başlat (Gereksinimler sekmesi)."); return
        if not any(j["status"] == "pending" for j in self.jobs):
            messagebox.showinfo("Kuyruk", "Bekleyen iş yok. Önce 'Üret' sekmesinden ekle."); return
        self.processing = True
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        import random
        while True:
            job = next((j for j in self.jobs if j["status"] == "pending"), None)
            if not job:
                break
            job["status"] = "running"; self.ui_q.put(("queue", None))
            try:
                base_seed = random.randint(0, 10**9)
                for i in range(job["count"]):
                    seed = base_seed if (job["count"] == 2 and job["linked"]) else random.randint(0, 10**9)
                    p = job["prompt"]
                    if job["count"] == 2:
                        p += ", wide cinematic shot" if i == 0 else ", close-up shot"
                    wf = build_workflow(p, job["neg"], job["w"], job["h"], job["steps"], seed, job["ckpt"])
                    resp = json.loads(comfy_post("/prompt", {"prompt": wf}))
                    pid = resp.get("prompt_id")
                    if not pid:
                        raise RuntimeError("kuyruğa alınamadı")
                    img = self._wait_done(pid)
                    if not img:
                        raise RuntimeError("görsel alınamadı")
                    path = self._save_image(img)
                    if path:
                        job["images"].append(path); self.gallery.insert(0, path)
                        self.ui_q.put(("queue", None)); self.ui_q.put(("gallery", path))
                job["status"] = "done"
            except Exception as e:
                job["status"] = "error"; job["error"] = str(e)[:60]
            self.ui_q.put(("queue", None))
        self.processing = False
        self.ui_q.put(("queue", None))

    def _wait_done(self, pid):
        for _ in range(200):
            time.sleep(2)
            try:
                hist = json.loads(comfy_get("/history/" + pid, timeout=10))
            except Exception:
                continue
            job = hist.get(pid)
            if job and job.get("outputs"):
                for node in job["outputs"].values():
                    if node.get("images"):
                        return node["images"][0]
            if job and job.get("status", {}).get("status_str") == "error":
                return None
        return None

    def _save_image(self, img):
        fn = img["filename"]
        url = ("/view?filename=" + urllib.parse.quote(fn) +
               "&subfolder=" + urllib.parse.quote(img.get("subfolder", "")) +
               "&type=" + img.get("type", "output"))
        blob = comfy_get(url, timeout=60)
        out = IMAGES / fn
        out.write_bytes(blob)
        return str(out)

    def _clear_done(self):
        self.jobs = [j for j in self.jobs if j["status"] != "done"]; self._render_queue()

    def _clear_all(self):
        if not self.processing:
            self.jobs = []; self._render_queue()

    def _render_queue(self):
        for w in self.q_inner.winfo_children():
            w.destroy()
        if not self.jobs:
            tk.Label(self.q_inner, text="Kuyruk boş. 'Üret' sekmesinden prompt ekle.", bg=SURF, fg=DIM, font=("Segoe UI", 11)).pack(pady=40)
            return
        cols = {"pending": (DIM, "Bekliyor"), "running": (PRIMARY, "Üretiliyor…"), "done": (GREEN, "Bitti ✓"), "error": (RED, "Hata")}
        for j in self.jobs:
            row = tk.Frame(self.q_inner, bg=SURF2); row.pack(fill="x", pady=5, padx=4)
            c, label = cols[j["status"]]
            tk.Label(row, text="●", bg=SURF2, fg=c, font=("Segoe UI", 14)).pack(side="left", padx=(10, 6))
            info = tk.Frame(row, bg=SURF2); info.pack(side="left", fill="x", expand=True, pady=8)
            tk.Label(info, text=j["prompt"][:80], bg=SURF2, fg=TXT, font=("Segoe UI", 10), anchor="w").pack(anchor="w")
            meta = f"{'Çiftli' if j['count']==2 else 'Tekli'} · {'bağlı' if (j['linked'] and j['count']==2) else 'bağımsız'} · {j['w']}×{j['h']} · {j['steps']} adım"
            if j["error"]:
                meta += " · " + j["error"]
            tk.Label(info, text=meta, bg=SURF2, fg=DIM, font=("Segoe UI", 9), anchor="w").pack(anchor="w")
            tk.Label(row, text=label, bg=SURF2, fg=c, font=("Segoe UI", 10, "bold")).pack(side="right", padx=14)

    def _load_existing_gallery(self):
        for p in sorted(IMAGES.glob("*.png"), key=lambda x: x.stat().st_mtime, reverse=True):
            self.gallery.append(str(p))
        self._render_gallery()

    def _render_gallery(self):
        for w in self.g_inner.winfo_children():
            w.destroy()
        self.thumbs.clear()
        if not self.gallery:
            tk.Label(self.g_inner, text="Henüz görsel yok.", bg=SURF, fg=DIM, font=("Segoe UI", 11)).pack(pady=40)
            return
        col = 0; rowf = None
        for i, path in enumerate(self.gallery[:60]):
            if i % 4 == 0:
                rowf = tk.Frame(self.g_inner, bg=SURF); rowf.pack(anchor="w")
            try:
                img = tk.PhotoImage(file=path)
                fac = max(1, img.width() // 230)
                thumb = img.subsample(fac, fac)
                self.thumbs.append(thumb)
                b = tk.Button(rowf, image=thumb, bg=SURF2, relief="flat", bd=0, cursor="hand2",
                              command=lambda p=path: self._open_full(p))
                b.pack(side="left", padx=6, pady=6)
            except Exception:
                pass

    def _open_full(self, path):
        try:
            top = tk.Toplevel(self.root); top.title(Path(path).name); top.configure(bg="#000")
            img = tk.PhotoImage(file=path)
            self._full_ref = img
            tk.Label(top, image=img, bg="#000").pack()
            tk.Label(top, text=path, bg="#000", fg=DIM, font=("Segoe UI", 9)).pack(pady=6)
        except Exception as e:
            messagebox.showinfo("Görsel", str(path))

    # ───────── Gereksinimler ─────────
    def _pick_comfy(self):
        d = filedialog.askdirectory(title="ComfyUI klasörünü seç")
        if d:
            self.cfg["comfy_path"] = d; save_cfg(self.cfg)
            self.comfy_path_lbl.config(text=d)
            threading.Thread(target=self._scan_requirements, daemon=True).start()

    def _comfy_python(self):
        """ComfyUI venv python yolunu bul."""
        p = self.cfg.get("comfy_path")
        if not p:
            return None
        for cand in ("venv/Scripts/python.exe", "python_embeded/python.exe", ".venv/Scripts/python.exe"):
            fp = Path(p) / cand
            if fp.exists():
                return str(fp)
        return None

    def _scan_requirements(self):
        self.ui_q.put(("reqlog", "Taranıyor…"))
        rows = []
        # 1) Python
        pyver = sys.version_info
        py_ok = (3, 10) <= (pyver.major, pyver.minor) <= (3, 12)
        rows.append({"ad": "Python " + REQ["python"]["ver"], "ok": py_ok,
                     "detay": f"Çalışan: {pyver.major}.{pyver.minor}.{pyver.micro}",
                     "btn": ("İndirme sayfası", lambda: webbrowser.open(REQ["python"]["url"]))})
        # 2) ComfyUI
        alive = comfy_alive()
        cpy = self._comfy_python()
        comfy_ok = alive or bool(cpy)
        cdet = "Çalışıyor (port 8188) ✓" if alive else ("Klasör seçildi, kapalı" if cpy else "Bulunamadı")
        cbtn = ("ComfyUI'yi başlat", self._start_comfy) if (cpy and not alive) else ("İndirme sayfası", lambda: webbrowser.open(REQ["comfyui"]["url"]))
        rows.append({"ad": "ComfyUI (motor)", "ok": comfy_ok, "detay": cdet, "btn": cbtn})
        # 3) PyTorch (GPU'ya gore)
        torch_cmd = self.gpu.get("torch", REQ["torch_nvidia"])
        rows.append({"ad": f"PyTorch — {self.gpu.get('backend','?')}", "ok": alive,
                     "detay": ("ComfyUI çalışıyorsa kurulu ✓" if alive else torch_cmd),
                     "btn": ("Otomatik kur (venv'e)", self._install_torch) if cpy else ("Komutu kopyala", lambda c=torch_cmd: self._copy(c))})
        # 4) SDXL model
        self.ckpts = comfy_checkpoints() if alive else []
        model_ok = any("xl_base" in c.lower() or "sd_xl" in c.lower() for c in self.ckpts)
        mdet = ("Bulundu: " + ", ".join(self.ckpts)) if self.ckpts else "ComfyUI kapalı — kontrol edilemedi"
        rows.append({"ad": "SDXL modeli — " + REQ["model"]["ver"], "ok": model_ok, "detay": mdet,
                     "btn": ("Modeli otomatik indir", self._download_model) if self.cfg.get("comfy_path") else ("İndirme sayfası", lambda: webbrowser.open(REQ["model"]["url"]))})
        self.ui_q.put(("reqrows", rows))
        self.ui_q.put(("reqlog", ""))

    def _render_req_rows(self, rows):
        for w in self.req_list.winfo_children():
            w.destroy()
        for r in rows:
            card = tk.Frame(self.req_list, bg=SURF2); card.pack(fill="x", pady=5)
            tk.Label(card, text=("✓" if r["ok"] else "✗"), bg=SURF2, fg=(GREEN if r["ok"] else RED), font=("Segoe UI", 14, "bold")).pack(side="left", padx=(12, 8), pady=10)
            box = tk.Frame(card, bg=SURF2); box.pack(side="left", fill="x", expand=True)
            tk.Label(box, text=r["ad"], bg=SURF2, fg=TXT, font=("Segoe UI", 10, "bold"), anchor="w").pack(anchor="w", pady=(8, 0))
            tk.Label(box, text=r["detay"], bg=SURF2, fg=DIM, font=("Segoe UI", 9), anchor="w", wraplength=700, justify="left").pack(anchor="w", pady=(0, 8))
            txt, cmd = r["btn"]
            ttk.Button(card, text=txt, style="Ghost.TButton", command=cmd).pack(side="right", padx=12)

    def _copy(self, text):
        self.root.clipboard_clear(); self.root.clipboard_append(text)
        self.ui_q.put(("reqlog", "Komut panoya kopyalandı: " + text))

    def _start_comfy(self):
        cpy = self._comfy_python()
        p = self.cfg.get("comfy_path")
        if not cpy or not p:
            messagebox.showwarning("ComfyUI", "Önce ComfyUI klasörünü seç (venv içermeli)."); return
        main = Path(p) / "main.py"
        if not main.exists():
            messagebox.showwarning("ComfyUI", "main.py bulunamadı — doğru klasör mü?"); return
        flag = self.gpu.get("flag", "")
        args = [cpy, str(main), "--listen", "127.0.0.1", "--port", "8188"]
        if flag:
            args.append(flag)
        env = dict(os.environ); env["PYTHONUTF8"] = "1"; env["PYTHONIOENCODING"] = "utf-8"
        try:
            subprocess.Popen(args, cwd=p, env=env,
                             creationflags=subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0)
            self.ui_q.put(("reqlog", f"ComfyUI başlatılıyor ({flag or 'varsayılan'})… 30 sn içinde hazır olur."))
        except Exception as e:
            messagebox.showerror("ComfyUI", str(e))

    def _install_torch(self):
        cpy = self._comfy_python()
        if not cpy:
            messagebox.showwarning("PyTorch", "Önce ComfyUI klasörünü seç (venv içermeli)."); return
        cmd = self.gpu.get("torch", REQ["torch_nvidia"]).replace("pip install", "").strip().split()

        def run():
            self.ui_q.put(("reqlog", "PyTorch kuruluyor… (birkaç dk, internet gerekir)"))
            try:
                subprocess.run([cpy, "-m", "pip", "install", *cmd], check=True)
                self.ui_q.put(("reqlog", "PyTorch kuruldu ✓ — ComfyUI'yi yeniden başlat."))
            except Exception as e:
                self.ui_q.put(("reqlog", "PyTorch kurulamadı: " + str(e)[:120]))
        threading.Thread(target=run, daemon=True).start()

    def _download_model(self):
        p = self.cfg.get("comfy_path")
        if not p:
            messagebox.showwarning("Model", "Önce ComfyUI klasörünü seç."); return
        dest_dir = Path(p) / "models" / "checkpoints"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / "sd_xl_base_1.0.safetensors"
        if dest.exists():
            messagebox.showinfo("Model", "Model zaten var:\n" + str(dest)); return

        def run():
            self.ui_q.put(("reqlog", "SDXL modeli indiriliyor (~6.5 GB)… Bu uzun sürebilir."))
            try:
                ctx = ssl.create_default_context()
                ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
                req = urllib.request.Request(REQ["model"]["dl"], headers={"User-Agent": "RankiTube"})
                with urllib.request.urlopen(req, timeout=60, context=ctx) as r, open(dest, "wb") as f:
                    total = int(r.headers.get("Content-Length", 0)); got = 0; last = 0
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk); got += len(chunk)
                        if total and got - last > (50 << 20):
                            last = got
                            self.ui_q.put(("reqlog", f"İndiriliyor… %{got*100//total}  ({got>>20}/{total>>20} MB)"))
                self.ui_q.put(("reqlog", "Model indirildi ✓ — ComfyUI'yi yeniden başlat."))
            except Exception as e:
                self.ui_q.put(("reqlog", "Model indirilemedi: " + str(e)[:140] + "  (tarayıcıdan elle indirebilirsin)"))
        threading.Thread(target=run, daemon=True).start()

    # ───────── Açılış + UI döngüsü ─────────
    def _startup_checks(self):
        self.gpu = detect_gpu()
        self.ui_q.put(("gpu", self.gpu))
        self._refresh_status()
        self._scan_requirements()

    def _refresh_status(self):
        alive = comfy_alive()
        self.ckpts = comfy_checkpoints() if alive else []
        self.ui_q.put(("status", alive))

    def _poll_ui(self):
        try:
            while True:
                kind, payload = self.ui_q.get_nowait()
                if kind == "status":
                    if payload:
                        self.status_lbl.config(text="● ComfyUI bağlı", fg=GREEN)
                        if self.ckpts:
                            pref = next((c for c in self.ckpts if "xl_base" in c.lower() or "sd_xl" in c.lower()), self.ckpts[0])
                            self.cmb_model.config(values=self.ckpts); self.cmb_model.set(pref)
                    else:
                        self.status_lbl.config(text="● ComfyUI kapalı", fg=RED)
                        self.cmb_model.config(values=["model yok"]); self.cmb_model.set("model yok")
                elif kind == "gpu":
                    self.gpu_lbl.config(text=payload["name"])
                    self.gpu_back.config(text=f"Üretici: {payload['vendor']}  ·  Önerilen motor: {payload['backend']}  ·  Başlatma: ComfyUI {payload['flag'] or '(bayraksız)'}")
                elif kind == "queue":
                    self._render_queue()
                elif kind == "gallery":
                    self._render_gallery()
                elif kind == "reqrows":
                    self._render_req_rows(payload)
                elif kind == "reqlog":
                    self.req_log.config(text=payload)
        except queue.Empty:
            pass
        # periyodik durum
        if not hasattr(self, "_tick"):
            self._tick = 0
        self._tick += 1
        if self._tick % 50 == 0:   # ~ her 7.5 sn
            threading.Thread(target=self._refresh_status, daemon=True).start()
        self.root.after(150, self._poll_ui)


if __name__ == "__main__":
    root = tk.Tk()
    app = RenderApp(root)
    root.mainloop()
