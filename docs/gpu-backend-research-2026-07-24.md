# GPU Arka Uç / Kurulum Matrisi Araştırması

> Tarih: **24 Temmuz 2026** · `PLAN.md` aşama ④ (kurulum sihirbazı) ve `backends.json` bu belgeden üretilecek.
> Bu alandaki bilgi hızlı eskiyor — 3 aydan eski hale gelirse yeniden doğrulanmalı.
> Kaynaklar birincil (PyPI JSON API, download.pytorch.org wheel index'leri, rocm.nightlies.amd.com,
> GitHub API, HuggingFace API) sorgulanarak doğrulandı. Doğrulanamayan maddeler ⚠️ ile işaretli.

---

## 0. Mevcut kodda düzeltilmesi gereken sabitler

| `render_app.py` içindeki | Durum | Doğrusu |
|---|---|---|
| `cu121` NVIDIA index'i | **Ölü** | `cu130` (varsayılan) / `cu126` (eski kartlar) |
| AMD için `torch-directml` | **Terk edilmiş; ComfyUI aktif olarak kullanılmamasını söylüyor** | ROCm (`gfx110X-all`) |
| Intel için `torch-directml` (`:106`) | **Yanlış arka uç** | `whl/xpu` — `torch.xpu` artık mainline |
| CPU yolu `torch_nvidia` kullanıyor (`:107`) | **HATA** — CPU kullanıcısına CUDA torch kurdurur | `whl/cpu` |
| `github.com/comfyanonymous/ComfyUI` | **301 yönlendirmesi** | `github.com/Comfy-Org/ComfyUI` |
| Varsayılan model SDXL | Hâlâ geçerli ama artık en iyisi değil | FLUX.2-klein-4B fp8 (Apache-2.0) |

---

## 1. NVIDIA (Windows + Linux)

Güncel kararlı sürüm: **torch 2.13.0 / torchvision 0.28.0** (PyPI, `requires_python >=3.10`).

```bash
# Windows — CUDA 13.0 (önerilen varsayılan)
pip3 install torch torchvision --index-url https://download.pytorch.org/whl/cu130

# Windows — CUDA 12.6 (Maxwell/Pascal/Volta: GTX 900/10 serisi, Titan V)
pip3 install torch torchvision --index-url https://download.pytorch.org/whl/cu126

# Windows — CUDA 13.2 (en yeni)
pip3 install torch torchvision --index-url https://download.pytorch.org/whl/cu132

# Linux — CUDA 13.0 zaten varsayılan PyPI wheel'i; index URL gerekmez
pip3 install torch torchvision
```

### Canlı olan index'ler (bugün doğrudan sorgulandı)

| Index | HTTP | En yüksek torch | Windows wheel? |
|---|---|---|---|
| `cu118` | 200 | legacy | legacy |
| `cu126` | 200 | **2.13.0** | ✅ cp310–cp314 |
| `cu128` | 200 | 2.11.0 (**donduruldu**) | ✅ |
| `cu129` | 200 | **2.13.0** | ❌ **sadece Linux** |
| `cu130` | 200 | **2.13.0** | ✅ cp310–cp314 |
| `cu131` | **403 — yok** | — | — |
| `cu132` | 200 | **2.13.0** | ✅ |

Geçerli varyantlar: **cu126 / cu129 (Linux) / cu130 / cu132**. cu128 sunulmamalı.

### Platform tuzağı
- **Windows**: düz `pip install torch` → **sadece CPU** wheel'i (122 MB). Index URL şart.
- **Linux**: düz `pip install torch` → **CUDA 13.0** derlemesi (527 MB).

### Mimari kesme noktası — iki NVIDIA dalı gerekmesinin sebebi
CUDA 13.0 Maxwell, Pascal ve Volta'yı (compute capability < 7.5) **kaldırdı**; PyTorch de aynısını yaptı.
cu126 sm_50/60/61/70/75/80/86/90 içerir, cu128+ ve cu13x içermez.
→ **GTX 900/10 serisi ve Titan V kullanıcıları `cu126` almalı.** ComfyUI bunun için ayrı bir portable dağıtıyor.

### Sürücü minimumları
| CUDA | Linux x86_64 | Windows |
|---|---|---|
| 12.6 U3 | ≥ 560.35.05 | ≥ 561.17 |
| 13.0 GA | ≥ 580.65.06 | *yayınlanmamış* |
| 13.2 GA | ≥ 595.45.04 | *yayınlanmamış* |
| 13.3 GA | ≥ 610.43.02 | *yayınlanmamış* |

⚠️ NVIDIA CUDA 13.x için Windows minimum sürücü sütununu artık yayınlamıyor. Sihirbazda **Windows'ta r580+**
kabul edilip yaklaşık değer sayılmalı. Pip wheel'leri CUDA runtime'ını içinde taşır — **sadece sürücü** önemli,
CUDA Toolkit kurulumu gerekmez.

---

## 2. AMD / WINDOWS (RX 7800 XT · RDNA3 · gfx1101) — en kritik başlık

**Kısa cevap: Windows'ta ROCm gerçek, resmî ve RX 7800 XT resmen destekli listede. DirectML öldü; ZLUDA yedek.**

### 2a. ROCm on Windows — EVET, resmî olarak mevcut

AMD'nin Windows sistem gereksinimleri sayfası (**25 Haziran 2026 tarihli**, HIP SDK for Windows 7.1.1) Radeon altında:
- RX 9070 XT / 9070 / 9070 GRE (gfx1201), RX 9060 XT / 9060 (gfx1200)
- RX 7900 XTX / 7900 XT (gfx1100)
- **RX 7800 XT, RX 7700 XT (gfx1101)** ✅ Runtime + HIP SDK destekli
- RX 7650 GRE / 7600 XT / 7600 (gfx1102), Ryzen AI Max APU'lar (gfx1151)
- **RX 6000 serisi ve öncesi: desteklenmiyor**

**İki ayrı kurulum yolu var, karıştırılmamalı:**

**(A) AMD'nin üretim wheel'leri** (ROCm 7.2.1, torch 2.9.1):
```cmd
pip install --no-cache-dir ^
    https://repo.radeon.com/rocm/windows/rocm-rel-7.2.1/rocm_sdk_core-7.2.1-py3-none-win_amd64.whl ^
    https://repo.radeon.com/rocm/windows/rocm-rel-7.2.1/rocm_sdk_devel-7.2.1-py3-none-win_amd64.whl ^
    https://repo.radeon.com/rocm/windows/rocm-rel-7.2.1/rocm_sdk_libraries_custom-7.2.1-py3-none-win_amd64.whl ^
    https://repo.radeon.com/rocm/windows/rocm-rel-7.2.1/rocm-7.2.1.tar.gz

pip install --no-cache-dir ^
    https://repo.radeon.com/rocm/windows/rocm-rel-7.2.1/torch-2.9.1%2Brocm7.2.1-cp312-cp312-win_amd64.whl ^
    https://repo.radeon.com/rocm/windows/rocm-rel-7.2.1/torchaudio-2.9.1%2Brocm7.2.1-cp312-cp312-win_amd64.whl ^
    https://repo.radeon.com/rocm/windows/rocm-rel-7.2.1/torchvision-0.24.1%2Brocm7.2.1-cp312-cp312-win_amd64.whl
```
**Sadece Python 3.12.** Sürücü: **Adrenalin 26.2.2**. "Production" etiketli, preview değil.

**(B) ComfyUI'nin önerdiği yol — AMD ROCm nightly index'i (sihirbaz için önerilen):**
```bash
pip install --pre torch torchvision torchaudio --index-url https://rocm.nightlies.amd.com/v2/gfx110X-all/
```
ComfyUI README'sinden birebir; *"AMD GPUs (Experimental: Windows and Linux), RDNA 3, 3.5 and 4 only"* başlığı altında.
Index doğrudan doğrulandı:
- En yeni: **torch 2.10.0+rocm7.14.0a20260611**, `win_amd64`, **cp310 / cp311 / cp312 / cp313 / cp314**
- Index **kendi kendine yeterli** (torch, torchvision, torchaudio, triton, rocm-sdk-*, numpy, pillow) —
  bu yüzden `--extra-index-url` değil `--index-url`
- Kardeş index'ler canlı: `v2/gfx1151/` (RDNA 3.5 / Strix Halo), `v2/gfx120X-all/` (RDNA 4).
  `gfx1100` tek başına → 404; **`gfx110X-all` kullanılmalı**
- ⚠️ Bunlar **nightly** (`--pre`), en taze derleme 11 Haziran 2026 — ~6 hafta eski. ComfyUI de bu yolu "Experimental" diyor

**(C) `download.pytorch.org/whl/rocm7.2` içinde SIFIR Windows wheel'i var** — doğrulandı.
pytorch.org seçicisi Windows+ROCm için düpedüz *"ROCm is not available on Windows"* diyor. Windows kullanıcısı oraya yönlendirilmemeli.

