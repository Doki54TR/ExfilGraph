# Faz 2 raporu (22.12.2026)

## Sonuç

**Havuz 10/10 tamamlandı. Nihai değerlendirme 6 train, 2 val ve 2 test koşusuyla yapıldı.**

- **Seçilen model:** yalnızca `val` ile seçilen XGBoost `pair`. Testte 132 sızıntı kenarının hepsini yakaladı: recall 1,00, FPR %0,041, cihaz başına günde 0,67 yanlış alarm, 6/6 olay.
- **Hedef:** %0,05 FPR ve ≥ %95 recall hedefi **nokta tahminde tutuyor, istatistiksel olarak kanıtlanmadı.** FPR'nin %95 üst sınırı %0,105. Olay düzeyinde 6/6 sonucunun alt sınırı yaklaşık %54.
- **GNN:** Zamansal GNN (`pair`) testte de hedefi tutuyor: recall 1,00, FPR %0,021. Ama aynı girdiyi gören MLP ve XGBoost'u anlamlı biçimde geçmiyor. **Graf mesajlaşmasının katkısı gösterilemedi.**
- **Düzeyler:** `session` düzeyi DoH seyrelmesini tümüyle gideriyor. Ancak bu havuzda `pair` düzeyi de DoH'u yakaladığı için aynı birimde ve aynı bütçede daha iyi değil.

Bu sonuçlar yalnızca bu simülasyon için geçerlidir. Gerçek ağ için kanıt değildir.

| Adım | Durum |
|---|---|
| 1. Havuz | **10/10.** Bütün koşularda düşen paket 0, geri giden damga 0 |
| 2. Öznitelik analizi | 6 `train` koşusuyla yapıldı |
| 3. `pair` / `session`, pencere | Aynı bölmede ölçüldü |
| 4. Taban çizgi ve GNN | Eğitildi (GNN için 5 tohum) |
| 5. Eşik, %0,05 FPR, XAI | Yapıldı |

Testler: **81/81 geçti**, dört bağımsız parçada aynı anda çalıştırıldı. `flows.py`, `graph.py`, `labels.py`, `verify.py` ve `sim/` değiştirilmedi.

## 1. Havuz

| Koşu | Bölme | Paket | Düşen | Geri giden damga | En uzun sessizlik | Ölçülen süre | Pozitif / kenar (300 sn `pair`) | Seyrelen DoH kenarı |
|---|---|---|---|---|---|---|---|---|
| `kosu_01` | train | 4.419.480 | 0 | 0 | 6,8 sn | 21.595,7 sn | 65 / 5.286 | 29 |
| `kosu_02` | train | 4.072.823 | 0 | 0 | 6,5 sn | 21.601,8 sn | 61 / 5.074 | 23 |
| `kosu_03` | train | 4.311.126 | 0 | 0 | 10,0 sn | 21.598,3 sn | 60 / 5.117 | 17 |
| `kosu_04` | train | 4.316.788 | 0 | 0 | 10,5 sn | 21.602,1 sn | 80 / 5.169 | 22 |
| `kosu_05` | train | 3.578.365 | 0 | 0 | 7,5 sn | 21.598,6 sn | 76 / 4.921 | 28 |
| `kosu_06` | train (sızıntısız) | 3.080.611 | 0 | 0 | 16,1 sn | 21.599,7 sn | 0 / 4.813 | 0 |
| `kosu_07` | val | 4.091.185 | 0 | 0 | 9,3 sn | 21.599,8 sn | 64 / 5.075 | 21 |
| `kosu_08` | val | 3.159.411 | 0 | 0 | 6,1 sn | 21.599,4 sn | 67 / 4.822 | 21 |
| `kosu_09` | test | 3.292.254 | 0 | 0 | 8,2 sn | 21.599,4 sn | 63 / 4.881 | 18 |
| `kosu_10` | test | 3.551.969 | 0 | 0 | 8,5 sn | 21.598,6 sn | 69 / 4.966 | 24 |

