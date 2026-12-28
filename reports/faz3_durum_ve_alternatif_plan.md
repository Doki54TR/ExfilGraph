# Faz 3: durum ve alternatif plan (23.12.2026)

## Sonuç

- **`v2` havuzunda tamamlanan koşu: 0/34.** İlk üç koşu 6 saatin 4,57 saatinde kesildi. Hiçbir `v2` başarı metriği yoktur.
- **Ölçülen yükün büyük kısmı simülasyondan değil, OneDrive'dan geliyor.** Aynı laboratuvar OneDrive dışına yazınca toplam CPU %7,8, proje klasörüne yazınca %33,9.
- **OneDrive yükü giderildi (bölüm 8).** Geçici dosyalar artık `/var/tmp/exfilgraph` altında; 10 dakikalık gerçek koşuda trafik akarken OneDrive yükü 0,00 çekirdek.
- **Öneri: Seçenek A'nın değiştirilmiş hali.** 34 koşu 2'şer saat, 2 paralel üretilir. Toplam ~34 saat, 5 geceye bölünür. 72 test olayı korunur.
- Bilgisayar hiç çalıştırılmayacaksa Seçenek C dürüst bir kapanıştır, ama ana hedef kanıtlanmamış kalır.

## 1. Temizlik ve durum

| Denetim | Sonuç |
|---|---|
| `lab.sh`, `havuz_uret.py`, istemci, sunucu, yakalayıcı | Çalışan yok; durdurulacak süreç çıkmadı |
| Laboratuvar ağ ad alanları (WSL) | 0 |
| `data/synthetic/havuz_v2/` | Boş: **0 `TAMAM`** |
| Bitmiş koşular | 22 `ozet.json` yerinde: 10 `v1`, 3 pilot, 9 deneme |
| `havuz_v2.log` | Yalnızca üç "başladı" satırı; `TAMAM` ya da `HATA` yok |

**Kesilme nedeni.** Windows günlüğünde 23.12 03:03:40'ta winlogon üzerinden başlatılan bir kapanma/uyku kaydı var (Kernel-Power 187 ve 42, "Application API"). Kayıtlar kullanıcı oturumundan yapılan kapatmayla uyumlu. Termal kapanma kaydı yok.

### Yarım koşular (573 MB, silinmedi)

| Koşu | Paket | Süre | Geri giden damga | En uzun sessizlik | Penceresi biten sızıntı |
|---|---|---|---|---|---|
| `v2_train_01` | 2.367.986 | 4,57 / 6 sa | 0 | 9,7 sn | TLS, QUIC |
| `v2_train_02` | 2.896.313 | 4,57 / 6 sa | 0 | 4,8 sn | TLS, QUIC |
| `v2_train_03` | 2.542.929 | 4,57 / 6 sa | 0 | 6,7 sn | TLS, QUIC |

- Yakalama gerçek ve okunabilir, ama **havuza alınamaz:** süre plandan sapıyor, `yakalama.txt` boş (düşen paket sayısı bilinmiyor) ve kesildiği anda açık olan oturumların etiketi yazılmamış. Üç DoH sızıntısının penceresi de bitmemişti.
- Üretici yarım koşuyu sürdürmez, baştan üretir. Klasör, içinde gerçek veri olduğu için silinmedi; karar sizin.

## 2. Faz 2 (`v1`) ve `v2` pilotu yan yana

Davranış farkı için aynı uzunluktaki (1 saat) iki pilot kullanıldı. Her birinde 3 sızıntı olayı var; sayılar **tasarımı** gösterir, model başarısını göstermez.

| Ölçüm | `v1` pilotu (`pilot_01`) | `v2` pilotu (`pilot_v2b_01`) |
|---|---|---|
| Paket / düşen | 664.467 / 0 | 728.673 / 0 |
| Pozitif / kenar (300 sn `pair`) | 14 / 854 | 13 / 934 |
| **Ortak DoH:** karışık / pozitif, `pair` | 4 / 4 | 5 / 5 |
| **Ortak DoH:** karışık / pozitif, `session` | **0 / 4** | **6 / 6** |
| Tünelin sorgu payı, `session` (medyan) | karışma yok | %15 |
| DoH oturum süresi medyanı, tünelli / meşru | 746 / 11 sn | 1.789 / 1.243 sn |
| **Jitter:** aralık CV'si, TLS / QUIC / DoH | 0,38 / 0,16 / 0,41 | **1,52 / 1,14 / 0,75** |
| **Zor negatif** akışı (senkron + cihaz bulutu) | 2 + 0 | **6 + 4** |
| Zor negatiflerin CV aralığı | 0,46-0,60 | 0,12-0,90 |
| Tek cihazın kullandığı hedef / hedef | 5 / 19 | 12 / 27 |