**Bu yolun üretim kalitesinde olduğunun kanıtı:**
- ComfyUI resmî bir **AMD Windows portable** dağıtıyor: `ComfyUI_windows_portable_amd.7z` (1.76 GB,
  tek başına v0.28.0'da 13.556 indirme). CI işinin adı *"Release AMD ROCm 7.2"*, **Python 3.12.10**
- ComfyUI Desktop'ın hazır `win-amd` ortamı: **Python 3.12.12, torch 2.9.1+rocm7.2.1**

### 2b. ZLUDA — hâlâ bakımda, ama eski yığın

| Repo | Son push | Yıldız |
|---|---|---|
| `patientx/ComfyUI-Zluda` | **24 Temmuz 2026** (bugün) | 932 |
| `vosen/ZLUDA` (üst kaynak) | 23 Temmuz 2026 | 14.642 |
| `lshqqytiger/ZLUDA` | 11 Şubat 2026 (~5 ay durgun) | 610 |

`patientx/ComfyUI-Zluda` gerçekten canlı, upstream ComfyUI'yi yakından takip ediyor. Installer'ından (`install-n.bat`):
- **HIP SDK 6.2.4 / 6.4.2** hedefliyor, MIOpen + Triton ile
- **`torch==2.7.0 --index-url .../whl/cu118`** kuruyor — yani gerçek CUDA 11.8 wheel'leri; ZLUDA çalışma anında CUDA→HIP çeviriyor
- `torch` ve `triton`'a ikili yama uyguluyor
- **Sadece Python 3.11 veya 3.12**

⚠️ **Dokümantasyon gerilemesi:** repo'nun `master`'daki `README.md`'si artık upstream ComfyUI README'si —
**"zluda" kelimesi sıfır kez geçiyor**. Kurulum `.bat` dosyalarından çıkarsanmak zorunda.
Bu da onu otomatik sihirbaz için kötü bir hedef yapıyor.

### 2c. torch-directml — terk edilmiş; ComfyUI kullanmayın diyor

- Son sürüm: **`0.2.5.dev240914`, 15 Eylül 2024** — ~22 ay durgun
- Sabit pinler: **`torch==2.4.1`, `torchvision==0.19.1`**
- Wheel'ler cp38–**cp312** → **evet, hâlâ Python 3.12'de tıkalı**

ComfyUI'nin `comfy/model_management.py:111` satırından birebir:
> `WARNING: torch-directml barely works, is very slow, has not been updated in over 1 year and might be removed soon, please don't use it, there are better options.`

`--directml` bayrağı hâlâ var ama README'den **tamamen çıkarılmış**. Ayrıca DirectML altında `lowvram_available = False` zorlanıyor.

### 2d. Diğer Windows AMD seçenekleri
- **WSL2 + ROCm**: destekli. AMD'nin WSL matrisi (ROCm 7.2.1'e kadar) **RX 7800 XT**'yi destekli listeliyor.
  **Adrenalin 26.1.1 for WSL2** + Ubuntu 24.04.2/22.04 gerekiyor. VM yükü ve ikinci bir dosya sistemi getiriyor
- ⚠️ **Vulkan / Amuse**: ComfyUI için geçerli değil, incelenmedi

### 2e. RDNA3 (RX 7800 XT) · Windows · önerilen sıralama

| # | Seçenek | Kurulum zorluğu | Not |
|---|---|---|---|
| **1** | **ComfyUI resmî AMD portable** (`ComfyUI_windows_portable_amd.7z`) | Çok kolay — aç ve çalıştır | ROCm 7.2, Python 3.12.10, hazır derlenmiş. **Sihirbaz için en iyi varsayılan** |
| **2** | **ComfyUI Desktop** (win-amd ortamı) | Çok kolay — kurulum sihirbazı | Python 3.12.12, torch 2.9.1+rocm7.2.1 gömülü |
| **3** | **venv + ROCm nightly** (`--index-url .../v2/gfx110X-all/`) | Kolay — tek pip komutu | ComfyUI'nin belgelediği yol. Nightly (`--pre`). Python 3.10–3.14 |
| **4** | **AMD üretim wheel'leri** (`repo.radeon.com`) | Orta — 7 açık URL, önce `rocm_sdk_*` | Sadece Python 3.12, Adrenalin 26.2.2. En "destekli" ama en az otomatikleştirilebilir |
| **5** | **WSL2 + ROCm** | Orta-yüksek | Linux VM ekler; olgun ROCm yığını |
| **6** | **ZLUDA** | Yüksek — HIP SDK + yama | torch 2.7.0/cu118 pinli, Py 3.11–3.12, README yok. Sadece RDNA2 ve öncesi için yedek |
| **7** | **torch-directml** | Az emek, en kötü sonuç | **Sunulmamalı.** 2024'te terk, torch 2.4.1, ≤Py3.12 |

⚠️ **Hız açıkça doğrulanamadı.** RX 7800 XT için birincil kaynaktan it/s veya saniye/görsel ölçümü bulunamadı.
**Arayüze sayı yazılmamalı.** Niteliksel sıralama (ROCm > ZLUDA > DirectML) ComfyUI'nin kendi kaynak yorumuyla
ve DirectML'in terk edilmişliğiyle sağlam desteklenmiş durumda; büyüklüğü değil.

---

## 3. AMD / Linux

```bash
pip3 install torch torchvision --index-url https://download.pytorch.org/whl/rocm7.2
```

**Desteklenen ROCm sürümü = 7.2.**

| Index | En yüksek torch | Python |
|---|---|---|
| `rocm6.4` | 2.9.1 | — |
| `rocm7.0` | 2.10.0 | — |
| `rocm7.1` | **2.13.0** | cp310–cp315 |
| `rocm7.2` | **2.13.0** | cp310–cp315 |
| `rocm7.3` | **403 — yok** | — |

Tüm ROCm index'leri **sadece `manylinux_2_28_x86_64`** — Windows yok, aarch64 yok.

ROCm'un kendisi **7.14.0** (15 Temmuz 2026). Linux gereksinim tablosu **RX 7800 XT (gfx1101)**'i resmen destekli
işaretliyor. Desteklenen dağıtımlar: Ubuntu 24.04.4/22.04.5, RHEL 10.x/9.x, SLES 15 SP7, Debian 13/12, Rocky 9,
Oracle Linux 10/9/8. PCIe atomics gerektirir (Zen 1+ / Haswell+). Entegre AMD grafik desteklenmiyor — BIOS'tan kapatılmalı.

⚠️ AMD kendi `repo.radeon.com` wheel'lerini PyTorch'unkilere tercih ediyor. Ama o dosya adları git hash'i içeriyor
ve her sürümde değişiyor — **sihirbaz için `whl/rocm7.2` index'i çok daha otomatikleştirilebilir.**

Doğrulama: ROCm'da `torch.cuda.is_available()` **True** döner (HIP, CUDA Python API'sini yeniden kullanıyor).

---

## 4. Intel (Arc + entegre)

**XPU tamamen mainline. IPEX öldü — kurulmamalı.**

- `intel/intel-extension-for-pytorch` **30 Mart 2026'da arşivlendi**, salt okunur.
  README: *"We strongly recommend using PyTorch directly going forward."*
- Yerleşik `torch.xpu` PyTorch 2.5'ten beri mevcut

```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/xpu
```

`whl/xpu` doğrulandı: **torch 2.13.0**, hem `win_amd64` hem `linux_x86_64`, cp310–cp314.
Tespit: `torch.xpu.is_available()`.

**Donanım**: Arc A serisi (Alchemist), Arc B serisi (Battlemage), Arc iGPU'lu Core Ultra
(Meteor Lake-H, Arrow Lake-H, Lunar Lake, Panther Lake), Data Center GPU Max.
**İşletim sistemi**: Windows 11 ve Ubuntu 24.04/25.10/26.04. Intel GPU sürücüsü ayrıca kurulmalı.

→ **Koddaki Intel→DirectML yönlendirmesi (`render_app.py:106`) Intel→XPU olmalı.**

---

## 5. Apple Silicon

```bash
pip3 install torch torchvision      # varsayılan PyPI; MPS gömülü
```

Wheel adlarından doğrulanan katı kısıtlar:
- Tek etiket **`macosx_14_0_arm64`** → **macOS 14 (Sonoma) minimum, sadece Apple Silicon**
- **Güncel sürümler için hiç x86_64 macOS torch wheel'i yok.** Intel Mac desteklenmiyor —
  sihirbaz bunu tespit edip reddetmeli
- Python: cp310–cp314

Kontrol: `torch.backends.mps.is_available()` / `.is_built()`.