Toplam: train 30.380 kenar, 342 pozitif; val 9.897 / 131; test 9.847 / 132. Oturum bütünlüğü `verify.py` içinde denetlenir; tek bir uyuşmayan oturum bile koşuyu havuz dışında bırakır.

**Uyku olayı ve yeniden üretim.** Kapak kapalıyken başlayan ilk deneme, 21.12 18:18–18:20 arasında modern beklemeye girdi (Kernel-Power 506/507). Sanal makine saatiyle birlikte dondu. Bu yüzden PCAP'te boşluk görünmedi, ama yakalama saati duvar saatinin yaklaşık 78 sn gerisindeydi. **`verify.py` bu tür donmayı yakalayamaz.** O üç yarım koşu silindi ve baştan üretildi. Yeni üretim 21.12 18:23:56'da başladı, 22.12 12:30:20'de bitti. Bu aralıkta uyku ya da uyanma kaydı yok. Yakalama saati Windows saatinden 30 sn'de 2 ms saptı. Her koşunun süresi 6 saatten en çok 2,1 sn sapıyor.

## 2. Öznitelik analizi (yalnızca `train`, 6 koşu)

Ham çıktı: `reports/faz2_on_hazirlik/havuz_v1_{pair,session}_300s.{csv,json}`. Seçim kodu: `src/exfilgraph/dataset.py`. Ölçekleyici ve seçim yalnızca `train` ile fit edilir; başka bölme gelirse `LeakageError` verilir.

**Sabit:** `ch_other` (iki düzeyde), `n_sessions` (oturum düzeyinde, tanım gereği 1).

**Maske riski.** Sınıflar arası eksik oranı farkı 10 puanı geçerse maske modele verilmez:

| Düzey | Özellik | Sızıntıda boş | Diğerinde boş | Karar |
|---|---|---|---|---|
| session | `long_trend` | %24,0 | %90,3 | Özellik çıkarıldı (zaten yalnızca `pair`) |
| session | `long_periodicity` | %4,1 | %19,8 | Değer kaldı, maske çıkarıldı |
| pair | `periodicity` | %19,9 | %16,1 | Fark 3,8 puan: maske kaldı (3 koşuda 10 puandı) |

**Budama (|Spearman| ≥ 0,9):**

| Çift | pair ρ | session ρ | Kalan |
|---|---|---|---|
| `bytes_up` / `rate_up` | 1,00 | 1,00 | `bytes_up` |
| `bytes_up` / `pkts_up`, `pkts_down` | 0,98 / 0,94 | 0,94 / 0,92 | `bytes_up` |
| `iat_mean` / `iat_std` | 0,99 | 0,99 | `iat_std` |
| `uplink_ratio` / `size_up_mean` | 0,95 | 0,92 | `uplink_ratio` |
| `uplink_ratio` / `dst_uplink_ratio` | 0,92 | eşik altı | pair: `uplink_ratio`; session: ikisi |
| `edge_age` / `dst_age` | 1,00 | eşik altı | pair: `edge_age`; session: ikisi |
| `in_degree` / `top_host_share` | −0,90 | eşik altı | pair: `in_degree`; session: ikisi |
| `session_dur_mean` / `active_span` | eşik altı | 1,00 | pair: ikisi; session: `session_dur_mean` |
| `edge_age` / `hist_presence`, `hist_bytes_up`, `is_new_edge` | eşik altı | ≥ 0,996 | pair: hepsi; session: `edge_age` |
| `periodicity` / `long_periodicity` | eşik altı | 0,99 | pair: ikisi; session: `long_periodicity` |

Sonuç: `pair` 34, `session` 30 özellik. `in_degree` / `top_host_share` çifti yeni; 3 koşuda eşiğin altındaydı.

**Uzun geçmiş (`history.py`).**

