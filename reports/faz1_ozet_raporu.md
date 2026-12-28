# Faz 1 kapanış raporu (20.12.2026, ilk havuz turu eklendi 21.12.2026)

## Sonuç

**Faz 1'in altyapısı tamamlandı; 10 koşuluk havuzun ilk 3 koşusu üretildi ve denetimden geçti.** Veri üretimi, etiketleme, graf dönüşümü ve otomatik denetim uçtan uca çalışıyor. Altı saatlik üç paralel koşuda düşen paket, geri giden zaman damgası, çökme ya da bellek şişmesi görülmedi. Kalan 7 koşu (`kosu_04`–`kosu_10`) **üretilmedi**; yaklaşık 18 saat sürer.

## Kararlar

- **Ana veri:** kendi yalıtılmış simülasyonumuz. Açık veri setleri yalnızca referans (`docs/00_veri_seti_analizi.md`).
- **Yanlış alarm hedefi:** en çok %0,05 FPR, en az %95 yakalama ile. Yanında cihaz başına günlük yanlış alarm raporlanır (`docs/00_proje_baglami.md`).
- **Boşluk iddiası:** *Makalenin incelediği 53 çalışma içinde, TLS 1.3/DoH/QUIC üzerinden veri sızıntısını cihaz-hedef grafı ve zamansal GNN ile ele alan bir çalışma yoktur.* Veri sızıntısına ayrılan tek çalışma P05, KMIP üzerinde LSTM otokodlayıcı kullanır.
- **Donanım:** CPU. MX350 çalışıyor ama ölçülen dört boyutta da CPU'dan yavaş (`docs/00_ortam_denetimi.md`).

## Görevler

| Görev | Durum | Kanıt |
|---|---|---|
| Rollerin, hedeflerin ve pencerelerin tohumdan rastgele seçilmesi | Tamam | `tests/test_senaryo.py`: aynı tohum birebir aynı, farklı tohum farklı roller |
| DoH ve oturum bütünlüğü | Tamam | `tests/test_oturum.py`; pilotta 1.290 oturumun 1.290'ı kayıtla birebir eşleşti |
| Kalıcı ortam, MX350 ölçümü | Tamam | `scripts/ortam_kur.sh`, `scripts/gpu_olc.py` |
| Uzun pilot | Tamam (1 saat) | Aşağıda |
| Havuz üreticisi | Tamam | Üç paralel deneme koşusu geçti; zorla kapatılınca biten koşuyu atlayıp yarım kalanı yeniden üretti |
| 10 koşuluk havuz | **3/10** (`kosu_01`–`kosu_03`, hepsi train) | Aşağıda; `data/synthetic/havuz_v1/kosu_0*/ozet.json` |
| Faz 2 ön hazırlığı | Tamam (eğitim yok) | `docs/04_faz2_on_hazirlik.md` |

Birim testleri: 72/72 geçti (21.12.2026, ilk turdan sonra). Ham ölçümler: `reports/faz1_dogrulama.json`, `data/synthetic/pilot/pilot_01/ozet.json`.

## Pilot sonucu

| Ölçü | Değer |
|---|---|
| Süre | 1 saat, 12 cihaz |
| Yakalanan / çekirdekte düşen paket | 664.467 / **0** |
| Geri giden zaman damgası | 0 |
| En uzun sessizlik | 6,6 sn |
| Oturum / akış dilimi | 1.290 / 1.486 |
| Disk | Ham 49 MB, sıkıştırılmış 11 MB |
| En yüksek ek bellek | 736 MiB |
| Sızıntı başlangıcının plandan sapması | En çok 2 sn |

| Pencere | Graf | Kenar | Pozitif | Oran |
|---|---|---|---|---|
| 300 sn | 13 | 854 | 14 | %1,64 |
| 3600 sn | 2 | 182 | 6 | %3,30 |

| Sınıf | Oturum | Giden | Gelen |
|---|---|---|---|
| `benign_web` | 612 | 10,5 MB | 182,3 MB |
| `benign_doh` | 510 | 1,4 MB | 1,9 MB |
| `benign_video` | 122 | 11,1 MB | 235,7 MB |
| `benign_yedekleme` | 26 | 47,6 MB | 0,5 MB |
| `benign_telemetri` | 12 | 467 KB | 119 KB |
| `benign_kisisel_senkron` | 5 | 191 KB | 46 KB |
| `exfil_tls` | 1 | 20 KB | 4 KB |
| `exfil_quic` | 1 | 39 KB | 9 KB |
| `exfil_doh` | 1 | 10 KB | 10 KB |