**SDXL ve yeni modeller için MPS uyarıları:**
- `PYTORCH_ENABLE_MPS_FALLBACK=1` desteklenmeyen op'ları CPU'ya yönlendirir — doğruluk kazanır, hız kaybeder
- Yaygın bayraklar: `--force-fp16 --use-split-cross-attention`; env `PYTORCH_MPS_HIGH_WATERMARK_RATIO=0.0`
- ⚠️ **İkincil kaynak** (GitHub tartışmaları, resmî PyTorch dokümanı değil): **MPS'te fp8 tensörleri var ama
  hesaplama yapamıyor**; `torch._int_mm`'in Metal çekirdeği yok. Sonuç: fallback açıkken int8/fp8 Linear'lar
  her katmanda her adımda sessizce CPU'ya düşüyor. **Model seçicide macOS'ta fp8 checkpoint sunulmamalı** —
  bf16/fp16 veya GGUF sunulmalı. FLUX.2-klein-4b-fp8, SD3.5-fp8, Z-Image int8/nvfp4, HiDream-O1 fp8 bundan etkilenir
- ⚠️ M2/16 GB'ta SDXL 1024×1024 / 20 adım ≈ 60–90 sn — **ikincil kaynak, doğrulanmadı**

---

## 6. Sadece CPU

```bash
pip3 install torch torchvision --index-url https://download.pytorch.org/whl/cpu
```
Ardından ComfyUI **`--cpu`** ile başlatılır.

