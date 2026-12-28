# Ortam denetimi (20.12.2026)

| Bileşen | Bulunan | Durum |
|---|---|---|
| İşletim sistemi | Windows 11 Pro + WSL2 Ubuntu 24.04 | Uygun |
| İşlemci / bellek | i5-1135G7 / 23,8 GB | Uygun |
| Ekran kartı | GeForce MX350, 2 GB | CUDA 12.6 ile çalışıyor ama CPU'dan yavaş; **kullanılmıyor** |
| Boş disk | 236 GB | Yeterli |
| Python (Windows) | 3.13 | Uygun |
| PyTorch, PyG, NetworkX, pandas vb. | WSL'de `~/exfilgraph/.venv` | Kuruldu |
| DGL | Kurulu değil | Gerekmiyor; yol haritası PyG'yi seçmiş |
| Docker | Kurulu, servis kapalı | Faz 1'de kullanılmadı |
| Zeek, TShark, Wireshark | Yok | Gerekmedi; kendi `dpkt` çıkarıcımız var |
| WSL ağ ad alanları, `tc netem` | Çalışıyor | Simülasyon bunlarla yapılıyor |

## Bulgu: PyTorch 2.16 ile PyG 2.8.1 uyumsuz

En güncel sürümler birlikte kurulunca PyG import edilemiyor: `module 'torch.jit' has no attribute 'script'`. PyTorch 2.13, 2.14 ve 2.15 denendi, üçü de çalıştı. `requirements.txt` bu yüzden 2.15.0'a sabitlendi.

## Kalıcı ortam

Ortam WSL dosya sistemindedir: `~/exfilgraph/.venv` (2,1 GB, Python 3.12, PyTorch 2.15.0 CPU). Proje klasörü OneDrive içinde olduğundan oraya kurulmaz. WSL Ubuntu'da, proje klasöründen:

```bash
sudo apt install python3-venv     # bir kez; bu makinede kuruldu
bash scripts/ortam_kur.sh         # tekrar çalıştırmak güvenli
~/exfilgraph/.venv/bin/python -m pytest
```

Betik sürümleri `requirements.txt` ve `sim/requirements.txt` dosyalarından alır, `pip check` çalıştırır ve `TGNMemory`'yi import eder. CPU derlemesi bilerek seçilir; PyPI'nin varsayılan Linux paketi gigabaytlarca CUDA dosyası indirir.

## CPU mu, MX350 mi? Karar: CPU

`scripts/gpu_olc.py`, 12 pencerelik bir GATv2 + GRU modelinin tam eğitim adımını ölçer (15 adımın ortalaması).

| PyTorch derlemesi | MX350'de sonuç |
|---|---|
| 2.15.0 + CUDA 13.2 | **Çalışmıyor:** `no kernel image is available`. Kart `sm_61`, derleme en az `sm_75` istiyor |
| 2.14.1 + CUDA 12.6 | Çalışıyor; `TGNMemory` ileri ve geri geçişi de tamam |

2.14.1 + CUDA 12.6 ortamındaki süreler:

| Pencere başına | CPU | MX350 | En çok VRAM |
|---|---|---|---|
| 35 düğüm, 70 kenar (bir simülasyon penceresi ölçeği) | **30 ms** | 52 ms | 19 MiB |
| 320 düğüm, 640 kenar | **44 ms** | 49 ms | 42 MiB |
| 2.000 düğüm, 8.000 kenar | **246 ms** | 386 ms | 270 MiB |
| 4.000 düğüm, 32.000 kenar | **939 ms** | 1.210 ms | 824 MiB |

CPU dört boyutta da daha hızlı. MX350'yi kullanmak ayrıca PyTorch'u eski sürüme indirmeyi gerektirir. Ölçüm sırasında pilot koşu da çalışıyordu; bu yük CPU'nun aleyhinedir, yani kararı değiştirmez. Tek bir model ve tek ölçüm turu denendi; Faz 2-3'te çok daha büyük bir model seçilirse ölçüm yinelenmeli.

## WSL belleği

WSL'in dosya önbelleği Windows'ta dolu bellek gibi görünür. Büyük indirmeler önbelleği 9,7 GB'a çıkardı, Windows'ta boş bellek 2 GB'a düştü ve ilk pilot koşu bu yüzden durduruldu. Büyük kurulumları veri üretimiyle aynı anda yapmayın. Önbelleği boşaltmak için (PowerShell):

```powershell
wsl -d Ubuntu -u root -- sh -c "sync; echo 3 > /proc/sys/vm/drop_caches"
```
