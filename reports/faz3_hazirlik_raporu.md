# Faz 3 hazırlık raporu (22.12.2026)

## Sonuç

**Düzeltilmiş senaryonun pilotu bütün denetimlerden geçti; 34 koşuluk v2 üretimi için engel kalmadı.**

- **Uyku denetimi** çalışıyor ve Faz 2'deki gerçek uyku olayını reddediyor.
- **Ortak DoH** amacına ulaştı: pilotta `session` düzeyindeki 6 pozitif kenarın 6'sı da meşru trafikle karışık. v1 pilotunda bu 4'te 0'dı.
- **Oturum yaşı ipucu giderildi:** boşta kapanma süresi 160-300 sn oldu. AUC benzetimde 0,503, yeni pilotta 0,566 (ilk pilotta 0,810).
- **Kalan ipucu:** dilim süresi, benzetimde AUC 0,679.
- **Test:** 24 koşu, 72 sızıntı olayı.

Testler: **116/116 geçti** (81 eski, 35 yeni).

## 1. Değişiklikler

Ayrıntı ve sürüm notu: `docs/05_faz3_senaryo_v2.md`.

| Alan | Değişiklik |
|---|---|
| Uyku denetimi | `sim/uyku.py`: Kernel-Power 42/107/506/507, duvar saati sapması > 15 sn, plandan süre farkı > 15 sn. Biri varsa ya da kayıt okunamıyorsa koşu reddedilir |
| Senaryo v2 | `sim/senaryo_v2.py`: ortak DoH bağlantısı, 2 yerine 10 tekil zor negatif, log-normal aralıklı sızıntı |
| Etiket ve ölçüm | Ortak oturumda etiket dilim başına; seyrelme `mixing.py` ile ölçülür |
| Çalışma klasörü | Geçici üretim dosyaları proje içinde (`data/interim/uretim/`); 23.12'de `/var/tmp/exfilgraph`'a taşındı |

**Uyku denetiminin gerçek kayıtlarla sınanması:**

