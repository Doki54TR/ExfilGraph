# Faz 4 raporu (26-28.12.2026)

**Durum:** Faz 4 kapandı (28.12.2026), P0-P7 tamam. **Yeni 24 koşuda olay recall'u hedefi tutmadı (63 / 72, hedef %95); FPR'nin nokta tahmini (%0,046) hedefte, ama kanıtlanmadı.** P3'te hiçbir aday ölçütlerin tamamını sağlamadı; A modeli istisnayla referans oldu. P4'te GNN A'yı geçmedi ve kapandı. P6'da A donduruldu, P5'te açıklamaları ölçüldü. Kapanış özeti: [Faz 4 kapanışı](#faz-4-kapanışı-28122026). Plan ve protokol: [`docs/06_faz4_plani.md`](../docs/06_faz4_plani.md)

P1-P6 sayıları 10 geliştirme koşusundan (27 olay) gelir; geliştirme bulgusudur, başarı kanıtı değildir. Yalnızca P7 yeni veride ölçüldü; o veri de artık görülmüştür. `v2_test_01-24` Faz 4'te modele verilmedi; kilit denetimi yalnızca dosya özetlerini hesaplar.

## P0: kilit ve koruma

- `reports/faz4/kilit_sha256.json`: 873 dosya. 34 PCAP'in özeti üretim sırasında yazılan özetle aynı.
- `faz2_egit.py` dolu klasöre yazmaz.
- `src/exfilgraph/faz4.py` izin listesindeki 10 koşu dışında her koşuyu reddeder.
- Testler (P0 sırasında): 153 geçti, 3 atlandı (Faz 3 raporu doldurulduğu için geçersiz kalan şablon testleri).
- Proje git deposu değildir. Kilit değişikliği gösterir ama geri getirmez.

## P1: taban sonuçları

### Önceden yazılan protokol (`p1_taban.json`)

| Model | Kenar recall'u [%95 GA] | AP | FPR [%95 GA] | Yanlış alarm | Olay | Eşik: en az / en çok |
|---|---|---|---|---|---|---|
| XGBoost `pair` | 0,417 [0,25-0,57] | 0,846 | %0,057 [0,024-0,089] | 10 | 18 / 27 | 1,06 / 2,66 |
| XGBoost `session` | 0,526 [0,32-0,71] | 0,836 | %0,064 [0,038-0,090] | 15 | 20 / 27 | 0,91 / 2,87 |
| MLP `pair` | 0,363 [0,31-0,43] | 0,788 | %0,057 [0,012-0,114] | 10 | 17 / 27 | 2,81 / 3,84 |
| MLP `session` | 0,401 [0,33-0,49] | 0,751 | %0,043 [0,013-0,091] | 10 | 17 / 27 | 2,54 / 3,10 |

Aralıklar koşuları yeniden örnekler; 10 koşuyla kabadır. `pair` ve `session` FPR'leri farklı birimdedir.

**XGBoost satırları modelin gücünü olduğundan düşük gösteriyor.** Erken durdurma iç modellere 1 ile 341 arasında ağaç verdi. Eşik çok ağaçlı bir modelden, son model az ağaçlı ayardan gelince skorlar eşiğe hiç ulaşamıyor. Örnek: `session` / `v2_val_04`'te eşik 0,91, en yüksek skor 0,38, AP 0,96. İki düzeyde ikişer sızıntılı koşu bu yüzden hiç alarm üretmedi. Faz 3'te eşik ve skor aynı modelden geldiği için orada bu sorun yoktur.

### Ek tanı: sabit ağaç sayısı (`p1_ek_sabit_agac.json`)

P1 sonucu görüldükten sonra eklendi. Kalan protokol aynıdır.

| Model | Ağaç | Kenar recall'u | AP | FPR | Yanlış alarm | Olay | Eşik: en az / en çok |
|---|---|---|---|---|---|---|---|
| XGBoost `pair` | 100 | 0,578 | 0,900 | %0,052 | 9 | 23 / 27 | 2,68 / 3,13 |
|  | 200 | 0,601 | 0,905 | %0,046 | 8 | 24 / 27 | 2,64 / 3,80 |
|  | 400 | 0,578 | 0,901 | %0,052 | 9 | 24 / 27 | 2,74 / 4,94 |
| XGBoost `session` | 100 | 0,659 | 0,913 | %0,047 | 11 | 25 / 27 | 2,54 / 3,27 |
|  | **200** | **0,681** [0,62-0,74] | **0,916** | **%0,052** [0,026-0,078] | 12 | **25 / 27** | 2,48 / 3,33 |
|  | 400 | 0,647 | 0,928 | %0,030 | 7 | 24 / 27 | 2,89 / 3,91 |

