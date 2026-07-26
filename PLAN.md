# Render — Açık Kaynak Dönüşüm Durumu

> Son güncelleme: 26 Temmuz 2026
> Kod yazıldı, **gerçek donanımda uçtan uca doğrulandı**. Yayına çıkmadan önce
> yapılacaklar aşağıda — ikisi senin kararın.

## Amaç

Programı GitHub'da açık kaynak yayınlamak: kullanıcı kendi ekran kartına uygun
kütüphaneleri indirebilsin, arayüz çok dilli olsun, repo yayınlanabilir kalitede olsun.

## Alınan kararlar

| Konu | Karar |
|---|---|
| Diller | Türkçe, İngilizce, İspanyolca, Almanca, Fransızca, Rusça (`i18n/*.json`) |
| Arayüz | Sadece Tkinter masaüstü. Web arayüzü kaldırıldı |
| Kurulum | Tam otomatik sihirbaz (Kurulum sekmesi) |
| Lisans | MIT |
| İsim | **Hâlâ karar verilmedi** — şu an her yerde "Render" |

## Yapıldı

- **Repo iskeleti** — `git init`, MIT lisans, `.gitignore`, `.gitattributes`
- **Mimari** — tek 762 satırlık dosya `core/` (Tkinter yok, tek başına test edilebilir)
  ve `ui/` olarak ayrıldı; kurulum reçeteleri ve model kataloğu `backends.json` /
  `models.json` veri dosyalarına taşındı
- **6 dil** — 172 anahtar, hepsi birebir tutarlı; ilk açılışta sistem dilinden algılanıyor
- **Kurulum sihirbazı** — GPU tespiti (Windows/Linux/macOS), AMD kartlarının gfx hedefine
  eşlenmesi, Windows'ta resmî hazır ComfyUI arşivi, diğer platformlarda git clone + venv
- **Üç model mimarisi** — `checkpoint` (SDXL ve tek dosya checkpoint'ler), `flux2`
  (FLUX.2 klein) ve `z-image` (Z-Image Turbo). Üçü de gerçek üretimle doğrulandı
- **Motor günlüğü** kurulum klasöründeki `engine.log`'a yazılıyor; motor açılmazsa
  Kurulum sekmesi son satırları gösteriyor. Kuyruk, ölmüş motoru ~7 saniyede fark ediyor
- **Model seçici mimari-farkında** — işler rol→dosya eşlemesi taşıyor, kurulu modeller
  loader düğümlerine sorularak bulunuyor, katalog girdileri kendi adım/cfg/boyut
  varsayılanlarını getiriyor
- **Testler** — `python -m tests.smoke` (130 kontrol) ve `python -m tests.ui_smoke`
  (6 sekme × 6 dil × 2 tema). Test çatısı yok, bağımlılık yok
- **Dokümantasyon** — README (EN + TR), CONTRIBUTING, `docs/model-architectures.md`,
  `docs/gpu-backend-research-2026-07-24.md`

## Gerçek donanımda doğrulanan (26 Temmuz, RX 7800 XT)

| Aşama | Sonuç |
|---|---|
| Motor kurulumu | 1,6 GB, 7,3 dk. **7-Zip olmadan** açıldı (System32 bsdtar) |
| ROCm | `torch 2.9.1+rocm7.2.1`, `cuda_available=True`, 16368 MB VRAM |
| Motor başlatma | 79 sn (ROCm ilk yükleme), `/api` öneki probu çalıştı |
| SDXL indirme | 6,6 GB, 17,7 dk, bayt bayt `Content-Length` ile aynı |
| SDXL üretimi | 1024×1024, 24 adım, 100 sn (model yüklemesi dahil) |
| FLUX.2 indirme | 8,3 GB (3 dosya), 27,7 dk |
| FLUX.2 üretimi | 1024×1024, 4 adım, **20 sn** |
| Z-Image üretimi | 1024×1024, 8 adım, 186 sn (19 sn/adım) |
| int8 kuantizasyon | ❌ **motoru çökertiyor** — `torch._int_mm` erişim ihlali, EK 4 |

Kurulum sırasında araştırmanın iki yanlışı da ortaya çıktı ve kaynak koddan düzeltildi —
detaylar araştırma belgesinin "EK 2" bölümünde.

## Yayına çıkmadan önce yapılacaklar

- [ ] **Proje ismine karar ver.** Şu an "Render". Değişirse dokunulacak yerler:
      `core/__init__.py` (`APP_NAME`, `SOURCE_URL`), README başlıkları, `LICENSE` telif satırı
- [ ] **`SOURCE_URL`'i düzelt** — `core/__init__.py` içinde `github.com/canak/render`
      yer tutucusu. Hakkında sekmesindeki iki düğme ve README'deki `git clone` adresi buraya bakıyor
- [ ] GitHub'a push (uzak depo ve kimlik bilgileri sende)

## Sonraya bırakılanlar

- **HiDream-O1 mimarisi.** Üç adaydan en zoru olduğu anlaşıldı: şablonu düz bir
  metin-görsel iş akışı değil, `ComfySwitchNode`'larla dallanıp referans görselle
  düzenleme de yapıyor, üstüne promptu Gemma 4 ile yeniden yazan bir alt-grafik taşıyor.
  Metin-görsel yolunun anahtarlardan ayıklanması gerekiyor. Lisansı en temiz olan (MIT)
  olduğu için yine de değer. Detay `docs/model-architectures.md` ve `models.json`'daki
  `blocked_on` notunda
- **`patientx-cfz/comfyui-rocm` incelenmedi.** Bizim sihirbazın AMD'ye özel hali
- **Rehber sekmesi sadeleşti.** Orijinaldeki difüzyon/CFG/örnekleyici kavram anlatımı
  yerine 7 pratik bölüm var. Derinlik istenirse ayrı bir `docs/` sayfası daha uygun
  (6 dile çevrilmesi gerekmez)

## Verilen kararlar (sonraya bırakılmadı, karara bağlandı)

- **WSL2 + ROCm sihirbaza eklenmiyor.** Sihirbaz onu otomatikleştiremiyor (yönetici
  yetkisi, yeniden başlatma, dağıtım kurulumu, `librocdxg`'nin kaynaktan derlenmesi) ve
  native Windows ROCm bu donanımda çalışıyor. WSL2 kullanıcısı dışlanmıyor: uygulama
  portu dinleyen her motora bağlanıyor. Tam gerekçe araştırma belgesinin "EK 3"ünde
- **Kuantize varyantlar tercih edildi.** 16 GB hedef kart için FLUX.2 fp8 ve Z-Image int8.
  Bedeli: macOS'ta ikisi de sunulmuyor (MPS fp8/int8 hesaplayamıyor), orada SDXL varsayılan

## Kaynak belgeler

- [docs/gpu-backend-research-2026-07-24.md](docs/gpu-backend-research-2026-07-24.md) —
  kurulum matrisi + gerçek kurulumdan gelen düzeltmeler. ⚠️ Sürüm ve URL bilgisi hızlı
  eskir; birkaç ay sonra yeniden doğrulanmalı
- [docs/model-architectures.md](docs/model-architectures.md) — grafikler ve yeni mimari
  ekleme yöntemi
- Orijinal tek dosyalık sürüm ilk commit'te: `git show a77cc8b`
