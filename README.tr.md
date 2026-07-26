# Free AI Image Generator

**Kurulumu gerçekten yapan bir kurulum sihirbazıyla yerel yapay zekâ görsel üretimi.**

Kendi ekran kartında görsel üreten küçük bir masaüstü uygulaması. Makinende
çalışan [ComfyUI](https://github.com/Comfy-Org/ComfyUI) ile konuşur — ve elinde
ComfyUI, PyTorch ya da model yoksa ekran kartını tanıyıp doğru olanları senin
için kurar.

Hesap yok, kredi yok, görsel başına ücret yok, yükleme yok. Altı dil.

[English README](README.md)

Tek prompt, birlikte geldiği dört model, hepsi aynı makinede üretildi —
*a red fox on wet asphalt at night, neon reflections, shallow depth of field,
cinematic*:

| FLUX.2 klein 4B · 4 adım · 20 sn | Stable Diffusion XL · 24 adım · 100 sn |
|---|---|
| ![FLUX.2 klein ile üretilmiş tilki](docs/showcase/flux2-klein-fox.jpg) | ![Stable Diffusion XL ile üretilmiş tilki](docs/showcase/sdxl-fox.jpg) |
| **HiDream-O1 · 40 adım · 120 sn** | **Z-Image Turbo · 8 adım · 186 sn** |
| ![HiDream-O1 ile üretilmiş tilki](docs/showcase/hidream-fox.jpg) | ![Z-Image Turbo ile üretilmiş tilki](docs/showcase/z-image-fox.jpg) |

---

## Bu proje neden var

Stable Diffusion'ı yerelde çalıştırmak ücretsiz. Çalışacak hale getirmek değil:
kartının CUDA mı ROCm mu XPU mu istediğini, dört CUDA derlemesinden hangisinin
senin GPU nesline uyduğunu, bu ay hangi Python sürümlerinin paketi olduğunu ve
hangi modeli hesap açmadan indirebileceğini çözmen gerekiyor.

Bu program o soruları makinene bakarak cevaplıyor, sonra kurulumu yapıyor.
Projenin bütün amacı bu. Geri kalan her şey — kuyruk, galeri, temalar — kolay
olan kısımdı.

## Ne yapar

- **Ekran kartını tanır** (Windows, Linux, macOS) ve uygun arka ucu seçer
- **Motoru senin için kurar** — Windows'ta kartına uygun resmî hazır ComfyUI
  arşivini indirir (içinde Python ve PyTorch zaten var); Linux ve macOS'ta
  ComfyUI'yi klonlayıp sanal ortam kurar
- **Model indirir** ve gigabaytlara girişmeden **önce** lisansını gösterir
- **Promptları kuyruğa dizer** — elli satır yapıştır, başlat, işine bak
- **Görselleri eşler** — aynı sahnenin geniş ve yakın çekimi, ortak tohumla
- **Her şeyi tek klasörde ve tek galeride** toplar
- **İngilizce, Türkçe, İspanyolca, Almanca, Fransızca ve Rusça konuşur**; ilk
  açılışta sistem dilinden anlar
- **Yalnızca standart kütüphaneyle çalışır.** İlk açılış için `pip install` yok

## Ne değildir

Bir düğüm editörü değil ve olmaya çalışmıyor. ComfyUI zaten öyle ve gayet iyi.
Bu program, sadece bir cümle yazıp resim almak istediğin durum için ön yüz.
ControlNet grafiklerine ve özel örnekleyicilere ihtiyacın varsa doğrudan
ComfyUI'yi aç — ikisi sorunsuz bir arada durur ve aynı model klasörünü paylaşır.

## Ekran görüntüleri

| Kurulum — kartı tanır, eksiği kurar | Üret |
|---|---|
| ![Kurulum sekmesi](docs/screenshots/setup-tab.png) | ![Üret sekmesi](docs/screenshots/generate-tab.png) |

![Galeri](docs/screenshots/gallery-tab.png)

## Gereksinimler

- **Python 3.10 – 3.14** (3.13 önerilir; tam olarak 3.14.1 reddedilir, aşağıya bak)
- **Tkinter** — Windows ve macOS'ta Python ile birlikte gelir. Linux'ta:
  `sudo apt install python3-tk` veya dağıtımının karşılığı
- Motor ve bir model için **yaklaşık 12 GB boş disk alanı**
- Ekran kartı şart değil. Yoksa işlemciye düşer ve görsel başına saniyeler
  değil dakikalar sürer

## Hızlı başlangıç

```bash
git clone https://github.com/belgeselci/free-ai-image-generator.git
cd free-ai-image-generator
python app.py
```

Windows'ta `start.bat` dosyasına çift tıklayabilirsin; Linux ve macOS'ta
`./start.sh`.

Sonra **Kurulum** sekmesini açıp **Motoru kur**'a bas. Sağ üstteki durum ışığı
yeşile döndüğünde **Üret**'e geç, prompt yaz, kuyruğa ekle.

## Ekran kartı desteği

| Kartın | Arka uç | Motor nasıl kurulur |
|---|---|---|
| NVIDIA, RTX 20 serisi ve sonrası | CUDA 13.0 | Hazır arşiv (Windows) veya venv |
| NVIDIA GTX 900 / 10 serisi, Titan V | CUDA 12.6 | Hazır arşiv (Windows) veya venv |
| AMD RDNA 3 / 3.5 / 4 (RX 7000, 8000S, 9000) | ROCm 7.14 | Hazır arşiv (Windows) veya venv |
| AMD, Windows'ta RDNA 3'ten eski | İşlemci | Windows için ROCm bunları kapsamıyor |
| AMD, Linux | ROCm 7.2 | venv |
| Intel Arc, yeni entegre Arc | XPU | Hazır arşiv (Windows) veya venv |
| Apple Silicon, macOS 14+ | Metal (MPS) | venv |
| Diğer her şey | İşlemci | venv |

Açıkça söylenmesi gereken iki nokta:

- **AMD'de Windows desteği resmî olarak "mimari destekli" seviyesinde.** AMD'nin
  kendi belgeleri hangi kart modellerinin doğrulandığı konusunda birbiriyle
  çelişiyor: ROCm uyumluluk matrisi, HIP SDK gereksinimler sayfasından ve
  AMD'nin kendi derleme projesinin "yayına hazır" işaretinden daha az kart
  listeliyor. Paketler var ve çalışıyor, ama AMD'nin doğrulanmış listesinde
  olmayan bir RDNA 3 kartındaysan desteklenen yolun biraz dışındasın.
- **`torch-directml` sunulmuyor.** Eylül 2024'ten beri güncellenmedi,
  `torch==2.4.1`'e sabitli ve bu artık güncel ComfyUI bağımlılıklarıyla
  çözülmüyor; ComfyUI'nin kendi kaynak kodu da kullanmamanı söyleyen bir uyarı
  basıyor.

Kurulum komutları kodda değil [`backends.json`](backends.json) içinde. Bir
üretici index adresini değiştirdiğinde değişmesi gereken tek şey o dosya.

**Motorun zaten var mı?** Uygulama, motor portunu dinleyen her şeye bağlanır —
kim başlatmış olursa olsun: kendi kurduğun ComfyUI, resmî Desktop uygulaması, ya
da WSL2 içinde çalışan bir kopya. Uygulamanın onu başlatıp durdurabilmesini de
istiyorsan Kurulum sekmesinden *Mevcut kurulumu seç* ile klasörü göster. WSL2
bilinçli olarak sihirbazın kurulum yollarından biri değil; gerekçesi
[araştırma notlarında](docs/gpu-backend-research-2026-07-24.md).

## Modeller

Bir model üç barajı geçtikten sonra sunulur: ağırlıklar hesapsız iniyor olacak,
grafiği yazılmış olacak, ve biriyle gerçekten görsel üretilmiş olacak.

| Model | Lisans | İndirme | Adım | Bir 1024² görsel | Not |
|---|---|---|---|---|---|
| **FLUX.2 klein 4B (fp8)** | Apache-2.0 | 8,3 GB | 4 | **20 sn** | Önerilen. Distilled olduğu için açık ara en hızlısı. Negatif prompt kullanmıyor. macOS'ta yok — fp8 MPS'te hesaplanamıyor |
| Stable Diffusion XL 1.0 | OpenRAIL++-M | 6,6 GB | 24 | 100 sn | Tek dosya, Apple Silicon dahil her yerde çalışır, LoRA ve ControlNet ekosistemi eşsiz |
| HiDream-O1-Image (fp8) | **MIT** | 8,1 GB | 40 | 120 sn | Dördünün en temiz lisansı, ve tek dosya. Doğal boyutu 2048², 1024²'de de iyi duruyor. Negatif prompt kullanıyor. macOS'ta yok |
| Z-Image Turbo | Apache-2.0 | 19,3 GB | 8 | 186 sn | En fotogerçekçisi ve Apple Silicon'da çalışabilen ikinci model. En büyük indirme ve adına rağmen burada en yavaşı. Negatif prompt kullanmıyor |

Süreler tahmin değil, ölçüm: RX 7800 XT / ROCm, oturumun ilk görseli, model
yüklemesi dahil. Senin donanımında farklı olacak — mutlak bir kıyaslama değil,
dördü arasındaki oran olarak oku.

macOS'ta fp8/kuantize olan üç girdi kendiliğinden filtrelenir; kalan SDXL ve
Z-Image olur.

[`models.json`](models.json) içindeki `candidates` listesi ilk kez boş —
araştırılıp lisansı denetlenen her şey artık yayında. Başka mimariler elbette var
(SD 3.5, Qwen-Image, Chroma, FLUX.1 hattı) ve birini eklemek kendi içinde bütün
bir katkı olur: doğru grafiği tahmin etmek yerine ComfyUI'nin kendi
şablonlarından nasıl çıkaracağını
[docs/model-architectures.md](docs/model-architectures.md) anlatıyor. Modeller
lisans gerekçesiyle de reddediliyor — `models.json` sonundaki `_rejected`
hangisi ve neden olduğunu kaydediyor.

Model lisansları modelin kendisine aittir. Uygulama her indirme düğmesinin
yanında lisansı ve ticari kullanıma açık olup olmadığını gösterir, ama lisansı
kendin oku — izin veriyor görünen bazı modeller ciro sınırı koyuyor ya da
içerik sınıflandırıcı çalıştırmanı zorunlu kılıyor.

## Python sürümleri

`torchvision` tam olarak Python **3.14.1**'i dışlıyor; bu yüzden uygulama pip'in
kurulumun yarısında patlamasını beklemek yerine o sürümü gerekçesiyle reddeder.
Onun dışında 3.10 – 3.14 arası; ComfyUI çoğu arka uç için 3.13, AMD için 3.12
kullanıyor.

## Gizlilik

Promptlar ve görseller makinenden çıkmaz. Uygulamanın yaptığı tek ağ trafiği,
istediğin motoru ve modelleri indirmek ve yerel motorun çalışıp çalışmadığını
kontrol etmek. Telemetri yok, güncelleme kontrolü yok, hesap yok.

## Nasıl çalışır

```
app.py           giriş noktası
core/            burada Tkinter yok — tek başına import edilip test edilebilir
  gpu.py         donanım tespiti: Windows / Linux / macOS
  backends.py    donanım  ->  kurulum reçetesi, backends.json'dan
  installer.py   sihirbaz: indirme, arşiv açma, venv, pip, model
  engine.py      ComfyUI kurulumunu bulma / başlatma / durdurma
  comfy.py       yerel motor için HTTP istemcisi
  workflow.py    ComfyUI grafikleri, model mimarisi başına bir üretici
  jobs.py        üretim kuyruğu
  catalog.py     models.json, bu sürümün çalıştırabildiklerine göre filtreli
ui/              yalnızca Tkinter — core'u kullanır, tersi asla olmaz
i18n/            dil başına tek düz JSON dosyası
backends.json    GPU arka uç kurulum reçeteleri
models.json      lisans bilgisiyle model kataloğu
tests/           bağımlılıksız kontroller: python -m tests.smoke
```

Çalışan iş parçacıkları hiçbir widget'a dokunmaz. Olayları bir kuyruğa
bırakırlar, onu da bir Tk zamanlayıcısı boşaltır; böylece her widget çağrısı ana
iş parçacığında olur.

## Testler

```bash
python -m tests.smoke      # çeviriler, arka uçlar, katalog, grafikler, sertleştirme
python -m tests.ui_smoke   # her sekmeyi her dilde ve temada kurar
python -m tests.live       # arayüz üzerinden gerçek bir görsel üretir
```

Test çatısına gerek yok — uygulamanın üçüncü parti bağımlılığı yok, testlerinin
de yok.

İlk ikisi için Python'dan başka bir şey gerekmiyor. `tests.live` ise çalışan bir
motor ve kurulu bir model istiyor, yoksa temiz şekilde atlıyor; sekmeleri
gerçekten sürüyor — model seç, prompt ekle, kuyruğu başlat, galeriyi bekle — ve
geçici bir config ile görsel klasörü kullandığı için senin galerine dokunmuyor.
Yeni bir model mimarisi ekledikten sonra çalıştırılması gereken test bu, çünkü
diğer ikisinin ulaşamadığı arayüz-çekirdek kablolamasını kapsıyor.

## Sorun giderme

**Durum ışığı kırmızı.** Motor çalışmıyor. Kurulum sekmesi → Motoru başlat.

**Motor açılmıyor.** Kurulum sekmesindeki kopyala düğmesi elle çalıştıracağın
tam komutu verir. Terminalde çalıştır ve hatayı oku.

**Görseller gürültü gibi çıkıyor.** Neredeyse her zaman prompt, ayar değil. Önce
konuyu, sonra mekânı, sonra tarz ve ışığı yaz.

**İlk görsel çok yavaş.** Model belleğe yükleniyor. Aynı oturumdaki sonraki
görseller çok daha hızlı.

**Kurulum yarıda kaldı.** Yarım yazılmış bir şey kalmaz; indirmeler kaldığı
yerden devam eder. Kur'a tekrar bas.

## Katkı

Çeviriler, GPU arka uçları ve model mimarileri, alakasız koda dokunmadan
eklenebilecek şekilde tasarlandı. [CONTRIBUTING.md](CONTRIBUTING.md) dosyasına
bak.

## Lisans

Bu depodaki kod için [MIT](LICENSE).

Kapsam dışında: ComfyUI (GPL-3.0), PyTorch ve üretici GPU çalışma zamanları, bir
de indirdiğin model ağırlıkları. Her birinin kendi lisansı var.
