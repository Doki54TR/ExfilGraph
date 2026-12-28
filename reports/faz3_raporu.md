# Faz 3 raporu (25.12.2026)

> **Durum: TAMAM.** `havuz_v2_2s` havuzunda 34/34 koşu tamamlandı. Sayılar `ozet.json`, `akislar.parquet` ve `reports/faz3/havuz_v2_2s/` dosyalarındandır. Önceki plan: [`faz3_durum_ve_alternatif_plan.md`](faz3_durum_ve_alternatif_plan.md)

## Sonuç

- Seçilen model (yalnızca `val` ile): **XGBoost `session`** (`val` kenar recall'u 0,75, AP 0,96)
- Hedef (FPR ≤ %0,05 ve recall ≥ %95), nokta tahmin: **kenar düzeyinde tutmadı** (recall %73,8, FPR %0,032); olay düzeyinde tutuyor (71/72 = %98,6)
- Hedef, %95 güven sınırıyla: **kanıtlanmadı.** Olay recall'unun alt sınırı %92,5, FPR'nin üst sınırı %0,051
- GNN taban çizgiyi geçti mi: **hayır.** `pair` test AP: GNN 0,57, MLP 0,75, XGBoost 0,94; olay 17, 31 ve 69 / 72

## 1. Havuz

Liste dosyası: `configs/havuz_v2_2s.json`. Koşu süresi: 2 saat (7.200 sn).

| Bölme | Plan | Tamam | Reddedilen | Düşen paket | Uyku kaydı | Pozitif / kenar (300 sn `pair`) |
|---|---|---|---|---|---|---|
| `train` | 6 (biri sızıntısız) | 6 | 0 | 0 | 0 | 128 / 10.360 |
| `val` | 4 | 4 | 0 | 0 | 0 | 95 / 7.268 |
| `test` | 24 | 24 | 0 | 0 | 0 | 577 / 42.352 |

Eksik ya da reddedilen koşular ve nedenleri: yok.

Toplu denetim 34 koşunun tamamında geçti: geri giden damga 0, duvar saati sapması -1,823 ile +0,009 sn, süre sapması -11,0 ile +3,3 sn arasında (sınır ±15 sn). PCAP'lerin SHA-256 özetleri yeniden hesaplandı, hepsi kayıtla aynı. Toplam 43.854.766 paket, 679 MiB (sıkıştırılmış).

## 2. Senaryo denetimi

| Ölçüm | `v2` pilotu (gerçek, 1 koşu) | `v2` havuzu |
|---|---|---|
| Karışık / pozitif DoH kenarı, `session` | 6 / 6 | 305 / 312 |
| Tünelin sorgu payı, `session` (medyan) | %15 | %25 |
| Oturum yaşı AUC | 0,566 | 0,533 |
| Dilim süresi AUC | 0,560 | 0,690 |
| Aralık CV'si, TLS / QUIC / DoH | 1,52 / 1,14 / 0,75 | 1,10 / 0,99 / 1,06 (33'er olayın medyanı) |

**Kalan ipucu:** dilim süresi AUC'si 0,690. Tünel sorgusu taşıyan DoH dilimleri daha uzun, yani dilim süresi sızıntıyı kısmen ele veriyor. Oturum yaşı ipucu havuzda da giderilmiş (0,533). DoH sonuçları bu yüzden bir miktar iyimser olabilir. AUC'ler bütün koşuların DoH dilimleri birleştirilerek hesaplandı (312 pozitif dilim).

Ortak DoH seyrelmesi `mixing.py` ile ölçülür; `alt_edges.dilution` `v2`'de kullanılmaz. `sizinti_sorgu` ve `zararsiz_sorgu` etikettir, öznitelik yapılmaz.

## 3. Test sonuçları (eşik `val`den, %0,05 bütçe)