- Windows ve macOS'ta düz `pip install torch` zaten CPU verir, ama davranış Linux'ta da aynı olsun diye
  `whl/cpu` açıkça pinlenmeli (Linux'ta düz PyPI = CUDA 13.0, 527 MB)
- **CPU için Windows portable YOK.** v0.28.0 varlık listesi tam olarak dört dosya (nvidia, nvidia_cu126, amd, intel).
  README'nin "CPU'da çalıştırmak için" ifadesi, nvidia derlemesini `--cpu` ile çalıştırmayı kastediyor
- `--cpu`, ComfyUI'nin yeni dinamik VRAM ayırıcısını devre dışı bırakır (bkz. §8)

---

## 7. Python sürüm desteği

### PyTorch 2.13.0 (wheel etiketlerinden doğrulandı)
| Platform | Python |
|---|---|
| Linux x86_64 / aarch64 | **cp310 – cp315** (free-threaded 3.14t/3.15t dahil) |
| Windows x86_64 | **cp310 – cp314** — **cp315 yok** |
| macOS arm64 | **cp310 – cp314** — **cp315 yok** |

> ⚠️ **Sihirbaza kodlanması gereken tuzak:** `torchvision` 0.28.0 metadata'sı
> `requires_python = "!=3.14.1,>=3.10"` diyor — **tam olarak Python 3.14.1 dışlanmış.**
> 3.14.1 kullanan kullanıcı çözümleyici hatası alır.

### ComfyUI
`requires-python = ">=3.10"`. README'den birebir:
> Python 3.14 works but some custom nodes may have issues. […]
> Python 3.13 is very well supported. If you have trouble with some custom node dependencies on 3.13 you can try 3.12
> torch 2.5 is minimally supported… If your pytorch is more than 6 months old, please update it.

### Resmî derlemelerin gerçekte kullandığı Python
| Derleme | Python |
|---|---|
| Portable nvidia | 3.13.12 |
| Portable nvidia_cu126 | 3.12.10 |
| **Portable amd** | **3.12.10** |
| Desktop win-amd | **3.12.12** |
| Desktop win-nvidia / win-intel / mac-mps / linux-* | 3.13.12 |

### Sihirbaz için karar
- Hedef AMD-Windows ve AMD üretim wheel'leri ise **Python 3.12** (3.12-only) — özel düğümler için de en güvenlisi
- Diğer her şey için **Python 3.13** (AMD hariç tüm resmî derlemelerle uyumlu)
- 3.14'e uyarıyla izin ver. **3.14.1'i özellikle engelle.** Windows/macOS'ta 3.15'i engelle. 3.10 altını engelle

---

## 8. ComfyUI'nin kendisi

### Sürüm ve repo
- **Son sürüm: `v0.28.0`, 15 Temmuz 2026.** `v0.28.1/2/3` etiketleri var ama yayınlanmış release nesnesi yok.
  ⚠️ v0.28.3 içeriği doğrulanamadı
- **`github.com/comfyanonymous/ComfyUI` → 301 → `github.com/Comfy-Org/ComfyUI`.** Eski URL'ler hâlâ çözümleniyor
- Kadans: ~2 haftada bir kararlı sürüm

### Kurulum yöntemleri

**Elle (git + venv).** ⚠️ README hiç venv komutu vermiyor; docs.comfy.org conda gösteriyor.
Aşağısı standart pratiktir, **birincil kaynaktan alıntı değildir**:
```powershell
git clone https://github.com/Comfy-Org/ComfyUI.git; cd ComfyUI
py -3.13 -m venv venv; .\venv\Scripts\Activate.ps1
pip install torch torchvision torchaudio --extra-index-url https://download.pytorch.org/whl/cu130
pip install -r requirements.txt
python main.py
```

**Windows portable — 4 varyant, hepsi `latest/download` yolundan HTTP 302 doğrulandı:**
```
.../releases/latest/download/ComfyUI_windows_portable_nvidia.7z        # 2.09 GB, cu130 + py3.13
.../releases/latest/download/ComfyUI_windows_portable_nvidia_cu126.7z  # 2.03 GB, cu126 + py3.12 (10 serisi ve öncesi)
.../releases/latest/download/ComfyUI_windows_portable_amd.7z           # 1.76 GB, ROCm 7.2 + py3.12
.../releases/latest/download/ComfyUI_windows_portable_intel.7z         # 1.68 GB, XPU + py3.13
```
(Taban: `https://github.com/Comfy-Org/ComfyUI`)

**ComfyUI Desktop.** ⚠️ Repo taşındı: `Comfy-Org/desktop` **arşivlendi**; canlı repo **`Comfy-Org/Comfy-Desktop`**,
son sürüm **v1.0.29 (14 Temmuz 2026)**. ToDesktop üzerinden dağıtılıyor, GitHub varlığı olarak değil.
Windows, macOS (Apple Silicon) **ve Linux**. İçinde taşınabilir Python + hazır torch/GPU wheel'leri,
`uv`, ComfyUI-Manager ve pygit2 (sistem git'i gerekmez) geliyor. **Windows'ta AMD'yi destekliyor.**

**comfy-cli**: canlı. PyPI **1.12.0** (7 Temmuz 2026).
```bash
pip install comfy-cli && comfy install
```

### HTTP API — kullandığımız 5 uç noktanın hepsi sağlam

`server.py` master'dan route tablosu çıkarıldı. **Kullandıklarımızda kırıcı değişiklik yok:**

| Çağrımız | Durum |
|---|---|
| `POST /prompt` | ✅ mevcut (`server.py:1062`), geriye uyumlu |
| `GET /history/{prompt_id}` | ✅ mevcut (`:1049`), değişmemiş |
| `GET /view?filename=&subfolder=&type=` | ✅ mevcut (`:516`), değişmemiş |
| `GET /system_stats` | ✅ mevcut (`:676`), sadece ekleme yapıldı |
| `GET /object_info/{node_class}` | ✅ mevcut (`:803`), sadece ekleme yapıldı |
| `WS /ws?clientId=` | ✅ mevcut (`:269`), değişmemiş |

**`/api` öneki: opsiyonel, zorunlu değil.** Her rota iki kez kayıtlı; `/prompt` ve `/api/prompt` ikisi de çalışıyor.
Geleceğe dönük olarak `/api/…` tercih edilmeli.

**Kimlik doğrulama: yerel OSS sunucuda yok.**
> ⚠️ **Tuzak:** repo kökündeki `openapi.yaml` `ApiKeyAuth`/`BearerAuth` ve `/health`, `/api/workflows` gibi
> uç noktalar tanımlıyor. **O spesifikasyon Comfy Cloud'u anlatıyor, yerel sunucuyu değil** — listelediği bazı
> uç noktalar OSS'te yok, kullandığımız `/api/history/{id}` ise onda yok. Ona göre kod yazılmamalı.
> *(Bu sınır, tam route taramasından yapılan bir çıkarım — birincil kaynakta açıkça yazmıyor.)*

**Masaüstü istemci için gerçek risk — `origin_only_middleware`** (`--enable-cors-header` yoksa varsayılan,
`server.py:232-246`): `Sec-Fetch-Site: cross-site` varsa ya da `Host` ile `Origin` ikisi de varken uyuşmuyorsa
**403** döner. Header göndermeyen native HTTP istemcisi etkilenmez (bizim durumumuz).
Electron/CEF renderer'dan `fetch()` çağıran 403 alır.

**Harekete geçirilmesi gerekenler:**
1. ⚠️ **`CheckpointLoaderSimple.CATEGORY` `"loaders"` → `"model/loaders"` oldu** (v0.22.0–v0.25.0 arası).
   Düğüm adı, `INPUT_TYPES` (`required.ckpt_name`) ve `RETURN_TYPES` (`MODEL, CLIP, VAE`) değişmedi —
   hâlâ kanonik. **`/object_info`'yu kategoriye göre filtreliyorsan bu seni kırar.**
   *(Bizim kod `input.required.ckpt_name` okuyor → etkilenmiyor.)*
2. `history[id]["prompt"]` artık **6'lı değil 5'li tuple**. `[2]` (graph) ve `[3]` (extra_data) değişmedi.
   `outputs[node]["images"][i]` hâlâ `{filename, subfolder, type}`
3. `/system_stats.devices` artık **tüm görünür torch cihazları** (çoklu GPU). `devices[0]` okuyan eski istemciler çalışmaya devam eder
4. Yeni **Jobs API**, `/history` yoklamasından kesinlikle daha iyi: `GET /api/jobs`, `GET /api/jobs/{id}`,
   `POST /api/jobs/{id}/cancel` (hedefli + idempotent), `POST /api/jobs/cancel` (toplu).
   Düz `POST /interrupt` hâlâ **global** kesme
5. `POST /prompt` artık **istemcinin verdiği `prompt_id`**'yi kabul ediyor (kanonik küçük harfli tireli UUID olmalı)
6. `GET /features` sunucu yetenek bayraklarını döndürüyor — yetenek tespiti için iyi
7. Diğer rotalar: `/models`, `/models/{folder}`, `/embeddings`, `/queue`, `/free`, `/upload/image`, `/upload/mask`,
   `/settings`, `/userdata`, `/internal/logs`. **`/api/v2` yok, `/health` yok**

### Başlatıcı için CLI bayrakları
`--listen [IP]` (varsayılan 127.0.0.1), `--port N` (varsayılan **8188**), `--cpu`, `--directml [N]` (kullanımdan kalkıyor),
`--lowvram`, `--novram`, `--highvram`, `--gpu-only`, `--use-split-cross-attention`, `--use-pytorch-cross-attention`,
`--fp8_e4m3fn-unet`, `--disable-auto-launch`, `--front-end-version`, `--enable-cors-header [ORIGIN]`,
`--base-directory`, `--models-directory`, `--enable-manager`, `--preview-method`, `--reserve-vram`, `--list-feature-flags`.

> ⚠️ **v0.28.0 itibarıyla dinamik VRAM varsayılan.** `--lowvram` yardım metni artık:
> *"Doesn't do anything if dynamic vram is enabled."* `--novram`, `--highvram`, `--gpu-only` ve `--cpu`
> yeni ayırıcıyı **devre dışı bırakıyor**. 16 GB kartta refleksle `--lowvram` geçen bir başlatıcı artık
> varsayılanla kavga ediyor — **kullanıcı istemedikçe VRAM bayrağı gönderilmemeli.**

**AMD env değişkenleri (README'den birebir):** resmen desteklenmeyen RDNA3 kartlar için
`HSA_OVERRIDE_GFX_VERSION=11.0.0 python main.py` (7800 XT için **gerekmez**), RDNA2 ve öncesi için `10.3.0`.
İpucu: `PYTORCH_TUNABLEOP_ENABLED=1` "ilk çalıştırmanın çok yavaşlaması pahasına hızlandırabilir".

**Port 8188 sabit kodlanmamalı** — ComfyUI Desktop çalışıyorsa devralınan eski kurulumlar için 8000 kullanıyor
ve `portConflict: ask|auto` ayarıyla portu yeniden atayabiliyor.

**ComfyUI-Manager** artık ek adım istiyor: `pip install -r manager_requirements.txt` ve `python main.py --enable-manager`.

---

## 9. 16 GB kart için modeller

**Otomatik indirici için en önemli tek gerçek:** üretici repo'larının çoğu **kapılı** (`gated: "auto"`) —
anonim indirme **401** döner. Doğrudan doğrulandı:

| Repo | `gated` | Anonim indirme |
|---|---|---|
| `stabilityai/stable-diffusion-xl-base-1.0` | `false` | ✅ 200 |
| `black-forest-labs/FLUX.1-schnell` / `-dev` / `FLUX.2-dev` / `FLUX.2-klein-9B` | `auto` | ❌ 401 |
| `stabilityai/stable-diffusion-3.5-large` / `-medium` | `auto` | ❌ 401 |
| **`black-forest-labs/FLUX.2-klein-4B` / `-4b-fp8`** | **`false`** | ✅ 200 |
| `Comfy-Org/*` aynaları (flux1-schnell, flux1-dev, sd3.5-fp8, z_image_turbo, HiDream-O1-Image …) | **`false`** | ✅ 200 |

> ⚠️ **Kapılı repo'da bile `README.md` çekmek 200 döner** (FLUX.1-dev ile kontrol edildi).
> Kapılılık **README HEAD isteğiyle yoklanmamalı**; `https://huggingface.co/api/models/<id>` çağrılıp
> `gated` alanı okunmalı, ya da doğrudan `.safetensors`'a HEAD atılmalı.
>
> ⚠️ **Kapısız ≠ özgür lisanslı.** `Comfy-Org/flux2-dev` kapısız ama hâlâ ticari kullanıma kapalı.
> **Arayüz HF bayrağına değil, lisansa göre kapı koymalı.**

### İzin verici, kapısız, ComfyUI-yerel, 16 GB'a sığan

**① FLUX.2 [klein] 4B — Apache 2.0 — en iyi izin verici varsayılan**
*(doğrulandı: `gated: false`, `license: apache-2.0`, 379 bin indirme)*
```
https://huggingface.co/black-forest-labs/FLUX.2-klein-4b-fp8/resolve/main/flux-2-klein-4b-fp8.safetensors        # 4.07 GB → diffusion_models/
https://huggingface.co/Comfy-Org/flux2-klein-4B/resolve/main/split_files/text_encoders/qwen_3_4b_fp4_flux2.safetensors  # 3.85 GB → text_encoders/
https://huggingface.co/Comfy-Org/flux2-klein-4B/resolve/main/split_files/vae/flux2-vae.safetensors               # 0.34 GB → vae/
```
Üçü de **kimlik doğrulamasız HTTP 200** doğrulandı. Toplam ≈ **8.3 GB**. 4 adım.
⚠️ VRAM değerleri (8.4 GB distilled / 9.2 GB base) blog.comfy.org'dan — bildirilen değer, ölçülmedi.
⚠️ `Comfy-Org/flux2-klein-4B` aynasında **lisans etiketi yok**; yetki olarak üstteki BFL repo'sunun Apache 2.0'ı gösterilmeli.

**② HiDream-O1-Image — MIT — en temiz lisans**
```
https://huggingface.co/Comfy-Org/HiDream-O1-Image/resolve/main/checkpoints/hidream_o1_image_fp8_scaled.safetensors  # 8.07 GB → checkpoints/
https://huggingface.co/Comfy-Org/gemma-4/resolve/main/text_encoders/gemma4_e4b_it_fp8_scaled.safetensors            # 9.06 GB → text_encoders/
```
İkisi de 200 doğrulandı. Piksel-yerel — **ayrı VAE yok**, tek dosya checkpoint olarak yüklenir.
Metin kodlayıcı Gemma 4 (Apache-2.0). 28–50 adım (klein'dan yavaş).

**③ Z-Image Turbo — Apache 2.0 — en çok indirilen** *(Comfy-Org aynası: **5.17M indirme**)*
```
https://huggingface.co/Comfy-Org/z_image_turbo/resolve/main/split_files/diffusion_models/z_image_turbo_bf16.safetensors  # 12.31 GB
https://huggingface.co/Comfy-Org/z_image_turbo/resolve/main/split_files/vae/ae.safetensors                              # 0.34 GB
```
Kuantize seçenekler: `int8_convrot` (6.20 GB), `nvfp4` (4.51 GB).
⚠️ Bloglar aksini yazsa da **`z_image_turbo_fp8.safetensors` diye bir dosya yok.**
6B, 8 adım. docs.comfy.org "16 GB VRAM'e sığar" diyor.

**④ SDXL 1.0 — CreativeML OpenRAIL++-M — ekosistem seçeneği olarak kalsın**
`sd_xl_base_1.0.safetensors`, 6.94 GB, kapısız, hepsi-bir-arada. Koddaki mevcut URL hâlâ çalışıyor (200 doğrulandı).
Kalite olarak artık rekabetçi değil ama LoRA/ControlNet ekosistemi eşsiz —
varsayılan değil, "ekosisteme ihtiyacım var" seçeneği olarak tutulmalı.

**⑤ Ayrıca izin verici doğrulananlar:** `lodestones/Chroma1-HD` (Apache 2.0, 17.8 GB bf16 — 16 GB için GGUF gerekir),
`Comfy-Org/Boogu-Image` (Apache 2.0, ~21 GB — dar, CPU offload gerekir),
`Comfy-Org/flux1-schnell` (Apache 2.0, 17.24 GB — artık eski).

### Kısıtlı lisanslılar (kapısız ama varsayılan yapılmamalı)
| Model | Lisans | 16 GB'a sığar mı |
|---|---|---|
| SD 3.5 Large / Medium | Stability Community (<$1M ciro; **yeniden dağıtıma açıkça izinli**, atıf şartıyla) | ✅ 14.93 / 11.64 GB |
| FLUX.1 Krea [dev] | FLUX.1-dev **ticari değil** | ✅ 11.90 GB |
| Krea 2 Turbo | Krea 2 Community — <$1M **ve** <50 koltuk, **ve dağıtan taraf içerik sınıflandırıcı uygulamak zorunda** | ✅ 13.14 GB |
| FLUX.2 [dev] | FLUX.2-dev ticari değil | ❌ 35.46 GB + 18 GB TE |
| Qwen-Image / 2512 | **Apache 2.0**, kapısız | ❌ fp8 **20.43 GB** + 9.38 GB TE — GGUF gerekir |

**Krea 2'nin içerik sınıflandırıcı yükümlülüğü**, indirici içeren açık kaynak bir uygulama için gerçek bir
hukuki yük — varsayılan olarak sunulmamalı.

### Öneri
| Amaç | Seçim |
|---|---|
| **16 GB için en iyi izin verici varsayılan** | **FLUX.2 klein 4B fp8** — Apache 2.0, üretici repo'sunda bile kapısız, ~8.3 GB, 4 adım |
| En temiz lisans hijyeni | **HiDream-O1-Image fp8** — MIT + Apache-2.0 kodlayıcı, tek dosya |
| En fotogerçekçi / en çok denenmiş | **Z-Image Turbo** — Apache 2.0, 5.17M indirme |
| En küçük / en hızlı | Z-Image Turbo nvfp4 (4.51 GB) veya klein-4b-fp8 (4.07 GB) |
| Ekosistem (LoRA/ControlNet) | SDXL base 1.0 |

**GGUF yerine fp8/int8/nvfp4 tek dosyalar tercih edilmeli** — GGUF `city96/ComfyUI-GGUF` özel düğümünü
gerektirirken fp8 varyantları yerleşik düğümlerle yükleniyor. Ayrıca ComfyUI'nin yerleşik iş akışı şablonları
zaten eksik modelleri tespit edip indirmeyi öneriyor — yeniden yazmak yerine buna yaslanmak mümkün olabilir.

---

---

# EK: İkinci araştırma turu (aynı gün, AMD/Windows odaklı)

> Yukarıdaki rapordan **ayrı** bir araştırma. Aynı günde, aynı kaynakları farklı derinlikte tarayarak yapıldı.
> Çoğu noktada birinci raporu doğruluyor; **bir noktada çelişiyor** ve **daha iyi bir kurulum kanalı buluyor**.
> Karıştırılmasın diye ayrı tutuldu.

## E1. ⚠️ ÖNEMLİ: Daha iyi bir Windows ROCm kanalı var — `repo.amd.com` (KARARLI)

Birinci rapor Windows için iki yol bulmuştu: `repo.radeon.com` (ROCm 7.2.1, sadece Py3.12) ve
`rocm.nightlies.amd.com` (nightly). **Üçüncü ve en iyi bir kanal daha var:**

```
https://repo.amd.com/rocm/whl-multi-arch/
```

**Bu nightly DEĞİL, kararlı.** ROCm 7.14.0, TheRock altyapısıyla **15 Temmuz 2026'da üretime geçti**
(7.9–7.13 preview trenini değiştirdi). Index'te doğrulanan içerik:
- `torch 2.12.0+rocm7.14.0`, **`win_amd64`, cp310 / cp311 / cp312 / cp313 / cp314**
- Her kombinasyon için `amd_torch_device_gfx1101-*-win_amd64.whl` mevcut

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate

python -m pip install --index-url https://repo.amd.com/rocm/whl-multi-arch/ `
    "torch[device-gfx1101]==2.12.0+rocm7.14.0" `
    "torchvision[device-gfx1101]==0.27.0+rocm7.14.0" `
    "torchaudio==2.11.0+rocm7.14.0"
```

Cihaz "extra"ları: `device-gfx1030`, `device-gfx1100`, **`device-gfx1101`**, `device-gfx1102`,
`device-gfx115x`, `device-gfx1200/1201`, `device-all`.
**`device-all` sihirbaz için çok değerli** — tek komutla tüm mimarileri kapsayan paket.
Sürücü: **Adrenalin 26.6.4**. Windows hazırlığı: mevcut HIP SDK kaldırılmalı, WDAG ve SAC kapatılmalı.

→ **Sihirbazın AMD/Windows yolu bu olmalı.** Nightly değil, `--pre` gerekmiyor, Python 3.10–3.14 kapsıyor,
`repo.radeon.com`'un "sadece Py3.12" kısıtı yok.

## E2. ⚠️ ÇELİŞKİ: RX 7800 XT'nin Windows PyTorch desteği belirsiz

Birinci rapor "RX 7800 XT Windows'ta resmen destekli" diyordu. İkinci rapor bunu **nüanslıyor**:

| Kaynak (hepsi AMD'nin kendi dokümanı) | RX 7800 XT / gfx1101 · Windows |
|---|---|
| HIP SDK for Windows 7.1.1 sistem gereksinimleri | ✅ RX 7800 XT adıyla listeli (Runtime ✅, HIP SDK ✅) |
| Radeon **PyTorch on Windows** destek matrisi (ROCm 7.2.1) | ⚠️ **gfx1101 mimarisi listeli ama SKU listesinde RX 7800 XT YOK** (RX 7700, RX 7900 XTX, PRO W7900 var) |
| TheRock `SUPPORTED_GPUS.md` (Windows tablosu) | ✅ gfx1101: Build ✅ · Sanity Tested ✅ · **Release Ready ✅** |
| ROCm 7.14.0 çekirdek uyumluluk matrisi | ❌ **gfx1101 sadece Linux gösteriliyor**; Windows'ta yalnız gfx1201 ve gfx1151 doğrulanmış |

**AMD'ye ait üç ayrı kaynak aynı kart hakkında farklı şey söylüyor.** Bunu uzlaştıran birincil kaynak bulunamadı.
Gerçekçi okuma: *mimari destekli, wheel'ler mevcut ve çalışıyor; ama tam olarak bu SKU AMD tarafından
doğrulanmamış.* Sihirbazda "resmen destekli" gibi kesin bir dil kullanılmamalı.

**Ayrıca native Windows ROCm'un belgelenmiş kısıtları** (AMD'nin kendi limitasyon sayfasından, birebir):
- *"On Windows, only Pytorch is supported, not the entire ROCm stack."*
- *"Only Python 3.12 is supported."* (bu, `repo.radeon.com` kanalı için)
- **"No ML training support."** ← sadece çıkarım. *Bizim kullanım senaryomuz zaten çıkarım, sorun değil*
- WDAG ve SAC kapatılmalı; VC++ 2015-2022 Redistributable gerekli

## E3. ⚠️ ComfyUI'nin önerdiği nightly index'te AÇIK BİR HATA var

Birinci raporun (ve ComfyUI README'sinin) önerdiği `rocm.nightlies.amd.com/v2/gfx110X-all/` index'i için:

**[ROCm/TheRock#5543](https://github.com/ROCm/TheRock/issues/5543)** — 31 Mayıs 2026'da açıldı, **hâlâ açık**:
gfx1100 (RX 7900 XT) Windows 11'de o index'ten gelen `torch 2.10.0+rocm7.13.0a20260508` ile
**tüm GPU işlemlerinde `hipErrorInvalidImage`** hatası veriyor. gfx1101'de tekrarlandığına dair kayıt yok.

→ E1'deki kararlı `repo.amd.com` kanalını tercih etmek için ek gerekçe.

## E4. WSL2, RX 7800 XT'yi adıyla listeleyen TEK yol

Radeon WSL uyumluluk matrisi (ROCm 7.2.1) GPU listesinde **"AMD Radeon RX 7800 XT"** birebir geçiyor.
Native Windows'un aksine burada **tam ROCm yığını** var: MIOpen, Flash Attention, Triton, çalışan
`torch.compile` ve eğitim desteği.
- Sürücü: **Adrenalin 26.2.2 for WSL2** · Ubuntu 24.04 / 22.04
- Yeni mekanizma **ROCDXG** ([github.com/ROCm/librocdxg](https://github.com/ROCm/librocdxg)) —
  eski `amdgpu-install` yolunu değiştiren kullanıcı-modu kütüphane, kaynaktan derleniyor (cmake/make)

Kurulum adımı en çok olan yol; ama performans ve tamlık açısından en iyisi.

## E5. ZLUDA vs ROCm — nihayet bir ölçüm (ama RDNA2)

Birinci rapor hiç benchmark bulamamıştı. İkinci rapor birincil kaynaklı bir karşılaştırma buldu —
ancak **RX 6600 XT (RDNA2)** üzerinde, bizim kartımızda değil:

| İş akışı | ZLUDA | ROCm (Windows) |
|---|---|---|
| Klein 4B (Sage Attention) | **11.68 sn** | 17.3 sn |
| Z-Image Turbo | **19–22.2 sn** | 37.5–43 sn |

ZLUDA 1.5–2.3× önde. Sebep büyük ölçüde: **Sage Attention ROCm-Windows'ta çalışmıyor**.
⚠️ RDNA3 için hâlâ hiç karşılaştırma yok.

**Doğrulanabilen diğer ölçümler:**
- RX 7900 XTX, **Linux**, ROCm 7.1, SDXL 1024×1024 / 20 adım → **4.6 it/s**, ~5.2 sn/görsel
- Radeon 8060S iGPU, **native Windows ROCm 7.2.1** → SDXL 25 adım 18.41 sn (1.48 it/s)
- ⚠️ **RX 7800 XT için hiçbir backend'de, hiçbir işletim sisteminde birincil kaynaklı SDXL ölçümü yok.**
  Kaba orantı ~2.5–3 it/s öngörüyor ama bu ölçüm değil, aritmetik — **arayüze yazılmamalı**

**İlginç kullanıcı raporu (ikincil kaynak):** RX 7800 XT'de aynı iş akışı Python 3.13.9'da **87.7 sn/it**,
Python 3.12.11'de **230 sn/it**. Ayrıca GGUF/UNet-loader iş akışları ~500 sn/it'e çöküyor (120 W'ta takılıyor),
`.safetensors` ile 272 W çekiyor. → **fp8/safetensors tercihi (§9) bu gözlemle de destekleniyor.**

## E6. Prior art: `patientx-cfz/comfyui-rocm` — bizim yazacağımız sihirbazın benzeri

[github.com/patientx-cfz/comfyui-rocm](https://github.com/patientx-cfz/comfyui-rocm) — ComfyUI-Zluda'nın
yazarından, "Windows-only ComfyUI, AMD'nin resmî ROCm ve PyTorch kütüphanelerini kullanır".
**GPU'yu otomatik tanıyıp doğru ROCm/PyTorch wheel'lerini kuruyor**; triton, sage-attention, flash-attention,
bitsandbytes paketliyor; kısmen taşınabilir (sistem Python'ı gerekmiyor). GCN5/Vega, RDNA1–4 destekli.
Son sürüm **19 Temmuz 2026**.

→ **İncelenmeli.** Tam olarak bizim aşama ④'te yazacağımız şeyin AMD'ye özel hali.
Ya öğrenilecek bir referans, ya da "bunu yeniden yazmaya gerek var mı?" sorusunun cevabı.

## E7. DirectML sadece "önerilmiyor" değil — teknik olarak ÇALIŞMIYOR

Birinci rapor DirectML'in terk edildiğini söylüyordu. İkincisi mekanizmayı buldu:
ComfyUI'nin güncel `requirements.txt`'i **PyTorch ≥ 2.5.0** gerektiren bir bağımlılık çekiyor;
torch-directml ise **`torch==2.4.1`** ile sabit pinli. **Bağımlılık grafiği çözülmüyor.**
⚠️ Bu bir çıkarım (bağımlılık zincirinden), "DirectML kırık" diyen birincil kaynak bulunamadı —
ama pratikte kurulamıyor demek.

Ayrıca **Microsoft DirectML'in kendisi bakım modunda**: *"no new functionality or feature updates are planned"*;
Win11 24H2+ için Windows ML'e yönlendiriyor.

## E8. Revize edilmiş sıralama (RX 7800 XT · Windows)

**Hıza göre** (en iyiden kötüye):
1. **WSL2 + ROCm** — kartın adıyla listelendiği tek yol; tam yığın, Flash Attention, `torch.compile`
2. **ZLUDA** — tek doğrulanmış karşılaştırmada 1.5–2.3× önde (RDNA2'de), Sage Attention çalıştığı için
3. **Native Windows ROCm** — hızla iyileşiyor ama attention çekirdekleri Linux'un gerisinde
4. Amuse / ONNX — sadece SDXL sınıfı, ComfyUI esnekliği yok
5. **torch-directml** — kullanılmamalı, zaten kurulamıyor

**Kurulum kolaylığına göre** (en kolaydan zora):
1. **ComfyUI Desktop v0.7.0+** — kurulum sihirbazı Windows'ta AMD ROCm'u otomatik seçiyor. Tek tık
2. **patientx-cfz/comfyui-rocm** — zip aç, `install.bat`; GPU'yu tanıyıp doğru wheel'leri kuruyor
3. **Elle native Windows ROCm** — Adrenalin + WDAG/SAC kapat + venv + pip + ComfyUI klonla
4. **ComfyUI-Zluda** — HIP SDK 6.4.2, `HIP_PATH` ayarla, PATH düzelt, yeniden başlat, uzun ilk derleme
5. **WSL2 + ROCDXG** — en çok adım, en iyi sonuç (librocdxg kaynaktan derleniyor)

## E9. İki rapor arasındaki farkların özeti

| Konu | Birinci rapor | İkinci rapor | Alınacak tavır |
|---|---|---|---|
| Windows ROCm kanalı | nightly `rocm.nightlies.amd.com/v2/gfx110X-all/` | **kararlı `repo.amd.com/rocm/whl-multi-arch/`** | **İkincisi** — kararlı, Py3.10–3.14, `--pre` yok |
| RX 7800 XT desteği | "resmen destekli" | "mimari destekli, SKU doğrulanmamış; AMD dokümanları çelişiyor" | **İkincisi** — kesin dil kullanma |
| Nightly index güvenilirliği | değinilmemiş | **açık bug: gfx1100'de `hipErrorInvalidImage`** | Nightly'den kaçın |
| ZLUDA performansı | ölçüm yok | RDNA2'de 1.5–2.3× önde (birincil) | RDNA3'e genellenemez, not düş |
| DirectML | "terk edilmiş, önerilmiyor" | **bağımlılık çakışması → kurulamıyor** | Tamamen çıkar |
| Sihirbaz için prior art | değinilmemiş | `patientx-cfz/comfyui-rocm` | İncele |

**İki raporun hemfikir olduğu ve güvenle kullanılabilecek noktalar:** NVIDIA cu130/cu126 ayrımı ·
Intel→XPU (IPEX arşivlendi) · CPU→`whl/cpu` · macOS 14+ / sadece Apple Silicon ·
DirectML'in elenmesi · ComfyUI API'sinin sağlam olması · Python 3.12/3.13 tavsiyesi.

---

---

# EK 2: Gerçek kurulumla doğrulananlar (26 Temmuz 2026)

> Yukarıdaki iki bölüm web kaynaklarına dayanıyor. Bu bölüm, **AMD Windows portable
> arşivi bu makineye gerçekten kurulup kaynak kodu okunarak** elde edildi.
> Çelişki halinde bu bölüm üsttekileri geçersiz kılar.

## D1. RX 7800 XT'de ROCm çalışıyor — SKU belirsizliği pratikte engel değil

EK 2a'daki çelişki (AMD'nin üç dokümanı gfx1101'in Windows desteği konusunda uyuşmuyordu)
pratikte şöyle çözüldü. `ComfyUI_windows_portable_amd.7z` kurulumundan sonra:

```
python : 3.12.10 64bit          (araştırmanın tahmini birebir doğru)
torch  : 2.9.1+rocm7.2.1
torch.cuda.is_available() : True
device 0 : AMD  Radeon RX 7800 XT
hip    : 7.2.53211-158bd99533
```

**Kart çalışıyor.** AMD'nin doğrulanmış SKU listesinde adı geçmiyor olması bir engel
oluşturmuyor. Yine de arayüzde "resmen destekli" gibi kesin bir dil kullanılmamalı —
çalışması ile AMD'nin desteklemeyi taahhüt etmesi ayrı şeyler.

Küçük bir yan gözlem: torch içe aktarılırken `[WARNING] offload-arch failed with return
code 1` uyarısı basıyor. Zararsız görünüyor, GPU yine de bulunuyor.

## D2. Portable arşiv ROCm 7.2.1 taşıyor, 7.14 değil

Arşivdeki torch `2.9.1+rocm7.2.1` — yani portable, AMD'nin **üretim** wheel'lerini
(`repo.radeon.com`, ROCm 7.2.1) kullanıyor; `backends.json`'daki pip reçetesinin
işaret ettiği kararlı `repo.amd.com` 7.14 kanalını değil.

Bu bir çelişki değil: portable yolunda pip reçetesi hiç kullanılmıyor. İki yol ayrı:
- **Windows / portable** → arşivin içindeki hazır ROCm 7.2.1
- **Linux, macOS ve portable'ı olmayan durumlar** → `backends.json` pip reçetesi

## D3. ⚠️ DÜZELTME: Dinamik VRAM varsayılan DEĞİL — sadece NVIDIA'da

Birinci rapor "v0.28.0 itibarıyla dinamik VRAM varsayılan" diyordu ve buradan
"`--lowvram` geçmek artık zarar verir" sonucunu çıkarmıştım. Kurulu 0.28.0 kaynağı
bunu düzeltiyor. `main.py:243`:

```python
if args.enable_dynamic_vram or (enables_dynamic_vram() and
        comfy.model_management.is_nvidia() and not comfy.model_management.is_wsl()):
```

`cli_args.py:284`'teki `enables_dynamic_vram()` gerçekten de varsayılan olarak `True`
dönüyor — **ama yukarıdaki koşul onu `is_nvidia() and not is_wsl()` ile birleştiriyor.**
Sonuç:

| Platform | Dinamik VRAM |
|---|---|
| NVIDIA, WSL dışı | **açık** (varsayılan) |
| NVIDIA, WSL içinde | kapalı |
| AMD / Intel / Apple / CPU | **kapalı** — açmak için `--enable-dynamic-vram` şart |

Bayrağın kendi yardım metni de bunu doğruluyor: *"Enable dynamic VRAM on systems where
it's not enabled by default."* AMD portable'ının neden ayrı bir
`run_amd_gpu_enable_dynamic_vram.bat` gönderdiği de böylece anlaşılıyor; arşivin
README'si onu "bellek sorunu yaşarsan dene" diye sunuyor, varsayılan olarak değil.

**Karara etkisi:** VRAM bayrağı geçmeme kararı değişmiyor (upstream'in kendi AMD betiği de
geçmiyor), ama gerekçe farklı. AMD'de `--lowvram` bir şeyi *devre dışı bırakmaz* — aksine
metin kodlayıcıları CPU'ya taşır. Bellek sıkıntısı olan kullanıcı için doğru bayrak
`--enable-dynamic-vram`; uygulamada `config.json` içindeki `extra_engine_args`
üzerinden erişilebilir bırakıldı.

## D4. `--windows-standalone-build` ne yapıyor

Upstream'in `run_amd_gpu.bat` dosyası bu bayrağı geçiyor. Yardım metni:
*"Enable convenient things that most people using the standalone windows build will
probably enjoy (like auto opening the page on startup)."* `cli_args.py:260`:

```python
if args.windows_standalone_build:
    args.auto_launch = True
```

Yani tek belgelenmiş etkisi **açılışta tarayıcıda web arayüzünü açmak**. Bizim
uygulamamız o arayüzün yerine geçtiği için bu bayrak geçilmiyor; ayrıca
`--disable-auto-launch` açıkça geçiliyor (aynı dosyada `auto_launch = False` yapıyor).

## D5. bsdtar bahsi tuttu — 7-Zip gerekmedi

Tasarımın en riskli varsayımı buydu: `.7z` arşivini harici araç olmadan açmak.
Bu makinede 7-Zip kurulu değil, `py7zr` yok; System32'deki **bsdtar 3.8.4 / libarchive**
1,6 GB'lık arşivi sorunsuz açtı. İndirme + açma toplam **7,3 dakika**.

Kurulum sonrası `core.engine.inspect()` düzeni doğru tanıdı:
```
install : engine\ComfyUI_windows_portable\ComfyUI
kind    : portable
python  : engine\ComfyUI_windows_portable\python_embeded\python.exe
runnable: True
```

## D6. Arşivin içeriği (referans)

```
ComfyUI_windows_portable/
├── ComfyUI/                              (0.28.0)
├── python_embeded/                       (3.12.10 + torch 2.9.1+rocm7.2.1)
├── update/
├── run_amd_gpu.bat                        -> --windows-standalone-build
├── run_amd_gpu_enable_dynamic_vram.bat    -> + --enable-dynamic-vram
└── README_VERY_IMPORTANT.txt
```

README'nin önerdiği model: `sd_xl_base_1.0_0.9vae.safetensors`. Bizim `models.json`
`sd_xl_base_1.0.safetensors` kullanıyor — ikisi de aynı depoda ve ungated; 0.9vae
varyantı düzeltilmiş VAE taşıyor. Değiştirmeye değer mi, üretim testinden sonra bakılacak.

---

# EK 3: WSL2 kararı (26 Temmuz 2026)

**Karar: WSL2 sihirbaza bir arka uç olarak eklenmiyor.** Gerekçe ve bunun yerine
yapılanlar aşağıda.

## Neden eklenmiyor

**1. Sihirbaz onu zaten otomatikleştiremez.** WSL2 yolunun adımları: WSL2'yi etkinleştir
(yönetici yetkisi + yeniden başlatma), bir Ubuntu dağıtımı kur, WSL2'ye özel Adrenalin
sürücüsünü kur, dağıtımın içine derleme araçlarını kur, `librocdxg`'yi **kaynaktan derle**
(cmake/make), sonra dağıtımın içinde ROCm PyTorch kur. Bunların çoğu bizim
süreçten yapılamaz; yapılabilse bile kullanıcıyı yeniden başlatma isteyen bir
kurulum akışına sokmak, "çift tıkla çalışsın" iddiasıyla bağdaşmıyor.

**2. Native Windows ROCm bu donanımda çalışıyor.** Bugün doğrulandı (EK 2, D1): aynı kart,
aynı model, çalışan üretim. WSL2'nin sunduğu ek şeyler — Flash Attention, Triton,
`torch.compile`, eğitim desteği — bizim yaptığımız iş için gerekmiyor. **Eğitim yapmıyoruz,
çıkarım yapıyoruz.**

**3. Uygulama tarafında yeni kırılma yüzeyleri açıyor.** Model klasörü ya dağıtımın
dosya sisteminde kalır (Windows'tan `\\wsl$\...` üzerinden erişilir) ya da `/mnt/d`
üzerinden okunur (yavaş). Motoru başlatma/durdurma `wsl` çağrısına dönüşür. İkisi de
sihirbazın kapsamını, karşılığını vermeyen biçimde büyütüyor.

## Bunun yerine yapılan

WSL2 kullanıcısını dışlamak gerekmiyor, çünkü uygulama **portu dinleyen her motora**
bağlanıyor — motoru kimin başlattığı önemli değil. WSL2 varsayılan olarak
`localhostForwarding` ile geldiği için dağıtım içinde çalışan bir ComfyUI, Windows
tarafından `127.0.0.1:8188` olarak görünür.

Bu senaryoyu düşünürken bir hata bulundu ve düzeltildi: Kurulum sekmesi, **motor
çalışıyor ama yerel kurulum bulunamıyorsa** yine "Motoru kur" düğmesi gösteriyordu.
Artık önce `engine_alive` kontrol ediliyor; bağlı bir motor varken kurulum teklif
edilmiyor. Bu, WSL2 dışında "kullanıcı ComfyUI'yi başka bir yere kurmuş" durumunu da
düzeltiyor.

⚠️ **Doğrulanmadı:** WSL2 içindeki bir ComfyUI'ye Windows'tan bağlanmayı bu makinede
denemedim (WSL2 kurulu değil). `localhostForwarding` varsayılanı üzerinden çalışması
gerekir, ama teyit edilmiş değil. Denenirse `--listen 0.0.0.0` gerekebilir.

## Yeniden değerlendirilmesi gereken durum

Native Windows ROCm bir kart ailesinde bozulursa ya da AMD Windows desteğini geri
çekerse, WSL2 tek yol haline gelir. O noktada karar "sihirbaza ekle" değil, muhtemelen
"kullanıcıyı elle kuruluma yönlendir ve uygulama sadece bağlansın" olur.

---

# EK 4: int8, bizim yığınımızda motoru çöküyor (26 Temmuz 2026)

**Bulgu: int8 kuantize modeller ComfyUI'nin AMD portable yığınında kullanılamaz.
Hata vermiyorlar — süreci komple düşürüyorlar.**

> ⚠️ **Kapsam düzeltmesi (aynı gün, EK 5'ten sonra):** Bu bulgu "ROCm/Windows'ta
> int8 çalışmaz" diye genelleştirilmemeli. Bizim kurulumumuzda **triton yok**
> (`comfy_kitchen backend triton: available: False, ImportError: No module named
> 'triton'`), o yüzden int8 yolu `torch._int_mm`'e düşüyor ve orada fault veriyor.
> Triton kurulu bir yığında `comfy_kitchen` muhtemelen triton çekirdeğini
> kullanır. Nitekim `patientx-cfz/comfyui-rocm` (triton kuruyor) int8'in fp8'den
> **%25-40 hızlı** olduğunu bildiriyor — bizim ölçtüğümüzün tersi. Doğru ifade:
> *triton'suz portable yığında int8 çöküyor.*

Z-Image Turbo'nun `z_image_turbo_int8_convrot` varyantı denendiğinde motor
`0xC0000005` (access violation) ile çöktü. Python traceback'i değil, native yığın:

```
Windows fatal exception: access violation
Exception Code: 0xC0000005
  torch_hip.dll + ... at::cuda::_int_mm() + 0x10D
Stack (most recent call first):
  comfy_kitchen/backends/eager/quantization.py:753 in fast_int8_mm
  comfy_kitchen/backends/eager/quantization.py:778 in _int8_matmul_accumulate
  comfy_kitchen/backends/eager/quantization.py:994 in int8_linear
```

Yani `torch._int_mm` çağrısı `torch_hip.dll` içinde fault veriyor.

**Yanıltıcı olan:** motor açılışta yeteneklerini şöyle bildiriyordu:

```
Native ops: int8_tensorwise, convrot_w4a4 , emulated ops: float8_e4m3fn, nvfp4, ...
```

int8 "native" listesinde. Ama çekirdek çağrıldığında çöküyor. **Motorun yetenek
raporu bir garanti değil.**

## Neyin çalıştığı, neyin çalışmadığı

| | ROCm/Windows (RX 7800 XT) |
|---|---|
| bf16 / fp16 | ✅ çalışıyor (SDXL) |
| **fp8 (emulated)** | ✅ çalışıyor — FLUX.2 fp8 diffusion modeli **ve** fp8_mixed metin kodlayıcı sorunsuz yüklenip çalıştı |
| **int8 / convrot (native)** | ❌ **süreç çöküyor** |
| nvfp4 | denenmedi (emulated listesinde; muhtemelen fp8 gibi çalışır) |

Araştırmanın MPS için verdiği uyarı (`torch._int_mm`'in Metal çekirdeği yok, fp8
tensörleri var ama hesaplayamıyor) ROCm/Windows'ta **daha kötü** biçimde geçerli:
eksik değil, çöküyor.

## Alınan aksiyonlar

1. **`models.json`'daki Z-Image girdisi tamamen bf16'ya çevrildi.** Kuantize varyant
   indirme boyutunu 11,3 GB'a düşürüyordu ama kullanılamıyor. bf16 sürüm 19,3 GB, ama
   çalışıyor ve kuantizasyon içermediği için **Apple Silicon'da da çalışabilen tek
   ikinci model** oluyor (SDXL'in yanında)
2. **Kullanılamayan dosyalar silindi** — int8 modeli ve fp8 metin kodlayıcı (11,1 GB)
3. **Motor günlüğü artık dosyaya yazılıyor.** Çöküş bunu zorunlu kıldı: motor ayrı bir
   konsol penceresinde çalışıyordu, süreç ölünce pencere de kapandı ve traceback
   kayboldu. `core/engine.py` artık çıktıyı kurulum klasöründeki `engine.log`'a yazıyor
   ve `log_tail()` ile okunabiliyor; Kurulum sekmesi motor 90 saniyede açılmazsa son
   satırları gösteriyor. Kullanıcıya "hatayı oku" demek, okuyacak bir yer olmadan
   anlamsızdı

## Katkıcı için kural

Kataloğa kuantize bir model eklerken **gerçek üretim testi yapılmadan
kabul edilmemeli.** Model yüklenmesi ve örnekleyicinin başlaması yeterli sinyal değil —
bu çöküş tam olarak örnekleyicinin ilk adımında, `0/8` göstergesinde oldu.

---

# EK 5: `patientx-cfz/comfyui-rocm` incelemesi (26 Temmuz 2026)

Bizim sihirbazın AMD'ye özel muadili. İncelenme sebebi: ya benimseyecek bir şey
bulmak, ya da farkımızı netleştirmek. İkisi de oldu.

## Kapsam farkı

| | comfyui-rocm | bu proje |
|---|---|---|
| Platform | **Sadece Windows** | Windows, Linux, macOS |
| Ekran kartı | **Sadece AMD** (GCN5/Vega → RDNA4) | NVIDIA, AMD, Intel, Apple, CPU |
| Kapsam | Kurulumcu + başlatıcı | Uygulamanın kendisi |
| Model indirme | Yok — *"copy them into your `models/checkpoints` folder"* | Lisans bilgisiyle katalog, 4 mimari |
| Dil | Tek | Altı |

RDNA2 ve daha eskisini de destekliyor olması dikkat çekici — bizim ROCm-Windows
yolunun kapsamadığı kartlar. Bunu TheRock paketleriyle yapıyor. Bizim
`backends.json`'da RDNA3 altı Windows AMD kartları CPU'ya düşüyor; oradaki
kullanıcı için o repoya yönlendirmek dürüst bir seçenek olabilir.

## Benimsenmeye değer olan: attention paketleri

Kurulumuna **triton, sage-attention, flash-attention, bitsandbytes** dahil ediyor
ve *"Flash Attention is now available for all RDNA GPUs"* diyor.

Bizim kurulumumuzda **hiçbiri yok** — doğrudan kontrol edildi:

```
triton: yok   sageattention: yok   flash_attn: yok   bitsandbytes: yok
[INFO] Using pytorch attention          <- temel yol
[INFO] Found comfy_kitchen backend triton: {'available': False,
        'unavailable_reason': "ImportError: No module named 'triton'"}
```

Bu, Z-Image'ın **19 sn/adım** yapmasının muhtemel açıklaması. Araştırmanın
birinci turu da ROCm-Windows'ta attention çekirdeklerinin Linux'un gerisinde
kaldığını, Sage Attention'ın çalışmadığını söylüyordu (EK 1, 2b) — ama o zaman
"kurulabilir" olduğunu bilmiyorduk.

## Neden şimdi denenmedi

Denenmesi gereken şey belli: portable'ın `python_embeded`'ına triton ve
flash-attention kurup Z-Image'ı yeniden ölçmek. Yapılmadı, çünkü:

1. **Doğrulanmış bir kurulumu riske atıyor.** Şu anki kurulum dört model
   mimarisinde çalışıyor durumda ve bu değerli. Windows+ROCm için triton paketinin
   doğru adı ve kaynağı belirsiz (`pytorch-triton-rocm` PyPI'da Windows tekerleği
   sunmuyor); yanlış tekerlek çekmek çalışan yığını bozabilir
2. **Ürün kararı gerektiriyor.** Sihirbaz bu paketleri kurmalı mı? Kurarsa kurulum
   süresi ve kırılganlığı artar; kurmazsa hız masada kalır. Ölçmeden karar verilemez

## Yapılacaklar (denenirse)

- [ ] `patientx-cfz/comfyui-rocm`'un `install.bat`'ini okuyup triton ve
      flash-attention'ı **hangi kaynaktan** kurduğunu çıkar (README söylemiyor)
- [ ] Portable'ın kopyasında dene, aslında değil
- [ ] Z-Image'ı 8 adım / 1024²'de yeniden ölç (temel: 19 sn/adım, 186 sn)
- [ ] int8 varyantını yeniden dene — triton varsa çökmeyebilir (EK 4 düzeltmesi)
- [ ] Kazanç anlamlıysa: sihirbaza opsiyonel "hız paketleri" adımı olarak eklenmesi
      tartışılsın

---

## Açıkça doğrulanamayanlar

1. **AMD Windows performans rakamları** — RX 7800 XT için birincil kaynaklı ölçüm bulunamadı
2. **CUDA 13.x için Windows minimum sürücü** — NVIDIA artık yayınlamıyor
3. **`ComfyUI_windows_portable_amd.7z`'nin hangi wheel index'iyle derlendiği** — CI'da elle girilen parametre
4. **MPS'te fp8'in hesaplanamaz olması** — GitHub tartışmaları, resmî doküman değil
5. **macOS SDXL süresi (~60–90 sn)** — ikincil kaynak
6. **ComfyUI v0.28.3 içeriği** — etiket var, sürüm notu yok
7. **`amd` ve `intel` portable'larının içindeki Python/torch sürümleri** — CI yapılandırmasından çıkarsandı
8. **`openapi.yaml`'ın sadece bulut olduğu** — tam route taramasından çıkarım
9. **`CheckpointLoaderSimple.CATEGORY`'yi değiştiren tam sürüm** — v0.23.0–v0.25.0 arasına daraltıldı
10. **Vulkan / AMD Amuse** — incelenmedi
11. **HiDream-O1 / Z-Image / Krea 2 VRAM rakamları** — docs.comfy.org yayınlamıyor; üretici veya blog iddiası