**P2 ve P3'ün referansı: `session`, 200 ağaç.** Üç ayar birbirine yakın; en iyisi değil, ortadaki alındı.

### İlk alarm (referans model)

| Tür | Olay | İlk pencerede | İlk alarm, medyan / en geç | Kenar |
|---|---|---|---|---|
| TLS | 7 / 9 | 0 / 9 | 2 / 6 pencere | 24 / 68 |
| QUIC | 9 / 9 | 0 / 9 | 1 / 2 pencere | 56 / 77 |
| DoH | 9 / 9 | 8 / 9 | 0 / 1 pencere | 78 / 87 |

- Kaçan iki olay TLS: `v2_train_01`, `v2_val_04`. Üç ağaç sayısında da kaçıyorlar.
- 18 TLS/QUIC olayının ilk penceresinde 6'sını yakalamak için FPR yaklaşık %0,24 olmalıydı, yani bütçenin beş katı. Bu değer aynı veriden okunduğu için iyimserdir.
- 18 ilk pencerenin yalnızca 5'inde `long_periodicity` boş. Boş değer düzeltmesi tek başına en çok bu 5 olaya dokunur.

### Yanlış alarmlar (referans model)

| Zararsız sınıf | Kenar | Yanlış alarm |
|---|---|---|
| Zor negatif, log-normal aralıklı | 409 | **12 (%2,9)** |
| Zor negatif, düzenli aralıklı | 469 | 0 |
| Diğer | 22.421 | 0 |

Genel FPR bu karışıma bağlıdır: log-normal zararsız gönderim payı artarsa FPR de artar. 12 alarm 12 ayrı çiftten geliyor; aynı çiftin alarmlarını birleştirmek bir şey kazandırmaz.

### Eşik kararlılığı (referans model)