| Model | Precision | Kenar recall'u [%95 GA] | FPR [%95 üst] | YA/cihaz-gün | Olay (x / 72) | Olay recall'u %95 alt sınır |
|---|---|---|---|---|---|---|
| XGBoost `pair` | 0,976 | 0,629 [0,588–0,669] | %0,022 [%0,041] | 0,38 | 69 / 72 | %88,3 |
| XGBoost `session` | 0,961 | 0,738 [0,701–0,773] | %0,032 [%0,051] | 0,75 | 71 / 72 | %92,5 |
| Lojistik `pair` | 0,407 | 0,019 [0,010–0,034] | %0,038 [%0,062] | 0,67 | 11 / 72 | %7,9 |
| MLP `pair` | 0,957 | 0,310 [0,273–0,350] | %0,019 [%0,038] | 0,33 | 31 / 72 | %31,4 |
| GNN `pair` | 0,791 | 0,118 [0,093–0,147] | %0,043 [%0,068] | 0,75 | 17 / 72 | %14,4 |
| GNN `session` | 0,851 | 0,132 [0,106–0,161] | %0,025 [%0,042] | 0,58 | 28 / 72 | %27,6 |

`session` satırları kendi biriminde (oturum kenarı) ölçülür. Ortak çift biriminde ve aynı bütçede: XGBoost `session` recall 0,747, FPR %0,041 [üst %0,065], 71/72 olay; GNN `session` recall 0,114, FPR %0,019, 21/72 olay.

**§4 kurallarına göre yorum:**

- **Olay:** 71/72 nokta tahminidir. "≥ %95 kanıtlandı" denemez.
- **FPR:** nokta değeri hedefin altında, üst sınırı biraz üstünde (%0,051). Hedef nokta tahminde tutuyor, kanıtlanmadı. XGBoost `pair`in üst sınırı %0,041, ama o model 3 olay kaçırıyor ve `val` ile seçilmedi.
- **GNN:** katkısı gösterilemedi, `v1` sonucu yinelendi. Tohumlar arası test recall'u `pair`de 0,08–0,24. Zaman belleği çıkarılınca (`gnn_grusuz/pair`) AP 0,68'e çıkıyor.
- **Ablasyon notu:** süresiz XGBoost `session` 72/72 olay yakaladı, ama FPR üst sınırı %0,066. Aday modeller arasında değildi; `test`e bakarak seçilemez.

### Kaçan olay ve kaçan kenarlar (XGBoost `session`)

- **Kaçan tek olay `v2_test_01/exfil_quic`:** 5 pencere, toplam 38 giden paket ve 26,7 KB. En yüksek skoru 2,03, eşik 2,28. Alarm üretmediği için `aciklama_*.csv` içinde yok; bilgi `skorlar_session.parquet` ve `akislar.parquet` dosyalarından. Olay kısa ve az trafikli; sınıra yaklaşıyor ama geçemiyor.
- **İlk pencere:** TLS ve QUIC olaylarının ilk penceresinde yakalama 0/48. Model çok pencereli geçmişe dayanıyor. DoH'ta aynı oran 21/26.
- **Az gönderimli pencereler:** kaçan kenarlarda medyan gönderim TLS'de 3, QUIC'te 2; yakalananlarda 8 ve 6.
- **Eşik bütçesi:** AP 0,94, yani sıralama iyi. Recall'u sınırlayan %0,05'lik bütçe: `val`de XGBoost `pair` recall'u bu bütçede 0,589, %0,5'te 0,926, %1'de 0,989.

### Türe göre yakalama (seçilen model)

| Tür | Kenar | Olay (x / 24) | İlk alarm (pencere) |
|---|---|---|---|
| TLS | 131 / 200 (%65,5) | 24 / 24 | medyan 1, en geç 4 |
| QUIC | 125 / 182 (%68,7) | 23 / 24 | medyan 1, en geç 4 |
| DoH | 192 / 225 (%85,3) | 24 / 24 | medyan 0, en geç 2 |

İlk alarm, olayın ilk penceresinden sonra geçen 5 dakikalık pencere sayısıdır (0: ilk pencere).

### Yanlış alarmların kaynağı

| Sınıf | `v1` testi (gerçek) | `v2` testi |
|---|---|---|
| `benign_kisisel_senkron` | 4 | 7 |
| `benign_cihaz_bulutu` | `v1`'de yok | 11 |
| Diğer | 0 | 0 |

