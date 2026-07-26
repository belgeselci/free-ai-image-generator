# Render — Açık Kaynak Dönüşüm Durumu

> Son güncelleme: 26 Temmuz 2026
> Kod yazıldı ve test edildi. **Yayına çıkmadan önce yapılacaklar aşağıda.**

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

- **Repo iskeleti** — `git init`, MIT lisans, `.gitignore`, `.gitattributes`, 3 commit
- **Mimari** — tek 762 satırlık dosya `core/` (Tkinter yok, tek başına test edilebilir)
  ve `ui/` olarak ayrıldı; kurulum reçeteleri ve model kataloğu koddan çıkıp
  `backends.json` / `models.json` veri dosyalarına taşındı
- **6 dil** — 171 anahtar, hepsi birebir tutarlı; ilk açılışta sistem dilinden algılanıyor.
  Dil eklemek = bir JSON dosyası + bir sözlük satırı, kod değişmiyor
- **Kurulum sihirbazı** — GPU tespiti (Windows/Linux/macOS), AMD kartlarının gfx hedefine
  eşlenmesi, Windows'ta resmî hazır ComfyUI arşivi (System32'deki bsdtar ile açılıyor,
  harici araç gerekmiyor), diğer platformlarda git clone + venv + torch + requirements.
  İndirmeler kaldığı yerden devam ediyor, iptal yarım dosya bırakmıyor, disk alanı önden kontrol
- **Araştırmadan gelen düzeltmeler** — cu121→cu130/cu126, Intel DirectML→XPU,
  CPU kullanıcısına CUDA torch kurma hatası, torch-directml'in tamamen çıkarılması,
  AMD Windows'ta nightly yerine kararlı `repo.amd.com` index'i, Python 3.14.1'in reddi
- **Güvenlik** — model indirmede sertifika doğrulaması geri geldi (eski `render_app.py:695`),
  motorun verdiği dosya adları yazılmadan önce yaprak isme indiriliyor
- **Testler** — `python -m tests.smoke` (94 kontrol) ve `python -m tests.ui_smoke`
  (6 sekme × 6 dil × 2 tema). Test çatısı yok, bağımlılık yok
- **Dokümantasyon** — README (EN + TR), CONTRIBUTING (dil/backend/mimari ekleme rehberi),
  `docs/showcase/` ve `docs/screenshots/`

## Yayına çıkmadan önce yapılacaklar

- [ ] **Proje ismine karar ver.** Şu an "Render" olarak geçiyor. Değişirse dokunulacak yerler:
      `core/__init__.py` (`APP_NAME`, `SOURCE_URL`), README başlıkları, `LICENSE` telif satırı
- [ ] **`SOURCE_URL`'i düzelt** — `core/__init__.py` içinde şu an `github.com/canak/render`
      yer tutucusu. Hakkında sekmesindeki "Kaynak kod" ve "Sorun bildir" düğmeleri buraya gidiyor.
      README'deki `git clone` adresi de aynı
- [ ] **Sihirbazı gerçek kurulumla dene.** Kod yazıldı ama uçtan uca çalıştırılmadı:
      ComfyUI arşivi indirme (~1,8 GB) + açma + motoru başlatma + SDXL indirme (~6,9 GB) +
      gerçek bir görsel üretme. Bu tek gerçek doğrulama adımı ve ~9 GB indirme demek
- [ ] GitHub'a push (uzak depo ve kimlik bilgileri kullanıcıda)

## Sonraya bırakılanlar

- **Yeni model mimarileri.** Şu an sadece `checkpoint` grafiği var (SDXL ve tek dosya
  checkpoint'ler). FLUX.2 klein 4B, HiDream-O1 ve Z-Image Turbo araştırıldı, lisansları uygun,
  hesapsız indirilebilirliği doğrulandı — ama grafikleri yazılmadı. `models.json` içinde
  `candidates` altında, her biri için neyin eksik olduğu yazılı. Test edilemeyen bir grafik
  yazmak, kullanıcıya gigabaytları indirttikten sonra patlamak demek olduğu için bilinçli
  olarak bekletildi
- **Rehber sekmesi sadeleşti.** Orijinaldeki difüzyon/CFG/örnekleyici kavram anlatımı yerine
  7 pratik bölüm var. Derinlik istenirse ayrı bir `docs/` sayfası daha uygun olur
  (6 dile çevrilmesi gerekmez)
- **WSL2 + ROCm** arka uç olarak eklenmedi. Araştırmaya göre RX 7800 XT'yi adıyla listeleyen
  tek yol ve tam ROCm yığınını veriyor, ama kurulumu bir Linux dağıtımı kurmayı gerektiriyor —
  sihirbazın kapsamına girer mi, karar verilmeli
- **`patientx-cfz/comfyui-rocm` incelenmedi.** Bizim sihirbazın AMD'ye özel hali;
  ya öğrenilecek bir referans ya da farkımızı netleştirmemiz gereken bir işaret

## Kaynak belgeler

- [docs/gpu-backend-research-2026-07-24.md](docs/gpu-backend-research-2026-07-24.md) —
  kurulum matrisi, iki araştırma turu. ⚠️ Bu alan hızlı eskiyor; birkaç ay sonra
  sürüm numaraları ve URL'ler yeniden doğrulanmalı
- Orijinal tek dosyalık sürüm ilk commit'te duruyor: `git show a77cc8b`
