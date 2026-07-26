# Render Modülü — Açık Kaynak Dönüşüm Planı

> Durum: **BEKLEMEDE** · Son inceleme: 24 Temmuz 2026
> Diğer projeler bitince buradan devam edilecek.

## Amaç

Mevcut programı GitHub'da açık kaynak olarak yayınlamak. Bunun için gereken üç şey:
kullanıcının ekran kartına uygun kütüphaneleri kendi indirebilmesi, çok dil desteği,
ve yayınlanabilir kalitede temiz bir repo.

## Alınan kararlar

| Konu | Karar |
|---|---|
| Diller | Türkçe, İngilizce, İspanyolca, Almanca, Fransızca, Rusça (6 dil, JSON dosyaları) |
| Arayüz | Sadece Tkinter masaüstü uygulaması. Web arayüzü (`server.py` + `index.html`) kaldırılacak |
| Kurulum | Tam otomatik sihirbaz — uygulama ComfyUI'yi indirsin, venv kursun, GPU'ya uygun torch'u kursun, modeli indirsin |
| Lisans | MIT |
| İsim | Sonra karar verilecek ("RankiTube Pro Render" mi, bağımsız yeni isim mi) |

## Mevcut durum tespiti (24 Temmuz 2026 taraması)

**Kod sağlam:** `render_app.py` (762 satır) ve `server.py` Python 3.14'te sorunsuz derleniyor.
Tkinter ve Pillow mevcut. `images/` klasöründe 8 Haziran 2026 tarihli 7 üretilmiş görsel var —
program o tarihte gerçekten çalışmış.

**Motor komple eksik:**

- ComfyUI C: ve D: sürücülerinde hiç yok
- Diskte hiç `.safetensors` model dosyası yok
- Sadece Python 3.14 ve 3.13 kurulu (programın kendi gereksinimi 3.10–3.12 diyor)
- `config.json` yok (ilk çalıştırmada oluşur, normal)
- Port 8188 kapalı

**Donanım:** AMD Radeon RX 7800 XT (16 GB, RDNA3) + entegre AMD Radeon Graphics.

**Eskimiş tavsiyeler:** Kod AMD için DirectML ve NVIDIA için `cu121` öneriyor; ikisi de 2026 için
güncelliğini yitirmiş. Doğru matris araştırıldı → **[docs/gpu-backend-research-2026-07-24.md](docs/gpu-backend-research-2026-07-24.md)**.

**Araştırmadan çıkan, planı değiştiren bulgular:**

- **Sihirbaz "git clone + venv + pip" yapmamalı.** ComfyUI artık her GPU ailesi için resmî, hazır derlenmiş
  Windows portable dağıtıyor (nvidia / nvidia_cu126 / amd / intel — 1.7–2.1 GB). Sihirbazın işi
  "doğru arşivi seç, indir, aç" olur. Kırılganlık büyük ölçüde ortadan kalkar; Python sürümü sorunu da biter.
  Linux/macOS'ta venv yolu gerekir — orada eski tasarım geçerli
- **Mevcut kodda iki gerçek hata var:** `render_app.py:106` Intel'i DirectML'e yönlendiriyor (doğrusu XPU),
  `render_app.py:107` CPU kullanıcısına CUDA torch'u kurduruyor (doğrusu `whl/cpu`)
- **DirectML sunulmamalı.** 2024'ten beri terk edilmiş, torch 2.4.1'e pinli; ComfyUI'nin kendi kaynak kodunda
  "kullanmayın" uyarısı var. RX 7800 XT dahil RDNA3, Windows'ta **resmen ROCm destekli**