`v1` sütunu XGBoost `pair`, `v2` sütunu XGBoost `session` içindir. 18 yanlış alarm 15 ayrı cihaz–hedef çiftinden geliyor, tek bir hedefte toplanmıyor.

## 4. Yorumlama kuralları (sonuç görülmeden yazıldı)

| Gözlem | Yazılacak yorum |
|---|---|
| 72/72 olay | Olay recall'u ≥ %95, bu simülasyon için %95 güvenle gösterildi (alt sınır %95,0) |
| 71/72 ya da daha az | Nokta tahmini verilir, "≥ %95 kanıtlandı" denmez (71/72'nin alt sınırı %92,5) |
| FPR'nin %95 üst sınırı ≤ %0,05 | FPR hedefi bu simülasyon için gösterildi |
| FPR'nin nokta değeri ≤ %0,05, üst sınırı > %0,05 | Hedef nokta tahminde tutuyor, kanıtlanmadı |
| FPR'nin nokta değeri > %0,05 | Hedef tutmadı; hangi zor negatiften geldiği yazılır, eşik `test` üzerinde yeniden seçilmez |
| GNN, XGBoost ve MLP'yi `val` ve `test`te geçmiyor | GNN'in katkısı gösterilemedi; `v1` sonucu yinelendi |
| 72 olayın tamamı üretilemedi | Gerçek olay sayısı ve ona ait alt sınır yazılır |

## 5. Açıklanabilirlik

- XGBoost `session` ortalama |SHAP| sıralaması: `long_periodicity` 2,13, `size_up_std` 2,01, `size_down_std` 0,69, `ch_doh` 0,40, `uplink_ratio` 0,39. XGBoost `pair`: `size_up_std` 2,40, `long_n_bursts` 1,39, `size_down_std` 0,90, `size_down_mean` 0,60, `uplink_ratio` 0,55 (`v1`: `dst_bytes_up`, `iat_std`, `size_down_mean`, `long_n_bursts`, `size_up_std`, `in_degree`)
- `v1`'de ikinci sırada olan `iat_std`, düzensiz sızıntıda önemini koruyor mu: **hayır.** Öznitelik hâlâ seçili, ama iki düzeyde de ilk 12'de yok (`v1` `pair`: 2,20). Düzensiz aralık bu ipucunu zayıflattı; modeller paket boyutu değişkenliğine ve uzun geçmişe kaydı
- Yanlış alarm gerekçeleri (`aciklama_xgb_session.csv`): 18 alarmın hepsinde ilk üç katkı aynı: `size_up_std` (562–673), düşük `long_periodicity` (0–0,33) ve `size_down_std` (35–57). Doğru alarmlarda da ilk ikisi hep ilk üçte. Kök neden: az trafikli, düzensiz aralıklı ve değişken boyutlu zararsız gönderim sızıntıyla aynı kalıbı veriyor. Skorlar eşiğe yakın (2,30–2,88, eşik 2,28).
- `long_periodicity` seçim adımında riskli olarak işaretlendi (`secim > session > risky_masks`: -0,133); seçilen modelin en önemli özniteliği olduğu için dikkatle yorumlanmalı.

## 6. Sınırlar

- Trafik ve zor negatifler bizim seçimimizdir; sonuçlar gerçek ağ için kanıt değildir.
- Kenarlar bağımsız olmadığından kenar düzeyindeki güven aralıkları iyimserdir.
- Koşu süresi 6 saatten farklıysa `v1` ile doğrudan başarı karşılaştırması yapılmaz.
- `v2_train_03` ve `v2_train_04` koşularında yakalama saati Windows saatinden 1,8 sn saptı; sınır içinde, uyku kaydı yok.
- Paket boyutu dağılımları simülasyonun seçimidir. `size_up_std` iki düzeyde de ilk iki sırada olduğundan sonuçlar bu seçime duyarlıdır.
- Model ve eşik 4 `val` koşusuyla seçildi; bütçe `val`de `pair` için 3, `session` için 4 yanlış alarma karşılık geliyor, eşik bu yüzden gürültülüdür.
