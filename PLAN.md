# Free AI Image Generator — Açık Kaynak Dönüşüm Durumu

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
| İsim | **Free AI Image Generator** (26 Temmuz 2026'da kararlaştırıldı) |

## Yapıldı

- **Repo iskeleti** — `git init`, MIT lisans, `.gitignore`, `.gitattributes`
- **Mimari** — tek 762 satırlık dosya `core/` (Tkinter yok, tek başına test edilebilir)
  ve `ui/` olarak ayrıldı; kurulum reçeteleri ve model kataloğu `backends.json` /
  `models.json` veri dosyalarına taşındı
- **6 dil** — 172 anahtar, hepsi birebir tutarlı; ilk açılışta sistem dilinden algılanıyor
- **Kurulum sihirbazı** — GPU tespiti (Windows/Linux/macOS), AMD kartlarının gfx hedefine
  eşlenmesi, Windows'ta resmî hazır ComfyUI arşivi, diğer platformlarda git clone + venv
- **Dört model mimarisi** — `checkpoint` (SDXL ve tek dosya checkpoint'ler), `flux2`
  (FLUX.2 klein), `z-image` (Z-Image Turbo) ve `hidream-o1`. Dördü de gerçek üretimle
  doğrulandı; `models.json`'daki `candidates` listesi **ilk kez boş**
- **Motor günlüğü** kurulum klasöründeki `engine.log`'a yazılıyor; motor açılmazsa
  Kurulum sekmesi son satırları gösteriyor. Kuyruk, ölmüş motoru ~7 saniyede fark ediyor
- **İndirme hızı** ilerleme satırında görünüyor (kısıtlanan sunucu ile büyük dosyayı
  ayırt etmek için — iptal + yeniden başlat kaldığı yerden devam eder), **çalışan iş
  süre sayıyor**, kurulu modeller listede işaretli
- **Model seçici mimari-farkında** — işler rol→dosya eşlemesi taşıyor, kurulu modeller
  loader düğümlerine sorularak bulunuyor, katalog girdileri kendi adım/cfg/boyut
  varsayılanlarını getiriyor
- **Testler** — `tests.smoke` (166 kontrol), `tests.ui_smoke` (6 sekme × 6 dil × 2 tema)
  ve `tests.live` (gerçek motora karşı arayüzü sürüyor: model seç → prompt ekle →
  kuyruğu başlat → galeriyi doğrula, 17 kontrol). Test çatısı yok, bağımlılık yok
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
| HiDream-O1 üretimi | 1024×1024, 40 adım, 120 sn (2 sn/adım) |
| int8 kuantizasyon | ❌ **motoru çökertiyor** — `torch._int_mm` erişim ihlali, EK 4 |
| fp8 kuantizasyon | ✅ üç modelde de sorunsuz (FLUX.2, Z-Image kodlayıcısı, HiDream) |

Kurulum sırasında araştırmanın iki yanlışı da ortaya çıktı ve kaynak koddan düzeltildi —
detaylar araştırma belgesinin "EK 2" bölümünde.

## Yayına çıkmadan önce yapılacaklar

- [x] ~~Proje ismine karar ver~~ — **Free AI Image Generator**. Uygulandı:
      `core/__init__.py` (`APP_NAME` + `APP_SLUG`), README başlıkları, `LICENSE` telif
      satırı, başlatıcı yorumları. Çeviri metinlerindeki gömülü isim `{app}` yer
      tutucusuna çevrildi, yani bundan sonra isim değişirse çevirilere dokunulmayacak.
      Kullanılmayan `app.title` anahtarı silindi (arayüz `APP_NAME`'i doğrudan okuyor)
- [x] ~~`SOURCE_URL`'i düzelt~~ — `https://github.com/belgeselci/free-ai-image-generator`.
      Hakkında sekmesindeki iki düğme ve README'lerdeki `git clone` satırı buna bakıyor
- [ ] **GitHub'da boş depo oluştur** — `belgeselci/free-ai-image-generator`, herkese açık.
      **README, .gitignore veya lisans eklenmeden** (hepsi depoda zaten var; eklenirse
      ilk push çakışır). Hazır bağlantı:
      `https://github.com/new?name=free-ai-image-generator&visibility=public`
- [ ] **Push** — `origin` remote'u eklendi, dal `main`. Kimlik bu makinede Git Credential
      Manager'da kayıtlı (`belgeselci`), ek kurulum gerekmiyor. Depo oluşturulunca
      `git push -u origin main` yeterli

## Sonraya bırakılanlar

- **Yeni model mimarileri.** Aday listesi boşaldı ama kapsanmayan mimariler var:
  SD 3.5, Qwen-Image, Chroma, FLUX.1 hattı. Yöntem `docs/model-architectures.md`'de
  yazılı ve dört kez işe yaradı — ComfyUI'nin şablonundan grafiği çıkar, girdi adlarını
  ve enum değerlerini çalışan motora sor, sonra gerçek üretimle doğrula
- **Hız paketleri denenmedi** — araştırma belgesinin EK 5'i. `patientx-cfz/comfyui-rocm`
  incelendi ve kapsam farkı net (o Windows+AMD, sadece kurulumcu; bu proje 5 arka uç,
  3 platform, model kataloğu, 6 dil). Ama benimsemeye değer bir şey buldu: triton,
  flash-attention ve sage-attention **kuruyor**, bizim kurulumumuzda hiçbiri yok ve
  motor temel `pytorch attention` kullanıyor. Z-Image'ın 19 sn/adımının muhtemel
  açıklaması bu. Denenmedi çünkü doğrulanmış bir kurulumu riske atıyor ve Windows+ROCm
  için triton'un doğru kaynağı belirsiz. Yapılacaklar listesi EK 5'te
- **RDNA2 ve öncesi AMD kartları Windows'ta CPU'ya düşüyor.** `comfyui-rocm` TheRock
  paketleriyle GCN5/Vega'ya kadar destekliyor; o kullanıcıyı oraya yönlendirmek
  dürüst bir seçenek olabilir
- **Adım seviyesinde ilerleme** eklenmedi. Motorun `/api/jobs` uç noktası adım sayısı
  vermiyor, o yalnızca WebSocket'te; standart kütüphanede WS istemcisi olmadığı için
  elle yazmak sıfır-bağımlılık sözüne değmedi. Yerine çalışan işte geçen süre sayacı var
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