**Boşta kapanma düzeltmesi.** Oturum yaşının sızıntıyı ele verme gücü (AUC; 0,5 = ele vermez):

| Kaynak | 60-180 sn | 160-300 sn |
|---|---|---|
| Benzetim, 33 koşu | 0,769 | **0,503** |
| 1 saatlik pilot (6 pozitif dilim, zayıf kanıt) | 0,810 | **0,566** |

Dilim süresi ipucu sürüyor: benzetimde AUC 0,679.

**Başarı sonuçları**

| | `v1` testi (XGBoost `pair`) | `v2` |
|---|---|---|
| Recall | 132/132 kenar, 6/6 olay | **Ölçülmedi** |
| Olay recall'u, %95 alt sınır | %54 | **Ölçülmedi** |
| FPR | %0,041 (4 / 9.715) | **Ölçülmedi** |
| FPR, %95 üst sınır | %0,105 | **Ölçülmedi** |
| Yanlış alarm kaynağı | 4/4 `benign_kisisel_senkron` | **Ölçülmedi** |

`v1`'deki bütün yanlış alarmlar, `v2`'nin 2'den 6'ya çıkardığı sınıftan geldi. `v2`'de FPR'nin yükselmesi beklenir; ne kadar yükseleceği bilinmiyor.

## 3. Yük ölçümü

Üretimin yükü daha önce ölçülmemişti. Bugün `v2` senaryosuyla ~20 sn'lik pencerelerde ölçüldü (i5-1135G7, 4 çekirdek / 8 iş parçacığı). Ölçüm verisi silindi, havuza girmedi.

| Durum | Toplam CPU | OneDrive | WSL (laboratuvar) |
|---|---|---|---|
| Boşta | %5,9 | ~0 | - |
| 1 laboratuvar, OneDrive **dışına** yazıyor | **%7,8** | 0,00 çekirdek | 0,33 çekirdek |
| 1 laboratuvar, proje klasörüne yazıyor | **%33,9** | 1,68 çekirdek | 0,26 çekirdek |
| Aynısı, ayrı ölçüm | %34,9 | 1,60 çekirdek | 0,27 çekirdek |
| 3 laboratuvar başlatıldı, proje klasörü | %43,2 | 1,59 çekirdek | 0,56 çekirdek |