| Aralık | Beklenen | Sonuç |
|---|---|---|
| 21.12 18:10 - 18:23 (Faz 2'deki donma) | Ret | Ret, 7 kayıt |
| 22.12 14:20 - 14:25 (uyku) | Ret | Ret, 2 kayıt |
| 21.12 18:23 - 22.12 12:30 (v1 üretimi) | Kabul | Kabul, 0 kayıt |

**v1 değişmedi:** 10 koşunun senaryo SHA-256 değerleri ve seyrelme sayıları aynı.

## 2. Pilot (`pilot_v2b_01`, 1 saat, tohum 1901)

İlk pilotla (`pilot_v2_01`) aynı tohum; yalnızca boşta kapanma süresi farklı.

| Ölçüm | İlk pilot (60-180 sn) | **Yeni pilot (160-300 sn)** |
|---|---|---|
| Yakalanan paket | 728.671 | **728.673** |
| `cekirdek_dusen` | 0 | **0** |
| Geri giden zaman damgası | 0 | **0** |
| Duvar saati sapması (sınır 15 sn) | 0,012 sn | **0,014 sn** |
| Uyku/uyanma kaydı | 0 | **0** |
| Yakalanan süre (plan 3.600 sn) | 3.596,9 sn | **3.595,7 sn** |
| En uzun sessizlik | 4,9 sn | **4,6 sn** |
| Pozitif / kenar (300 sn `pair`) | 11 / 940 | **13 / 934** |

### Ortak DoH seyrelmesi (300 sn)

| Düzey | v1 pilotu: karışık / pozitif | Yeni v2 pilotu: karışık / pozitif | v2'de tünelin sorgu payı (medyan) |
|---|---|---|---|
| `pair` (`seyrelen_doh_kenari`) | 4 / 4 (%100) | 5 / 5 (%100) | %17 |
| `session` | 0 / 4 (%0) | **6 / 6 (%100)** | %15 |

Sayılar küçük: tek tünelin birkaç penceresi.

### Zor negatifler ve sızıntı aralıkları

CV: aralıkların standart sapması / ortalaması. 0 sabit aralık demektir.

| Etiket | Akış | Gönderim | En uzun oturum | CV, v2 | CV, v1 pilotu |
|---|---|---|---|---|---|
| `exfil_tls` | 1 | 23 | 840 sn | **1,52** | 0,38 |
| `exfil_quic` | 1 | 9 | 887 sn | **1,14** | 0,16 |
| `exfil_doh` | 1 | 26 | 2.174 sn (ortak) | **0,75** | 0,41 |
| `benign_kisisel_senkron` | 6 (v1: 2) | 10-28 | 286-1.229 sn | 0,12-0,90 | 0,46-0,60 |
| `benign_cihaz_bulutu` | 4 (v1: 0) | 12-20 | 743-1.372 sn | 0,14-0,84 | - |

- Tek cihazın kullandığı hedef 5'ten 12'ye çıktı (10 zor negatif, 2 sızıntı).
- Giden hacim örtüşüyor: TLS/QUIC sızıntısı 27-52 KB, zor negatifler 20-135 KB.
- Bu pilotta en düzensiz iki akış yine de sızıntı. Zor negatiflerin yarısı aynı dağılımı kullanıyor, ama 3 olayla ayrışma olup olmadığı söylenemez; `train` verisinde bakılmalı.

## 3. Oturum yaşı ipucu ve düzeltmesi

İlk ayarda bağlantı 60-180 sn boşta kalınca kapanıyordu. Meşru sorguların arası 150 sn'ye çıkabildiği için meşru bağlantılar sık kapanıyor, tünel ise bağlantıyı açık tutuyordu. Süre 160-300 sn yapıldı.

AUC 0,5 ise özellik sızıntıyı ele vermez (`scripts/faz3_doh_ipucu.py`):

| Kaynak | Ayar | Oturum yaşı AUC | Dilim süresi AUC |
|---|---|---|---|
| Benzetim, havuzun sızıntılı 33 koşusu, 6 saat | 60-180 sn | 0,769 | 0,814 |
| Benzetim, havuzun sızıntılı 33 koşusu, 6 saat | **160-300 sn** | **0,503** | 0,679 |
| İlk pilot | 60-180 sn | 0,810 | 0,664 |
| Yeni pilot | **160-300 sn** | **0,566** | 0,560 |

- **Pilotun 0,566 değeri tek başına zayıf kanıttır:** 6 pozitif dilim, 2 oturum. Benzetime göre düzeltme doğru çalışırken tek pilotta değer 0,32-0,90 arasında çıkabilir; bu aralık pilottan önce belirlendi.
- **Mekanizma doğrudan doğrulandı:** ilk pilotta 111 ortak oturumun 86'sı boşta kaldığı için kapanmıştı. Yeni pilotta 34 oturumun hiçbiri bu nedenle kapanmadı.
- **Dilim süresi ipucu sürüyor** (benzetimde 0,679). Tünelin fazladan sorgu göndermesinden geldiğini düşünüyorum; ayrıca ölçülmedi.

## 4. Tam üretim planı

| Bölüm | Koşu | Tohum | Sızıntı olayı |
|---|---|---|---|
| `train` | 6 (biri sızıntısız) | 1101-1106 | 15 |
| `val` | 4 | 1201-1204 | 12 |
| `test` | 24 | 1301-1324 | **72** |
| **Toplam** | **34** | | **99** |

- **Süre:** 3 paralel, 12 parti, parti başına ~6 saat 6 dakika: **~73-74 saat**.
- **Disk:** kalıcı **~2,2 GB**, üretim sırasında ayrıca geçici ~1 GB. Boş alan 206 GB. Hesap, v1 ortalamasının (koşu başına 64 MB) pilot oranıyla (1,06) çarpımıdır.
- **Test gücü:** 72/72 yakalanırsa recall'un iki yanlı %95 alt sınırı %95'i geçer. Tek kaçırma bunu bozar.

## 5. Üretim komutu

Tek parça, PowerShell'de proje klasöründen:

```powershell
powershell -ExecutionPolicy Bypass -File sim\baslat.ps1 configs/havuz_v2.json -Paralel 3
```

- Kapağı kapatmayın, adaptörü takılı tutun. Betik kapak kapanmasını engelleyemez; denetim o partiyi reddeder.
- Windows Update'i duraklatın. Etkin saatler 09-03; gece yeniden başlatma üretimi durdurur.
- Kesilirse aynı komut kaldığı yerden sürer. Reddedilen koşu aynı çağrıda yinelenmez; komutu yeniden çalıştırmak gerekir.

## Açık riskler

1. **OneDrive altında uzun paralel üretim denenmedi.** Geçici dosyalar artık proje klasöründe. 1 saatlik tek koşuda ve 1 dakikalık üç paralel koşuda düşen paket 0; 6 saatlik üç paralel koşu ilk partide sınanacak. İlk partiden sonra `cekirdek_dusen` kontrol edilmeli.
2. Zor negatifler sızıntıyla bilerek örtüşüyor. %0,05 FPR hedefi v2'de tutmayabilir.
3. Pilot tek koşu ve 3 olaydır; model başarısı hakkında bir şey söylemez.

## Kapanan kararlar

1. Boşta kapanma süresi 160-300 sn; 1 saatlik pilot yinelendi.
2. Test 24 koşu, 72 olay; havuz 34 koşu.
3. Üretim tek parça, 3 paralel.