| Eşiğin kaynağı | Standart sapma | En az / en çok |
|---|---|---|
| 9 koşu | 0,28 | 2,48 / 3,33 |
| 3 koşu (Faz 3'teki 4 koşuya yakın) | 0,84 | 1,16 / 4,14 |

9 koşuluk eşikler ortak koşular içerir ve birbirinden bağımsız değildir; aradaki fark bu yüzden olduğundan büyük görünür.

## P2: ipucu ablasyonları (`p2_ablasyon.json`)

Protokol sonuçtan önce yazıldı (plan, bölüm 7). Referans, P1'in kayıtlı skorlarını birebir verdi.

### Karar

| Sıra | Aile | Ölçülen çıkarma | AP kaybı | Kötüleşen koşu | Karar |
|---|---|---|---|---|---|
| 1 | Periyodiklik | tek başına | 0,003 | 4 / 9 | **Çıkarılır** |
| 2 | Yanıt boyutu | periyodiklikle birlikte | 0,073 | 8 / 9 | **Kalır**, bağımlılık sınır olarak yazılır |
| 3 | DoH süresi | periyodiklikle birlikte | -0,005 | 5 / 9 | **Çıkarılır** |

Tek başına kayıplar, üç tohumda: periyodiklik -0,007 ile 0,008; DoH süresi -0,001 ile 0,002; yanıt boyutu 0,087 ile 0,096 (üçünde de 9 / 9 koşu).

### Çıkarmaların etkisi

| Model | AP | Recall | Yanlış alarm (log-normal / düzenli) | Olay | TLS | QUIC | DoH |
|---|---|---|---|---|---|---|---|
| Referans | 0,916 | 0,681 | 12 (12 / 0) | 25 / 27 | 24 / 68 | 56 / 77 | 78 / 87 |
| Periyodiklik yok | 0,913 | 0,681 | 12 (11 / 1) | 26 / 27 | 29 / 68 | 58 / 77 | 71 / 87 |
| DoH süresi yok | 0,916 | 0,668 | 12 (12 / 0) | 25 / 27 | 27 / 68 | 53 / 77 | 75 / 87 |
| **Periyodiklik ve DoH süresi yok** | **0,920** | **0,685** | 12 (9 / 3) | 26 / 27 | 30 / 68 | 55 / 77 | 74 / 87 |
| Yanıt boyutu yok | 0,829 | 0,457 | 7 (7 / 0) | 19 / 27 | 11 / 68 | 16 / 77 | 79 / 87 |
| Üçü de yok | 0,817 | 0,427 | 8 (7 / 1) | 21 / 27 | 9 / 68 | 20 / 77 | 70 / 87 |

- **Periyodiklik ipucu modeli taşımıyor.** Çıkarınca başarı düşmüyor. Yanlış alarm sayısı da düşmüyor; bir kısmı log-normal sınıftan düzenli sınıfa kayıyor.
- **Bedel DoH'ta:** seçilen modelde DoH kenarı 78'den 74'e, ilk pencerede yakalanan DoH olayı 8'den 6'ya iniyor.
- **Sınır: TLS/QUIC tespiti yanıt boyutuna bağlı.** Çıkarınca QUIC kenarı 56'dan 16'ya, TLS 24'ten 11'e düşüyor; DoH etkilenmiyor. Yanıt boyutları simülasyondaki sunucunun davranışından gelir. Gerçek bir sızıntı sunucusu farklı yanıt verirse başarı düşebilir; bu veriyle ölçülemez.
- **Geniş tanılar:** aralık ve paket arası süre özellikleri de çıkarılınca AP 0,913. Uplink oranları da çıkarılınca AP 0,723 ve olay 12 / 27.

### Dikkat

- Seçilen bileşim tek tohumla ölçüldü. Tekli ablasyonlarda tohum AP'yi 0,010'a kadar oynatıyor; 0,920 ile 0,916 farkı iyileşme sayılmaz.
- Çıkarılacak aileler aynı 10 koşuda seçildi; bu bir geliştirme bulgusudur.
- **P3 ek ölçütü artık ayırt edici değil.** Seçilen P2 modeli P3 başlamadan ölçütü karşılıyor (TLS medyanı 1 pencere, `v2_train_01/exfil_tls` yakalanıyor, 12 yanlış alarm). Referans da yalnızca tohum değişince karşılıyor (tohum 1: aynı olay yakalanıyor, 12 yanlış alarm). `v2_val_04/exfil_tls` ise üç tohumda da kaçıyor.

### P3 için öneri (27.12.2026'da onaylandı; kesin ölçüt planın 8. bölümünde)

- Başlangıç modeli: periyodiklik ve DoH süresi olmadan XGBoost `session`, 200 ağaç.
- Ek ölçüt bu modele göre ve 3 tohumla ölçülür: her tohumda aynı tohumun başlangıç modeline göre TLS kenar recall'u artar ya da `v2_val_04/exfil_tls` yakalanır; olay kaybı olmaz, yanlış alarm ≤ 12 kalır.
- İlk pencere ölçütü (≥ 6 / 18) değişmez.

## P3: kanıt biriktirme ve ilk pencere (`p3_birikim.json`)

Protokol sonuçtan önce yazıldı (plan, bölüm 8). Başlangıç modeli tohum 0'da P2 skorlarını birebir verdi.

**Sonuç: hiçbir aday ölçütlerin tamamını sağlamadı. Ölçüte göre başlangıç modeli kalır.** En yakın aday A: TLS ve olay koşullarını üç tohumda da sağladı, yanlış alarm sınırını iki tohumda 1 alarmla aştı.

Hücreler tohum 0 / 1 / 2 sırasındadır.

| Aday | AP | TLS kenarı (68) | Yanlış alarm (≤ 12) | Olay (27) | Kaybedilen olay | İlk pencere (18'de ≥ 6) | Ek ölçüt |
|---|---|---|---|---|---|---|---|
| Başlangıç | 0,920 / 0,907 / 0,921 | 30 / 31 / 32 | 12 / 10 / 12 | 26 / 26 / 27 | - | 0 / 0 / 0 | - |
| **A** skor birikimi | 0,959 / 0,951 / 0,961 | 45 / 41 / 45 | **13 / 13** / 12 | 27 / 26 / 27 | yok | 5 / 4 / 5 | Hayır: yanlış alarm |
| B birikimli özellik | 0,948 / 0,948 / 0,949 | 43 / 43 / 43 | **14 / 16 / 13** | 27 / 27 / 27 | yok | 1 / 3 / 2 | Hayır: yanlış alarm |
| A+B | 0,954 / 0,958 / 0,956 | 44 / 44 / 45 | **13** / 12 / 12 | 26 / 26 / 26 | `v2_train_01` TLS, hepsinde | 6 / 5 / 7 | Hayır: ikisi de |
| B+C | 0,946 / 0,946 / 0,944 | 44 / 44 / 44 | **13 / 13 / 16** | 27 / 27 / 27 | yok | 3 / 3 / 2 | Hayır: yanlış alarm |
| A+B+C | 0,957 / 0,957 / 0,953 | 47 / 46 / 43 | **18 / 18 / 15** | 26 / 26 / 26 | `v2_train_01` TLS, hepsinde | 6 / 6 / 5 | Hayır: ikisi de |

- **Birikim işe yarıyor:** A'da TLS kenar recall'u %44-47'den %60-66'ya, toplam recall 0,69-0,72'den 0,82-0,85'e çıkıyor. A'nın üç tohumdaki yanlış alarmı 38, başlangıç modelininki 34.
- **Kazanç fazladan alarmdan gelmiyor:** iki model de tam 12 yanlış alarma ayarlansa recall A'da 0,81-0,86, başlangıçta 0,71-0,72 olurdu. Bu eşikler aynı veriden okunur; yalnızca tanıdır.
- **12 sınırı bütçenin kendisidir:** 23.299 zararsız kenarın %0,05'i 11,65. 13 alarm %0,056 eder; koşu bazlı aralık her iki tohumda da %0,05'i içeriyor. 12 ile 13 arasındaki fark bu veriyle ayırt edilemez, ama ölçüt önceden yazıldığı için sonuç değiştirilmedi.
- **Olası ipucu denetimi:** A çift geçmişini kullanır; sızıntı ve log-normal zor negatif çiftleri benzer süre etkindir (ortanca 7-9 ve 8 pencere). Kazanç yalnızca süre farkıyla açıklanamaz.
- α bütün katlarda denenen en büyük değerde (0,75) seçildi. Sonuç görüldükten sonra aralık genişletilmedi.

### Sınır: ilk pencere

**≥ 6 / 18 ölçütü tutmadı.** Hiçbir aday üç tohumun hepsinde 6'ya ulaşmadı. En yakın A+B (6 / 5 / 7) ve A+B+C (6 / 6 / 5) her tohumda bir TLS olayını kaybediyor. TLS/QUIC sızıntılarının çoğu ilk 5 dakikalık pencerede görülmüyor; medyan ilk alarm bir pencere sonra geliyor. A'daki 4-5 olay, ilk pencere skoru değiştiği için değil, eşik düştüğü için yakalanıyor.

### İstisna kararı (27.12.2026)

**A yeni referans olarak kabul edildi: yanlış alarm sınırı iki tohumda 1 aşıldı, istisna sonuç görüldükten sonra verildi.**

Gerekçe: 12 ile 13 alarm bu veriyle ayırt edilemiyor, TLS kazancı üç tohumda da belirgin ve olay kaybı yok. A, P3 ölçütünü geçmiş sayılmaz. Ayrıntı: plan, bölüm 9.

## P4: GNN katkı testi (`p4_gnn.json`)

Protokol sonuçtan önce yazıldı (plan, bölüm 10). 7 kol, 10 koşu, 3 tohumun ortalaması; bütün satırlarda skor birikimi açık.

**Sonuç: GNN, A referansını geçmedi. Hiçbir graf kolu iki koşuldan birini bile sağlamadı; ölçüte göre GNN kapanır.**

| Model | AP | Recall | Yanlış alarm | Olay (27) | TLS (68) | QUIC (77) | DoH (87) |
|---|---|---|---|---|---|---|---|
| **A** (tohum 0 / 1 / 2) | **0,959 / 0,951 / 0,961** | 0,85 / 0,82 / 0,85 | 13 / 13 / 12 | 27 / 26 / 27 | 45 / 41 / 45 | 69 / 67 / 70 | 84 / 82 / 83 |
| `graf` | 0,745 | 0,41 | 6 | 16 | 4 | 33 | 59 |
| `graf+gru` | 0,349 | 0,09 | 13 | 6 | 0 | 0 | 20 |
| `graf+gru_gecmissiz` | 0,529 | 0,17 | 9 | 8 | 0 | 0 | 40 |
| `gru` | 0,391 | 0,16 | 14 | 8 | 1 | 0 | 37 |
| `gru_gecmissiz` | 0,558 | 0,25 | 13 | 9 | 0 | 7 | 52 |
| `mlp` | 0,884 | 0,72 | 8 | 23 | 31 | 62 | 75 |
| `mlp_gecmissiz` | 0,950 | 0,86 | 15 | 27 | 52 | 67 | 81 |

### Eşli katkılar

| Eklenen | Karşılaştırma | AP farkı | AP'nin arttığı koşu (≥ 8 / 9) |
|---|---|---|---|
| Graf | `graf` - `mlp` | -0,139 | 0 / 9 |
| Graf | `graf+gru` - `gru` | -0,041 | 5 / 9 |
| Graf | `graf+gru_gecmissiz` - `gru_gecmissiz` | -0,029 | 5 / 9 |
| GRU | `gru` - `mlp` | -0,493 | 0 / 9 |
| GRU | `graf+gru` - `graf` | -0,396 | 1 / 9 |
| GRU | `gru_gecmissiz` - `mlp_gecmissiz` | -0,392 | 0 / 9 |

- Graf ya da GRU içeren hiçbir kol, tek bir sızıntılı koşuda bile A'dan yüksek AP almadı.
- GRU'nun zayıflığı geçmiş özelliklerinin zaten bulunmasından kaynaklanmıyor: o özellikler çıkarılınca da GRU 9 koşunun 9'unda zarar veriyor.
- **Yan bulgu:** geçmiş özellikleri olmadan sıradan MLP, A'ya yaklaşıyor (0,950) ve en çok TLS kenarını (52) yakalıyor; ama yanlış alarmı 15 ve AP'si A'nın üç tohumundan da düşük.

### Sınırlar

- MLP bütün katlarda, `graf` 10 katın 7'sinde en yüksek tur sayısını (240) seçti; daha uzun eğitim ikisini de iyileştirebilir. Grafın açığı A'ya 0,21, aynı koşullardaki MLP'ye 0,14 AP'dir.
- Geçmişsiz ve GRU'suz graf kolu protokolde yoktu, denenmedi.
- Genişlik, öğrenme hızı ve mimari aranmadı; eğitim başına en çok 9 koşu var. Doğru ifade "bu veri ve bu mimariyle graf katkısı gösterilemedi"dir.

## P6: dondurulan model (`p6_karar.json`)

Protokol sonuçtan önce yazıldı (plan, bölüm 11). P6, P5'ten önce yapıldı; açıklamalar bu model üzerindedir.

| Konu | Değer |
|---|---|
| Model | A: XGBoost `session`, 200 ağaç, tohum 0, skor birikimi açık; periyodiklik ve DoH süresi yok |
| Kabul | **İstisnayla** (P3 ölçütü sağlanmadı; yanlış alarm 13 / 13 / 12, sınır 12) |
| Eğitim | 10 geliştirme koşusu, 23.531 kenar, 232 sızıntı kenarı |
| Seçilen ayar | derinlik 5, en küçük yaprak ağırlığı 1, α 0,75 |
| Eşik | **0,818** (log-odds). İç gruplarda 23.299 zararsız kenarda 11 yanlış alarm |
| Denetim | Aynı kod, P3'ün A / tohum 0 skor ve eşiklerini 10 / 10 koşuda birebir verdi |

- **P7'den önceki başarı tahmini P3'teki çapraz doğrulamaydı** (tohum 0: AP 0,959, recall 0,85, 13 yanlış alarm, 27 / 27 olay). Yeni veride ölçülen sonuç P7'dedir ve daha düşüktür; başarı olarak P7 sayıları anılmalıdır.
- Donmuş model eğitim koşularında 232 sızıntı kenarının hepsine alarm veriyor, zararsız kenarlara hiç vermiyor. Bu, eğitim verisini tanımasıdır; başarı ölçüsü değildir.
- α yine denenen en büyük değerde seçildi; aralık genişletilmedi.

| Dosya | İçerik |
|---|---|
| `p6_agaclar.ubj`, `p6_model.json` | Ağaçlar; ölçek, özellik listesi, α ve eşik |
| `p6_karar.json` | Seçim bilgisi, koşular, sürümler |
| `p6_skorlar.parquet` | Eğitim koşularındaki ham ve son skorlar |
| `p6_ozetler.json` | Model, 10 girdi tablosu ve kod dosyalarının SHA-256 özetleri |

Yükleme: `FrozenModel.load` (`src/exfilgraph/donmus.py`). Var olan dosyaların üzerine yazılmaz; model dosyalarının özetini `tests/test_faz4.py` denetler. 873 dosyalık ilk kilit değişmedi.

## P5: fidelity ve SOC özetleri (`p5_fidelity.json`)

Protokol sonuçtan önce yazıldı (plan, bölüm 12). Kapsam, donmuş modelin 10 koşudaki 232 alarmıdır; model bu koşuları eğitimde gördü.

**Sonuç: çıkış ölçütü sağlandı.** İlk 5 özelliği silmek skoru ortalama 10,27, rastgele 5 özelliği silmek 3,53 düşürüyor. Fark 6,74 [%95 GA 6,63-6,86] ve 232 alarmın hepsinde pozitif.

Değerler ortalama skor düşüşüdür (log-odds):

| Alarm türü | Alarm | Skor | İlk 5 | Rastgele 5 | İlk 5 dışından rastgele 5 | Genel ilk 5 | Yalnız ilk 5 kalınca alarm sürüyor |
|---|---|---|---|---|---|---|---|
| Hepsi | 232 | 4,57 | **10,27** | 3,53 | 1,52 | 9,72 | %19 |
| TLS | 68 | 3,65 | 10,45 | 3,95 | 1,73 | 8,95 | %0 |
| QUIC | 77 | 4,13 | 11,00 | 4,10 | 1,67 | 10,59 | %0 |
| DoH | 87 | 5,70 | 9,48 | 2,71 | 1,22 | 9,55 | %52 |

- İlk 5 silinince alarmların hepsi, rastgele 5 silinince %45'i sönüyor.
- Medyan yerine rastgele eğitim satırı konduğunda sonuç aynı yönde: 10,23'e karşı 3,48.

### Sınırlar

- **Alarma özgü açıklamanın ek değeri küçük.** Bütün alarmlarda aynı 5 özelliği (`size_up_std`, `bytes_down`, `size_down_std`, `n_bursts`, `ch_doh`) silmek neredeyse aynı düşüşü veriyor; DoH'ta biraz fazlasını. Kazanç en çok TLS'te (10,45'e karşı 8,95).
- **İlk 5 gerekli ama yeterli değil.** Yalnızca onlar kalınca hiçbir TLS/QUIC alarmı sürmüyor. Özet, kararın bütün nedenini değil en güçlü 5 etkeni gösterir.
- **Yanıt boyutu bağımlılığı açıklamalarda da görünüyor:** TLS ve QUIC alarmlarının hepsinde ilk 5'te en az bir yanıt boyutu özelliği var. P2'deki sınır donmuş model için de geçerlidir.
- **Yanlış alarm açıklaması yok:** 232 alarmın hiçbiri yanlış alarm değil. Çapraz doğrulamadaki yanlış alarmların açıklamaları ölçülmedi.
- Ölçüt kolaydı ve fidelity yalnızca açıklamanın modele sadakatini ölçer. Güven aralığı 9 alarmlı koşuya dayanır.

### SOC özetleri

`p5_soc_ozetleri.csv`: 232 alarmın her biri için bir Türkçe özet. Sabit şablondur, dil modeli kullanılmaz, etiketi okumaz. "Tipik değer", aynı kanaldaki bütün eğitim kenarlarının ortancasıdır. Metinlerin analist için yararı sınanmadı. Alarm başına ölçümler: `p5_fidelity_alarmlar.parquet`.

Örnek (TLS):

> 23.12.2026 15:30-15:35 UTC: 10.10.0.135 cihazı 203.0.113.172 hedefine TLS üzerinden 3,9 KB gönderdi, 353 bayt aldı, trafiğin %91,7 kadarı giden yönde. Skor +3,10, alarm eşiği +0,82 (log-odds; olasılık değildir). Skoru en çok yükselten etkenler: 1) giden paket boyutundaki değişkenlik 631 bayt; TLS trafiğinde tipik değer 162 bayt (katkı +2,63) | 2) gelen veri 353 bayt; TLS trafiğinde tipik değer 217 KB (katkı +0,87) | 3) gelen paket boyutundaki değişkenlik 46,5 bayt; TLS trafiğinde tipik değer 261 bayt (katkı +0,77) | 4) hedef genelinde giden verinin payı %91,7; TLS trafiğinde tipik değer %5,6 (katkı +0,52) | 5) hedefle konuşan iç cihaz sayısı 1; TLS trafiğinde tipik değer 5 (katkı +0,40). Aynı cihaz-hedef çiftinin son 1 saatteki 1 önceki penceresi de hesaba katıldı (ağırlığı %37,5); katkılar o pencereleri de içerir, yazılan değerler yalnızca bu pencerenindir. Kontrol: hedef, kurumca bilinen bir yedekleme ya da eşitleme hizmeti mi?