## Havuzun ilk turu (`kosu_01`–`kosu_03`)

20.12.2026 18:18:30'da üçü aynı anda başladı, 21.12.2026 00:21:48'de üçü de `TAMAM` olarak bitti (duvar saati 6 sa 3 dk). Komut: `sim\baslat.ps1 configs/havuz.json -Paralel 3 -EnCok 3`.

| Ölçü | `kosu_01` | `kosu_02` | `kosu_03` |
|---|---|---|---|
| Tohum / bölme | 101 / train | 102 / train | 103 / train |
| Ölçülen süre | 21.595,7 sn | 21.601,8 sn | 21.598,3 sn |
| Yakalanan paket | 4.419.480 | 4.072.823 | 4.311.126 |
| `cekirdek_dusen` | **0** | **0** | **0** |
| Kapsam dışı paket | 0 | 0 | 0 |
| Geri giden zaman damgası | **0** | **0** | **0** |
| En uzun sessizlik | 6,79 sn | 6,48 sn | 9,96 sn |
| Oturum / akış dilimi | 7.948 / 9.252 | 7.741 / 9.053 | 7.727 / 8.993 |
| Ham / sıkıştırılmış PCAP | 325,2 / 69,3 MB | 304,9 / 68,0 MB | 316,2 / 68,5 MB |
| Denetim süresi / belleği | 182 sn / 729 MiB | 173 sn / 707 MiB | 177 sn / 716 MiB |

Toplam: 12.803.429 paket, ham PCAP 946 MB, klasörde 206 MB (sıkıştırılmış PCAP + akış + etiket). Ham PCAP'ler denetimden sonra WSL'den silindi; ölçülen süreler 6 saatten en çok 4,3 sn sapıyor.

| Pencere | Graf | Kenar | Pozitif | Oran |
|---|---|---|---|---|
| 300 sn | 3 × 73 | 15.477 | 186 | %1,20 |
| 3600 sn | 3 × 7 | 1.931 | 23 | %1,19 |

| Sınıf | Oturum (01 / 02 / 03) | Giden, üç koşu toplamı |
|---|---|---|
| `benign_web` | 3.755 / 3.736 / 3.677 | 192,3 MB |
| `benign_doh` | 2.962 / 3.016 / 3.004 | 24,8 MB |
| `benign_video` | 953 / 690 / 808 | 215,8 MB |
| `benign_yedekleme` | 229 / 232 / 189 | 1.128,9 MB |
| `benign_telemetri` | 12 / 12 / 12 | 9,8 MB |
| `benign_kisisel_senkron` | 30 / 46 / 29 | 3,9 MB |
| `exfil_doh` | 5 / 7 / 6 | 280 KB |
| `exfil_quic` | 1 / 1 / 1 | 471 KB |
| `exfil_tls` | 1 / 1 / 1 | 464 KB |

**DoH seyrelmesi büyük:** pozitif 300 sn kenarların 29/65, 23/61 ve 17/60'ı meşru DoH ile aynı kenarda karışık (`seyrelen_doh_kenari`). Pilottaki sorun havuzda da sürüyor; oturum düzeyi kenar Faz 2'de denenmeli (`docs/04_faz2_on_hazirlik.md`).

**Kararlılık:**
- Çökme yok: üç koşu da kendiliğinden `TAMAM` bitti, iş çıkış kodu 0.
- Windows bekleme olayı yok: koşu aralığında Kernel-Power kaydı 0.
- Bellek şişmesi yok. WSL'deki boş bellek (üç koşu ortak) başlangıçtan 5 dk sonra 8.989 MiB, bitişte 8.883 MiB: 6 saatte 106 MiB, saatte yaklaşık 18 MiB düşüş. En yüksek ek bellek 2.883 MiB, en az boş bellek 8.416 MiB. Bitişte WSL'de ad alanı kalmadı, 11.272 MiB kullanılabilir.