- **NVIDIA iki dala ayrılmalı:** CUDA 13 Pascal/Maxwell/Volta'yı düşürdü → GTX 900/10 serisi `cu126` almalı
- **Otomatik model indirici için kritik:** HuggingFace'te FLUX.1/FLUX.2-dev, SD3.5 gibi repo'lar *kapılı* —
  anonim indirme 401 döner. Kapılılık `api/models/<id>` üzerinden `gated` alanı okunarak tespit edilmeli
  (README isteği kapılı repo'da bile 200 döner, yanıltıcı). Kapısız + Apache-2.0 varsayılan:
  **FLUX.2 klein 4B fp8** (~8.3 GB, 4 adım). SDXL ekosistem seçeneği olarak kalabilir
- **ComfyUI API'si sağlam:** kullandığımız 5 uç noktanın hiçbirinde kırıcı değişiklik yok. Sadece
  `/api/` öneki tercih edilmeli ve VRAM bayrakları (`--lowvram` vb.) artık **gönderilmemeli** —
  v0.28.0'da dinamik VRAM varsayılan oldu, elle bayrak geçmek onu devre dışı bırakıyor

**İkinci araştırma turundan (aynı gün, AMD/Windows derinlemesine — belgenin "EK" bölümü):**

- **AMD/Windows için kararlı bir kanal bulundu:** `https://repo.amd.com/rocm/whl-multi-arch/` —
  nightly değil, ROCm 7.14 üretim, Python 3.10–3.14, `torch[device-gfx1101]` gibi mimari "extra"ları var
  (`device-all` ile hepsi birden). ComfyUI README'sinin önerdiği nightly index'te ise **açık bir bug var**
  (gfx1100'de `hipErrorInvalidImage`). Sihirbaz kararlı kanalı kullanmalı
- **RX 7800 XT'nin Windows desteği hakkında kesin dil kullanılmamalı.** AMD'nin üç ayrı dokümanı
  birbiriyle çelişiyor: mimari (gfx1101) destekli ve wheel'ler çalışıyor, ama tam olarak bu SKU
  PyTorch-on-Windows kanalında doğrulanmış listede değil
- **DirectML sadece "önerilmiyor" değil, kurulamıyor:** güncel ComfyUI bağımlılıkları torch ≥2.5 istiyor,
  torch-directml `torch==2.4.1`'e pinli — bağımlılık grafiği çözülmüyor
- **Prior art incelenmeli:** [patientx-cfz/comfyui-rocm](https://github.com/patientx-cfz/comfyui-rocm)
  tam olarak bizim yazacağımız sihirbazın AMD'ye özel hali — GPU'yu tanıyıp doğru wheel'leri kuruyor.
  Ya referans, ya "yeniden yazmaya değer mi?" sorusunun cevabı
- **Aday olarak WSL2 de masada:** RX 7800 XT'yi adıyla listeleyen tek yol ve tam ROCm yığınını veriyor,
  ama kurulum adımı en çok olan seçenek. Sihirbazın kapsamına girer mi, karar verilmeli

## Hedef yapı

```
├── app.py                 # giriş noktası (eski render_app.py)
├── core/
│   ├── gpu.py             # GPU tespiti — Windows/Linux/macOS
│   │                      #   (şu an sadece PowerShell Win32_VideoController var, çapraz platform değil)
│   ├── installer.py       # SİHİRBAZ: ComfyUI klonla → venv → doğru torch → model indir
│   ├── comfy.py           # ComfyUI API istemcisi (/prompt, /history, /view, /system_stats)
│   ├── workflow.py        # ComfyUI iş akışı üretimi
│   └── config.py
├── ui/                    # sekmeler, tema, widget'lar
├── i18n/  tr.json en.json es.json de.json fr.json ru.json
├── backends.json          # GPU → torch kurulum komutu + ComfyUI bayrağı eşleşmesi
└── README.md · LICENSE (MIT) · .gitignore · CONTRIBUTING.md
```

**`backends.json` neden ayrı:** Kurulum komutları koda gömülü olmasın. CUDA sürümü değişince veya
yeni bir arka uç çıkınca tek satır düzenlemeyle güncellenir; topluluk da PR atabilir.

## Aşamalar

1. Repo hazırlığı — `git init`, MIT LICENSE, `.gitignore` (`images/`, `__pycache__/`, `config.json`, `render_log.txt`)
2. Kodu `core/` + `ui/` olarak ayır (şu an metinler, GPU mantığı, kurulum kodu ve arayüz iç içe)
3. i18n altyapısı + 6 dil dosyası
4. **Kurulum sihirbazı** — asıl iş. İlerleme çubuğu, iptal edilebilirlik, hata kurtarma
5. Güvenlik düzeltmeleri (aşağıda)
6. RX 7800 XT üzerinde uçtan uca gerçek test — sihirbazı çalıştırmak hem motoru kurar hem sihirbazı kanıtlar
7. README (TR + EN) + ekran görüntüleri

## Düzeltilecek güvenlik pürüzleri

- `render_app.py:695` — model indirirken SSL doğrulaması kapatılıyor
  (`ctx.check_hostname = False`, `ctx.verify_mode = ssl.CERT_NONE`). Public kodda kalmamalı.
- `server.py:68` — `/images/` isteğinde dosya adı temizlenmiyor, dizin dışına çıkma riski.
  (Web arayüzü kaldırılacağı için muhtemelen kendiliğinden çözülür.)

## Silinecek / dönüştürülecek dosyalar

Hiçbiri içeriği aktarılmadan silinmeyecek:

- `server.py`, `index.html` → masaüstü kararı gereği kaldırılacak
- `KURULUM.txt`, `NASIL-KULLANILIR.txt`, `OZELLIKLER.txt`, `TANITIM.txt` → içerikleri README'ye taşınacak
- `images/` → `.gitignore`'a girecek, ama 2-3 örnek görsel `docs/` altına alınıp README'de vitrin olarak gösterilecek
- `__pycache__/`, `render_log.txt` → temizlenecek

## Açık işler

- [x] ~~GPU arka uç matrisi araştırması~~ — **tamamlandı 24 Temmuz 2026**,
      sonuç: [docs/gpu-backend-research-2026-07-24.md](docs/gpu-backend-research-2026-07-24.md).
      ⚠️ Bu alan hızlı eskiyor; işe dönerken **sürüm numaraları ve URL'ler yeniden doğrulanmalı**
      (özellikle torch sürümü, ROCm nightly index'i ve model bağlantıları).
- [ ] Proje ismine karar
- [ ] GitHub'a push kullanıcı tarafından yapılacak (uzak depo ve kimlik bilgileri onda)