## P7: yeni veride doğrulama (`p7/p7_sonuc.json`)

Protokol üretimden önce yazıldı (plan, bölüm 13). Donmuş A modeli 24 yeni koşuda (tohum 1401-1424, 1'er saat, 72 olay) 28.12.2026'da bir kez çalıştırıldı. Eğitim ve eşik ayarı yapılmadı.

**Sonuç: olay recall'u hedefi tutmadı. FPR'nin nokta tahmini hedefte, ama hedef kanıtlanmadı.**

| Hedef | Ölçülen | %95 kesin aralık | Karar |
|---|---|---|---|
| Olay recall'u ≥ %95 | **63 / 72 (%87,5)** | %77,6-94,1 | **Tutmadı** (en az 69 gerekiyordu) |
| Kenar FPR'si ≤ %0,05 | **%0,046** (27.959 zararsız kenarda 13) | %0,025-0,080 | Nokta tahmini hedefte, kanıtlanmadı |

Olay recall'unda aralığın üst ucu da %95'in altındadır; sonuç bu koşullarda hedefin altında kalındığını gösterir.

### Yan ölçüler (karara girmez)

| Ölçü | P7 | P3 çapraz doğrulama (A, tohum 0) |
|---|---|---|
| AP | 0,911 | 0,959 |
| Kenar recall'u | 0,709 (217 / 306) | 0,85 |
| Precision | 0,943 | - |
| Yanlış alarm | 13; cihaz başına günde 1,08 | 13 |

P3 koşuları 2 saatliktir; iki sütun birebir karşılaştırılamaz.

| Tür | Olay | Kenar | İlk pencerede | İlk alarm, medyan / en geç |
|---|---|---|---|---|
| TLS | 21 / 24 | 59 / 97 | 2 / 24 | 1 / 3 pencere |
| QUIC | 18 / 24 | 47 / 97 | 1 / 24 | 1 / 3 pencere |
| DoH | **24 / 24** | 111 / 112 | 23 / 24 | 0 / 1 pencere |

| Zararsız sınıf | Kenar | Yanlış alarm |
|---|---|---|
| Zor negatif, log-normal aralıklı | 595 | 10 (%1,7) |
| Zor negatif, düzenli aralıklı | 539 | 3 (%0,6) |
| Diğer | 26.825 | 0 |

- **Kaçan 9 olayın hepsi TLS ya da QUIC.** TLS: `p7_02`, `p7_04`, `p7_06`. QUIC: `p7_03`, `p7_05`, `p7_09`, `p7_10`, `p7_17`, `p7_20`.
- 13 yanlış alarm 11 cihaz-hedef çiftinden geliyor: 10'u cihaz bulutu, 3'ü kişisel senkron.
- Eşiğin 0,818'e yuvarlanması hiçbir kararı değiştirmedi. `p7_10/exfil_quic` eşiğe 0,002 kala kaçtı; eşik bu yüzden değiştirilmedi.

### Ek tanı (sonuç görüldükten sonra, kayıtlı skorlardan)

- **Kısa koşu, düşüşü tek başına açıklamıyor.** P3'te aynı olayların yalnızca ilk 4 penceresi sayılsa bile A üç tohumda 25-26 / 27 olayı yakalardı. P7'de olaylar ortalama 4 pencere sürdü ve %87,5'i yakalandı. 27 olay az olduğu için aradaki farkın bir kısmı rastlantı olabilir; kesin neden bu veriyle ayrılamaz.
- **Uzun olaylar da kaçıyor:** kaçan 9 olayın 6'sı 4-5 pencere sürdü.
- **Skor birikimi bazı olayları bastırmış olabilir:** kaçan 9 olayın 7'sinde birikimsiz ham skor en az bir pencerede 0,818'i aştı. Birikimsiz sürüm sınanmadı; ham skorla yanlış alarm da artabilir. Bu bir hipotezdir, öneri değildir.

### Üretim kaydı

- 24 / 24 koşu tamam: 14,5 milyon paket, düşen paket 0, uyku kaydı 0.
- 28.12.2026 00:15'te bellek azlığı yüzünden üretim durduruldu. Yarım kalan `p7_21` ve `p7_22` aynı tohumlarla baştan üretildi. O sırada hiçbir model sonucuna bakılmamıştı.
- Veri, skor ve sonuç dosyalarının özetleri: `p7/p7_ozetler.json`.

### Sınırlar

- Model 2 saatlik koşularla eğitildi, 1 saatlik koşularda ölçüldü.
- Veri aynı simülasyondandır; gerçek ağ için kanıt değildir.
- P7 artık görülmüş veridir. Bu sonuca bakılarak değiştirilen bir model, P7'de yeniden doğrulanmış sayılmaz.

## Faz 4 kapanışı (28.12.2026)

| Paket | Sonuç |
|---|---|
| P0 | 873 dosya kilitlendi |
| P1 | Referans: XGBoost `session`, 200 sabit ağaç |
| P2 | Periyodiklik ve DoH süresi çıkarıldı; yanıt boyutu bağımlılığı sınır olarak kaldı |
| P3 | Hiçbir aday ölçütün tamamını sağlamadı; A istisnayla referans oldu |
| P4 | GNN, A'yı geçmedi ve kapandı |
| P5 | Fidelity ölçütü sağlandı; 232 Türkçe SOC özeti |
| P6 | A donduruldu, eşik 0,818 |
| P7 | **Olay recall'u tutmadı (63 / 72)**; FPR'nin nokta tahmini %0,046, hedefte ama kanıtlanmadı |

**Söylenebilecek olan:** donmuş model, simülasyondaki yeni koşularda meşru sorgularla aynı bağlantıyı kullanan DoH tünellerinin hepsini (24 / 24), TLS/QUIC sızıntılarının 39 / 48'ini yakaladı. Ölçülen FPR %0,046'dır; üst sınırı (%0,080) bütçeyi aşar.

**Söylenemeyecek olan:** projenin %95 olay recall'u hedefine ulaşıldığı, FPR hedefinin kanıtlandığı, graf modelinin katkı sağladığı ya da sonucun gerçek ağda geçerli olduğu.

### Model, eşik ve P7 verisi: kullanım sınırları

- **P7 görülmüş veridir.** Sonuç yalnızca P6'da dondurulan model ve eşik için geçerlidir. P7'ye bakılarak yapılan her değişikliğin (model, özellik, α, eşik, birikimi kapatma) doğrulanması yeni veri ister.
- **Eşik 0,818** (kayıtlı tam değer 0,81778) log-odds ölçeğindedir, olasılık değildir. Yalnızca bu modelin birikimli skoruna uygulanır.
- **Eşik %0,05'lik bütçeyle geliştirme koşularından seçildi** ve P7'den sonra değiştirilmedi. Zararsız trafiğin karışımı değişirse FPR de değişir; başka bir ağda geçerliliği ölçülmedi.
- **Model A istisnayla kabul edildi;** P3 ölçütünü geçmiş sayılmaz.

**Sonraya kalan:** TLS/QUIC recall'u ve yanıt boyutu bağımlılığı. Yeni PCAP üretilmediği sürece bunlar bilinen sınır olarak kalır. İleride ele alınırsa geliştirme 10 geliştirme koşusuyla, doğrulama yeni veriyle yapılmalıdır. Teslim listesi: [`docs/07_faz5_teslim_listesi.md`](../docs/07_faz5_teslim_listesi.md)

## P2 ve P3 revizyonu (26.12.2026'da onaylandı)

| Konu | İlk plan | Onaylanan | Gerekçe |
|---|---|---|---|
| Referans | Erken durdurmalı XGBoost | `session`, 200 sabit ağaç | Ölçek sorunu |
| P2 önceliği | Üç özellik ailesi eşit | Önce periyodiklik ailesi, sonra yanıt boyutu, en son DoH süresi | Yanlış alarmların hepsi log-normal zor negatif |
| P2 ölçütü | AP kaybı ≤ 0,02 | Aynı sınır, ek olarak koşu bazlı eşleştirme: kayıp 9 koşunun ≥ 8'inde görülmeli | Ağaç sayısı bile AP'yi 0,015 oynatıyor |
| P2 yan ölçüsü | Genel FPR | Log-normal zor negatif FPR'si (referansta %2,9); karara girmez | Genel FPR'yi bu sınıf belirliyor |
| P3 önceliği | İlk pencere | Önce TLS: pencereler arası kanıt biriktirme | TLS kenarlarının %65'i ve iki olay kaçıyor |
| P3 ilk pencere ölçütü | Net ≥ 6 / 18 | Değişmez; tutmaması bekleniyor, tutmazsa sınır yazılır | Bütçenin ~5 katı FPR gerekiyor |
| P3 ek ölçüt | - | TLS ilk alarm medyanı 2'den ≤ 1 pencereye iner ya da kaçan 2 olaydan ≥ 1'i yakalanır; yanlış alarm 12'yi geçmez | Ulaşılabilir ve ölçülebilir hedef |
| Alarm birleştirme | Seçenek | Çıkarılır | 12 alarm 12 ayrı çiftten |