## Pilotun ortaya çıkardığı sorunlar

Pilot üçüncü denemede geçti.

1. **İlk deneme kesildi.** PyTorch indirmeleri WSL önbelleğini şişirdi ve Windows'ta bellek azaldı. Çözüm ortam belgesinde.
2. **İkinci deneme denetimden döndü.** WSL'in sistem saati koşu içinde 844 kez geri alınmış, süreler yaklaşık %4 kaymıştı. Yakalama ve istemciler artık ham donanım saatini kullanıyor; 53 saniyelik ölçümde Windows'tan 3 milisaniye saptı. Denetime geri giden damga kuralı eklendi.
3. **Ekran kapanınca Windows beklemeye geçiyordu.** Başlatıcı koşu boyunca ekranı açık tutuyor. Üçüncü denemede bekleme olayı görülmedi.

## %0,05 hedefi bu ağda ne demek?

İlk havuz turunda bir cihaz, 300 saniyelik her pencerede ortalama 5,8 zararsız kenar üretti (15.291 zararsız kenar / 219 graf / 12 cihaz; pilotta 5,6). Bu günde yaklaşık 1.680 kenar eder. %0,05 FPR, **cihaz başına günde yaklaşık 0,84 yanlış alarm** demektir. Bu hesap 6 saatlik temponun 24 saat sürdüğünü varsayar.

**Test kümesi bu hedefi ancak sınırda ölçebilir.** İlk tur temposuyla iki test koşusu yaklaşık 10.200 zararsız kenar verecek. %0,05 altını %95 güvenle söyleyebilmek için bu kenarlarda **en çok 1 yanlış alarm** çıkmalı. Kenarlar birbirinden bağımsız olmadığından gerçek belirsizlik daha da büyüktür. Testte yalnızca 6 ayrı sızıntı olayı bulunacağı için yakalama oranı da kaba ölçülür. Kesin iddia için test koşularını artırmak gerekir; `configs/havuz.json` sonuna yeni tohumlu satır eklemek yeterli.

## Havuzun kalanını üretmek

PowerShell'de, proje klasöründen:

```powershell
powershell -ExecutionPolicy Bypass -File sim\baslat.ps1 configs/havuz.json -Paralel 3
```

- Biten `kosu_01`–`kosu_03` atlanır; kalan 7 koşu yaklaşık 18 saat sürer (6 saatlik 3 tur: 3 + 3 + 1). Geceleri bölerek üretmek için `-EnCok 3` ekleyin: her çağrı 3 koşu, yaklaşık 6 sa 5 dk.
- Yarıda kesilirse aynı komut kaldığı yerden devam eder. Kesilen koşunun kendisi baştan başlar.
- Disk: ilk tur koşu başına yaklaşık 69 MB tuttu; 10 koşu toplamı yaklaşık 690 MB olur. Klasör OneDrive'da olduğu için bu veri eşitlenir.
- Adaptör takılı, kapak açık kalsın. Ekran açık kalır.
- İlerleme (WSL): `~/exfilgraph/.venv/bin/python sim/havuz_uret.py configs/havuz.json --durum`

## Açık noktalar

- Havuzun 7 koşusu (3 train, 2 val, 2 test) üretilmedi. Val ve test koşuları olmadan hiçbir başarı ölçülemez.
- DoH sızıntısı havuzda da pozitif kenarların yaklaşık üçte birinde meşru DoH ile aynı kenarda karışık. Pilot verisinde oturum düzeyi kenar karışmayı gideriyor, kanal düzeyi gidermiyor (`docs/04_faz2_on_hazirlik.md`); havuz verisinde henüz ölçülmedi.
- Yavaş TLS ve QUIC sızıntılarında 300 saniyelik pencere periyodiklik hesabı için fazla kısa. Uzun geçmişli öznitelik (`src/exfilgraph/history.py`) pilotta bunu hesaplanabilir yaptı, ama telemetri sızıntıdan daha periyodik; tek başına ayırıcı değil.
- Simülasyon gerçek kullanıcı davranışını temsil etmez; burada alınan başarı gerçek ağ için kanıt değildir.
- Sistematik literatür taraması yapılmadı; boşluk iddiası yalnızca makalenin kapsamı için geçerlidir.