- `long_trend` yalnızca `pair` düzeyinde kullanılıyor.
- `long_interval` ve `long_periodicity` için tek başına alarm kuralı yok; yalnızca çok değişkenli modele giriyorlar. Tek başına ayırma gücü türe göre ters yönlü:

| Özellik (pair, tek başına AUC) | TLS | QUIC | DoH |
|---|---|---|---|
| `long_interval` | 0,93 | 0,89 | 0,29 |
| `long_periodicity` | 0,82 | 0,82 | 0,40 |

- Oturum düzeyinde `long_interval` üç türde de güçlü (0,90–0,96). `long_periodicity` ise sızıntıda daha düşük (0,24–0,41), çünkü telemetri sızıntıdan daha periyodik.
- **Etkisi (XGBoost `pair`, test):** uzun geçmişsiz sürüm DoH'ta 42 kenarın 36'sını yakaladı, tam sürüm 42'sini. Recall 0,955'ten 1,00'e çıktı. Ama uzun geçmişsiz sürümün FPR'si daha düşük (%0,010'a karşı %0,041).

## 3. `pair`, `session` ve pencere kıyası

**Seyrelme ve maliyet** (6 train koşusu, 300 sn):

| Ölçü | `pair` | `session` |
|---|---|---|
| Kenar | 30.380 | 53.680 (**1,77 kat**) |
| Pozitif | 342 | 367 |
| Meşru DoH ile karışık pozitif | 119 (**%35**) | **0** |
| GNN eğitim turu (6 koşu, tek çekirdek) | 0,32 sn | 0,47 sn (1,5 kat) |
| GNN çıkarımı, pencere başına | 0,20 ms | 0,18 ms |

İki düzeyin öznitelik analizi aynı anda çalıştı (her biri 3 süreç) ve birlikte 454 sn sürdü; düzey başına ayrı süre ölçülmedi. Model süresindeki fark önemsiz. Bütün düzey/pencere tablolarının çıkarımı 768 sn sürdü (10 koşu, 6 süreç).

**Başarı, aynı birim (cihaz-hedef çifti) ve aynı %0,05 bütçeyle** (eşik `val`den, sonuç `test`):

| Model | `pair` R / FPR / YA | `session` R / FPR / YA | DoH (`pair` / `session`) |
|---|---|---|---|
| XGBoost | **1,00 / %0,041 / 0,67** | 1,00 / %0,072 / 1,17 | 42/42 / 42/42 |
| XGBoost, 3 pencerelik geçmiş | 0,985 / %0,041 / 0,67 | 1,00 / %0,031 / 0,50 | 40/42 / 42/42 |
| Lojistik | 0,92 / %0,000 / 0,00 | 0,89 / %0,021 / 0,33 | 37/42 / 40/42 |
| GNN | 1,00 / %0,021 / 0,33 | 0,82 / %0,051 / 0,83 | 42/42 / **19/42** |
| MLP | 1,00 / %0,031 / 0,50 | 1,00 / %0,072 / 1,17 | 42/42 / 42/42 |

R: recall, YA: cihaz başına günlük yanlış alarm.

- `session` düzeyinde yanlış alarmlar artıyor, çünkü bir çiftin birden çok oturumundan biri yeterli. Recall `pair` düzeyinde de tam olduğu için kazanılacak bir şey kalmıyor.
- DoH seyrelmesine rağmen `pair` düzeyinin DoH'u yakalaması şu ayırıcılardan geliyor: `iat_std`, `long_n_bursts`, `ch_doh`, `in_degree` (bkz. §5).
- `session` GNN, `kosu_10` DoH olayında 31 kenarın yalnızca 6'sını yakaladı.

**Pencere.** 3600 sn `pair`: recall 0,69, 6 olaydan biri hiç yakalanmadı. 3600 sn `session` (çift biriminde): 16/16 ve 0 yanlış alarm, ama yalnızca 16 pozitif kenar ve FPR üst sınırı %0,31. 300 sn ana pencere olarak kaldı.

**Senaryo sınırı.** Oturum düzeyinin seyrelmeyi gidermesi, simülasyonda her tünelin kendi bağlantısını açmasına dayanır. Zararlı yazılım sistemin ya da tarayıcının ortak DoH bağlantısını kullanırsa sızıntı ve meşru sorgular aynı oturuma düşer; oturum düzeyi de `pair` kadar seyrelir. Bu durum havuzda yok, ölçülmedi. `session` sonuçları yalnızca "tünel ayrı bağlantı açıyor" varsayımında geçerlidir.

## 4. Modeller

- **Taban çizgiler:** lojistik regresyon (C ∈ {0,01; 0,1; 1}) ve XGBoost (derinlik ∈ {3, 5}, `min_child_weight` ∈ {1, 5}, erken durdurma).
- **GNN:** pencere içinde iki yönlü GATv2, pencereler arasında düğüm başına nedensel GRU. Karşılaştırma için GRU'suz, grafsız ve ikisi de olmayan (MLP) sürümleri de eğitildi. GNN sürümleri 5 tohumla eğitildi, skorların ortalaması alındı.
- **Kural:** ölçekleme ve özellik seçimi `train`; erken durdurma, model ve eşik seçimi `val`; `test` yalnızca ölçülür.
- **Sınırlama:** XGBoost'un erken durdurması ve eşiği aynı `val` üzerinde seçiliyor; `val` sonuçları bu yüzden biraz iyimserdir.
- Ham çıktı: `reports/faz2/sonuclar.json`, `skorlar_{pair,session}.parquet`, `aciklama_*.csv`. Komut: `scripts/faz2_egit.py configs/havuz.json`. 6 süreçte 1.374 sn sürdü.

## 5. Eşik, %0,05 hedefi ve açıklama

### Ana modeller (300 sn, kendi birimlerinde, eşik `val` üzerinde %0,05 bütçeyle)

| Model | Bölme | Precision | Recall [%95 GA] | F1 | AUC | FPR [%95 üst] | YA/cihaz-gün | Olay |
|---|---|---|---|---|---|---|---|---|
| **XGBoost `pair`** (val ile seçildi) | val | 0,970 | 0,992 [0,96–1,00] | 0,981 | 0,9999 | %0,041 [%0,105] | 0,67 | 6/6 |
|  | **test** | **0,971** | **1,000 [0,97–1,00]** | **0,985** | **1,0000** | **%0,041 [%0,105]** | **0,67** | **6/6** |
| XGBoost `session` | val | 0,972 | 0,972 | 0,972 | 0,9998 | %0,023 | 0,67 | 6/6 |
|  | test | 0,953 | 1,000 | 0,976 | 1,0000 | %0,041 | 1,17 | 6/6 |
| Lojistik `pair` | test | 1,000 | 0,924 | 0,961 | 1,0000 | %0,000 | 0,00 | 6/6 |
| Lojistik `session` | test | 0,963 | 0,929 | 0,946 | 0,9999 | %0,029 | 0,83 | 6/6 |
| GNN `pair` | val | 0,969 | 0,969 | 0,969 | 0,9975 | %0,041 | 0,67 | 6/6 |
|  | test | 0,985 | 1,000 | 0,992 | 1,0000 | %0,021 [%0,074] | 0,33 | 6/6 |
| GNN `session` | test | 0,859 | 0,823 | 0,841 | 0,9995 | %0,110 | 3,17 | 6/6 |
| MLP `pair` | test | 0,978 | 1,000 | 0,989 | 1,0000 | %0,031 | 0,50 | 6/6 |
| MLP `session` | test | 0,892 | 0,993 | 0,940 | 1,0000 | %0,099 | 2,83 | 6/6 |

`session` satırlarının FPR'si oturum birimindedir; düzey kıyası için §3'teki tablo kullanılmalıdır.

**Hedefe ulaşıldı mı?**

- **Nokta tahminde evet:** XGBoost `pair` testte FPR %0,041 ≤ %0,05 ve recall 1,00 ≥ %95.
- **İstatistiksel olarak hayır:** 9.715 zararsız kenarda 4 yanlış alarm çıktı. FPR'nin %95 üst sınırı %0,105, hedefin iki katı. Kenarlar bağımsız olmadığı için gerçek belirsizlik daha da büyük.
- Olay düzeyinde 6/6 yakalama, Clopper–Pearson ile alt sınır olarak yaklaşık %54 verir. Kenar düzeyindeki [0,97–1,00] aralığı, aynı olayın pencereleri birbirine bağlı olduğu için iyimserdir.
- **Takılan sınıf:** hedefi yalnızca yanlış alarm tarafı zorluyor. Bütün yanlış alarmlar `benign_kisisel_senkron`, yani tasarlanmış zor negatif (4/4). Bu sınıf tek cihazın kullandığı az trafikli bir hedefe, sızıntı gibi gönderiyor.
- **Sızıntı türleri:** ana modelde TLS 44/44, QUIC 46/46, DoH 42/42 yakalandı; ilk alarm olayın ilk penceresinde geldi. Diğer modellerde en çok DoH kaçıyor: lojistik `pair` 37/42, GNN `session` 19/42.

**Eşik taraması (`val`, XGBoost `pair`):**

| FPR bütçesi | %0,01 | %0,025 | %0,05 | %0,1 | %1 |
|---|---|---|---|---|---|
| Recall | 0,779 | 0,977 | 0,992 | 0,992 | 0,992 |
| Yanlış alarm | 0 | 2 | 4 | 9 | 97 |

Tam tarama `sonuclar.json` içinde `esik_taramasi_val` altında.

**GNN tezi.** `pair` düzeyinde GNN'in test sonucu en iyiler arasında, ama:

- `val` üzerinde MLP (0,992) ve XGBoost (0,992) GNN'den (0,969) iyi.
- Tohumlar arası fark büyük: test recall 0,83–1,00, FPR %0,01–%0,12.
- IG açıklamalarında komşu kenarların logite katkısı medyan 0,17; kenarın kendisininki 4,2.

Bu veride graf yapısı ve zaman belleği, kenarın kendi özelliklerine anlamlı bir şey eklemiyor. Projenin "GNN gerekli" iddiası bu havuzla **desteklenmedi**.

**Süre özellikleri.** Süresiz XGBoost `pair` testte recall 1,00 ve FPR %0,031 aldı. Model yalnızca senaryodan gelen oturum süresine dayanmıyor.

### Açıklanabilirlik

XGBoost için TreeSHAP kullanıldı (log-odds, tam). GNN için Integrated Gradients ile özellik katkısı ve etkili komşu/geçmiş kenarlar çıkarıldı.

**Çıktılar** (`reports/faz2/`):

| Dosya | İçerik |
|---|---|
| `aciklama_xgb_pair.csv`, `aciklama_xgb_session.csv` | Bütün test alarmları, her biri için en büyük 5 katkı |
| `aciklama_gnn_pair.csv`, `aciklama_gnn_session.csv` | Koşu başına en çok 12 alarm |

**Ortalama |SHAP|, XGBoost `pair`:**

| Özellik | Ortalama \|SHAP\| |
|---|---|
| `dst_bytes_up` | 2,84 |
| `iat_std` | 2,20 |
| `size_down_mean` | 1,19 |
| `long_n_bursts` | 1,16 |
| `size_up_std` | 1,09 |
| `in_degree` | 0,91 |

Oturum düzeyinde `long_interval` (2,18) başa geçiyor.

**Örnek gerekçeler** (`kosu_09`):

- *TLS sızıntısı:* `dst_bytes_up` = 11,9 KB (+3,13), `iat_std` = 20,2 (+1,62), `size_up_std` = 615 (+1,51).
- *DoH sızıntısı (meşru DoH ile karışık):* `iat_std` = 4,98 (+3,46), `in_degree` = 7 (+0,97), `session_dur_mean` = 78,8 sn (+0,96).
- *Yanlış alarm, `benign_kisisel_senkron`:* `iat_std` = 9,3 (+1,90), `dst_bytes_up` = 14,9 KB (+1,43), `in_degree` = 1 (+0,95). Sızıntıyla aynı kalıp.

**Sınırlar:**

- GNN açıklaması 5 tohumluk ortalamaya değil ilk tohuma aittir.
- IG tamlık hatası `pair`de en çok 0,29 logit. `session`de medyan 0,15, ama en kötü örnekte 8,1 logit; o satırların gerekçesi güvenilir değildir.

**Uyarı:** Sızıntıyı belirleyen özelliklerin çoğu senaryo ayarlarımızdan gelir: tek cihazın kullandığı az trafikli hedef, sabite yakın gönderim aralığı. Yüksek puan gerçek ağ için kanıt sayılmaz.

## Test belirsizliği

- Testte 6 sızıntı olayı var (2 koşu × 3 tür). 6/6 yakalandı; olay düzeyinde recall'un %95 alt sınırı yaklaşık %54. "≥ %95 recall" bu testle kanıtlanamaz.
- 9.715 zararsız `pair` kenarında 4 yanlış alarm çıktı. %0,05'in altında olduğunu, bu rapordaki iki yanlı %95 sınırla söylemek için 0 olmalıydı (1 yanlış alarmın üst sınırı %0,057). *Düzeltme, 23.12.2026: önceki "en çok 1" tek yanlı sınıra göreydi.*
- Aynı olayın ve aynı zararsız hedefin pencereleri bağımsız değil; verilen bütün güven aralıkları iyimserdir.
- Model ve eşik tek bir `val` çiftinden (2 koşu, 131 pozitif) seçildi. `val` ile `test` sıralaması bazı modellerde farklı (GNN `pair`, grafsız GNN); küçük örnekte model seçimi gürültülü.

## Açık riskler

1. Test kümesi hedefi doğrulamaya yetmiyor (yukarıda).
2. Ortak DoH bağlantısı senaryosu yok; `session` sonuçları bu varsayıma bağlı.
3. Simülasyon izleri (az trafikli tekil hedef, düzenli aralık) modeli kolaylaştırıyor olabilir. Neredeyse bütün modellerde AUC 0,999'un üstünde.
4. Yanlış alarmların hepsi tek bir zararsız sınıftan geliyor; gerçek ağda bu türden çok daha fazla hedef olur.
5. **Uyku denetimi:** `verify.py` sanal makinenin uyurken saatiyle birlikte donmasını yakalamıyor. Yeni koşularda ayrıca Kernel-Power kaydı ve duvar saati denetlenmeli.

## Faz 3 önerisi

1. **Test gücü:** en az 20 yeni tohumlu test koşusu (60 olay, yaklaşık 100.000 zararsız kenar). Ancak o zaman %0,05 FPR ve %95 recall güvenle sınanabilir. *Düzeltme, 23.12.2026: iki yanlı sınırla 60/60 yetmez (%94,0); 72 olay gerekir, Faz 3 planı buna göre 24 test koşusudur.*
2. **Senaryo:**
   - Ortak DoH bağlantısı kullanan tünel.
   - Daha çok tekil, uzun oturumlu zararsız hedef (kişisel senkron benzeri).
   - Aralığı rastgeleleştirilmiş sızıntı.
3. **GNN:** taban çizgiyi bu zor senaryolarda geçmezse büyütülmesin. Projenin iddiası "graf tabanlı değerlendirme çerçevesi ve güçlü taban çizgi" olarak yeniden çerçevelensin.
4. **Altyapı:** `havuz_uret.py` sonuna Kernel-Power ve duvar saati denetimi eklensin. Bu değişiklik çekirdek denetimin bir sürüm değişikliği olarak ele alınmalı.