- **Olası açıklama:** 22.12'de geçici dosyalar `/var/tmp/exfilgraph`'tan proje klasörüne taşındı. Sürekli büyüyen PCAP'ler OneDrive'ı durmadan çalıştırıyor.
- **Paralelliği azaltmak tek başına yetmez:** OneDrive yükü 1 laboratuvarda da 3 laboratuvarda da ~1,6 çekirdek.
- **Sınırlar:** ölçümler kısa; dışarı/içeri karşılaştırması birer kez yapıldı. 3 laboratuvarlık pencerede ilk laboratuvarın istemcileri bitmek üzereydi, gerçek değer biraz daha yüksektir. **Sıcaklık ölçülemedi** (Windows'un verdiği değer hep 28 °C). OneDrive'ın 4,5 saat boyunca aynı yükü yarattığı doğrudan gözlenmedi.

## 4. Seçenekler

### Koşu süresi ve istatistiksel güç

Sızıntı penceresi koşu süresiyle orantılıdır; kısa koşuda da 3 olay vardır. Bu yüzden **olay düzeyindeki güç kısalmayla düşmez**, ama olaylar kısalır.

| 24 test koşusu | 1 saat | **2 saat** | 6 saat (eski plan) |
|---|---|---|---|
| Sızıntı olayı | 72 | **72** | 72 |
| Olay süresi, medyan | 18 dk | **36 dk** | 107 dk |
| Olay başına 300 sn'lik pencere | ~4 | **~7** | ~22 |
| Zararsız kenar (tahmin) | ~22.000 | **~41.000** | ~116.000 |
| %0,05 FPR'yi kanıtlamak için en çok yanlış alarm | 4 | **11** | 43 |
| 34 koşu, 1 paralel | 34 sa | 69 sa | 207 sa |
| 34 koşu, 2 paralel | 17 sa | **34 sa** | 104 sa |
| 34 koşu, 3 paralel | 12 sa | 24 sa | 73 sa |

- Olay recall'unun %95 alt sınırı: 72/72 için %95,0; 71/72 için %92,5; 24/24 için %85,8; 6/6 için %54,1.
- Kenar sayıları 1 saatlik pilot ile 6 saatlik `v1` koşularından tahmindir. Sınırlar kenarları bağımsız sayar, bu yüzden iyimserdir.
- 1 saatlik koşuda 12 pencerelik uzun geçmiş ancak koşu biterken dolar. 2 saat bu yüzden daha iyi bir alt sınırdır.

### Karşılaştırma

| | A: kısa koşular | B: üretimsiz stres testi | C: şimdi kapanış |
|---|---|---|---|
| Yük | 2 paralel, OneDrive dışında: laboratuvarlar ~0,6 çekirdek (tahmin) | Kısa süreli tam yük; süre ölçülmedi | Yok denecek kadar az |
| Süre | ~34 saat, 5 gece | Dakikalar (tahmin) | Yalnızca yazım |
| Yeni sızıntı olayı | **72** | 3 (pilot) | 0 |
| %95 recall kanıtlanabilir mi? | Evet, yalnızca 72/72 ile | Hayır; 3/3'ün alt sınırı %29 | Hayır; `v1`'de %54 |
| `v2`'de model sonucu | Var | Yalnızca kaba işaret | Yok |

- **B'nin sınırı:** `v2` benzetimi yalnızca DoH sorgu zamanlarını kurar; paket boyutu ve akış özniteliği üretmez. Modelin girdisini oluşturamaz, recall/FPR veremez. Yapılabilecek olan, `v1` ile eğitilen modeli `v2` pilotunda denemektir. Eğitilmiş model kaydedilmediği için yeniden eğitim gerekir.
- **C'nin sınırı:** rapor "`v1` nokta tahmini hedefte, istatistiksel kanıt yok; `v2` tasarlandı ve pilotlandı, model `v2`'de sınanmadı" demek zorunda. Testlerin geçmesi kodun doğruluğunu gösterir, tespit başarısını göstermez.

## 5. Önerilen plan

1. **Yapıldı:** geçici klasör OneDrive dışında (`havuz_uret.py`, `WORK`). Bitmiş koşu yine projeye, tek seferde kopyalanır.
2. **Yeni liste:** `configs/havuz_v2_2s.json`; aynı 34 koşu ve bölme, `sure_s: 7200`, yeni havuz adı. Süre değişikliği sonuç görülmeden, burada kayda geçirilmiştir.
3. **İlk gece sınama:** 2 koşu, 2 paralel (~2 saat). Fan ya da ısı yine rahatsız ederse durulur; 1 paralele inilir ya da C'ye geçilir.
4. **Kalan geceler:** gece başına 8 koşu, ~8 saat. Aynı komut kaldığı yerden sürer:

   ```powershell
   powershell -ExecutionPolicy Bypass -File sim\baslat.ps1 configs/havuz_v2_2s.json -Paralel 2 -EnCok 8
   ```

   Liste hazır; üretim başlatılmadı, kararınızı bekliyor. İlk gece için `-EnCok 2` kullanılır.
5. **Eğitim ve rapor:** `reports/faz3_raporu.md` şablonu doldurulur.

**Düzeltildi (23.12.2026):** `scripts/faz2_egit.py` çıktıyı sabit `reports/faz2` klasörüne yazıyordu; artık havuz adına göre ayırıyor (bkz. bölüm 7).

2 saatlik `v2` ile 6 saatlik `v1` sonuçları doğrudan karşılaştırılamaz; koşu uzunluğu da farklıdır.

## 6. Beklenen dosya yapısı

Bugün yalnızca üst klasör var; aşağıdakiler üretim ve değerlendirme sonunda oluşur.

```text
data/synthetic/<havuz>/                 34 klasör: v2_train_01-06, v2_val_01-04, v2_test_01-24
  v2_test_01/                           17 dosya
    senaryo.json                        tohumdan üretilen plan
    trafik.pcap.gz                      içeriksiz yakalama
    yakalama.txt                        yakalanan ve düşen paket
    etiket_h1.jsonl ... etiket_h12.jsonl
    akislar.parquet                     etiketli akış dilimleri
    ozet.json                           bütünlük + uyku_denetimi; koşu ancak bununla TAMAM sayılır
reports/faz3/<havuz>/                   Faz 2 ile aynı çıktı türleri
  sonuclar.json
  skorlar_{pair,session}.parquet
  aciklama_{xgb,gnn}_{pair,session}.csv
reports/faz3_raporu.md                  şablon hazır, metrikler bekliyor
```

## 7. Beklenen Dosyalar ve Yan İşler (23.12.2026)

Uzun koşu başlatılmadı. `v2` havuzu hâlâ 0/34.

| İş | Durum | Dosya |
|---|---|---|
| Beklenen dosya ağacı ve kurallar | Hazır | `reports/faz3_beklenen_cikti_semasi.md` |
| Sonuç iskeleti (değer içermez) | Hazır | `reports/faz3/sonuclar_beklenen_ornek.json` |
| Şema doğrulayıcı ve testleri | Hazır | `scripts/faz3_dogrula_semalar.py`, `tests/test_faz3_sema.py` |
| Çıktı izolasyonu | Hazır | `scripts/faz2_egit.py` |
| 2 saatlik liste | Taslak | `configs/havuz_v2_2s.json` |
| README güncellemesi | Hazır | `README.md` |
| Geçici klasörü OneDrive dışına alma | Yapıldı (bölüm 8) | `sim/havuz_uret.py` |

- **Çıktı izolasyonu:** `havuz_v1` yine `reports/faz2` altına, diğer havuzlar `reports/faz3/<havuz>/` altına yazar. `--cikti-dizini` ile değiştirilebilir. `reports/faz2` başka bir havuza ya da geliştirme denemesine kapalıdır; betik eğitimden önce durur.
- **Testler:** 134/134 geçti (133 eski, 1 yeni: geçici klasör proje ve Windows diski dışında).

## 8. Geçici klasör ve kısa yük denemesi (23.12.2026)

**Değişiklik:** `WORK` artık `/var/tmp/exfilgraph`. Eski `data/interim/uretim/` ve içindeki üç yarım koşu yerinde duruyor. Bütün havuz listeleri yeni kodla okundu; `v1` 10/10 `TAMAM`.

**Deneme:** `configs/duman_v2_2s.json`; `havuz_v2_2s` ile aynı senaryo ve hız, 10 dakika, 1 laboratuvar, ayrı tohum (1011). Eğitime ve teste girmez.

| Ölçüm | Sonuç | Sınır |
|---|---|---|
| Paket / düşen | 101.091 / 0 | düşen 0 |
| Geri giden damga | 0 | 0 |
| Duvar saati sapması | 0,004 sn | 15 sn |
| Plandan süre farkı | +2,9 sn | 15 sn |
| Uyku/uyanma kaydı | 0 | 0 |
| En uzun sessizlik | 3,16 sn | 60 sn |

| Aralık | Toplam CPU | OneDrive | WSL |
|---|---|---|---|
| Koşudan önce, 60 sn | %11,3 | 0,00 çekirdek | - |
| İlk 60 sn (kurulum) | %20,3 | 0,34 çekirdek | 0,50 çekirdek |
| Sonraki 9 dakika (dakikalık ortalamalar) | **%6,1-9,8** | **0,00 çekirdek** | 0,03-0,16 çekirdek |
| Bütün koşu, 632 sn | %9,5 | 0,03 çekirdek (toplam CPU'nun %0,4'ü) | 0,13 çekirdek |
| Koşudan sonra, 30 sn (kopyanın eşitlenmesi) | %26,5 | 0,71 çekirdek | 0,03 çekirdek |

- **Sonuç:** trafik akarken OneDrive yükü ortadan kalktı (bölüm 3'te 1,6-1,7 çekirdek). Yük artık yalnızca başta ve bitmiş koşu kopyalanınca kısa süre görülüyor. İlk dakikadaki 0,34 çekirdeğin nedeni ayrıca ölçülmedi.
- **Sınırlar:** tek ve kısa bir koşu. Tarayıcı açıktı (~0,3 çekirdek), toplam CPU onu da içerir. Paket hızı 1 saatlik pilotun yaklaşık %83'ü. **2 paralel ve 2 saatlik koşu ölçülmedi, sıcaklık ölçülemiyor.** Bunları ilk gece sınar.

## 9. Sayı denetimi ve kalan karar

Ham dosyalardan yeniden hesaplandı: `v1` havuz tablosu (10 `ozet.json`), Faz 2'nin ana sonuçları (`sonuclar.json`), bölüm 4'teki güç sınırları ve şemadaki dosya sayıları. **Sonuçlarda fark yok.** Düzeltilen iki ifade Faz 2 raporundaydı; ikisi de belgelerin geri kalanından farklı olarak tek yanlı sınır kullanıyordu:

| İfade | İki yanlı %95 sınırla |
|---|---|
| FPR hedefini kanıtlamak için "en çok 1 yanlış alarm" | **0** olmalı; 1 yanlış alarmın üst sınırı %0,057 |
| "60 olay" recall hedefini sınamaya yeter | 60/60'ın alt sınırı %94,0; **72/72** gerekir |

**Karar: tam `v2` üretimi mi, kapanış mı?** Öneri: üretim, ilk gece 2 koşuluk sınamayla. `v2`'de henüz hiç model sonucu yok; bunu yalnızca üretim verir.

**Üretim, %95 recall kanıtını garanti etmez.** Tek kaçırma yeter; olaylar bağımsız sayılırsa 72/72 olasılığı, gerçek recall %99 ise %48, %98 ise %23'tür. FPR hedefi de zor negatifler yüzünden tutmayabilir. Üretimin kesin getirisi, daha dar sınırlı gerçek bir `v2` ölçümüdür. Bu ~34 saate değmiyorsa C ile kapanış dürüst bir seçenektir.
