# Faz 4 planı (26.12.2026)

**Durum:** Faz 4 kapandı (28.12.2026), P0-P7 tamam ([`faz4_raporu.md`](../reports/faz4_raporu.md)). P2 ve P3 revizyonu 26.12.2026'da onaylandı (bölüm 6). P2 sonrası yenilenen P3 ölçütü 27.12.2026'da onaylandı (bölüm 8); hiçbir aday tamamını sağlamadı. A modeli istisnayla yeni referans oldu (bölüm 9). P4'te GNN A'yı geçmedi ve ölçüte göre kapandı (bölüm 10). P6'da A, 10 koşunun tamamıyla eğitilip donduruldu (bölüm 11); P5 fidelity ölçütü bu modelde sağlandı (bölüm 12). P7'de donmuş model yeni 24 koşuda olay recall'u hedefini tutturamadı (63 / 72); FPR nokta tahmini hedefte, kanıtlanmadı (bölüm 13).

Faz 3'ün sayıları: [`faz3_raporu.md`](../reports/faz3_raporu.md). Bu belgedeki yeni ölçümler yalnızca 10 `train`+`val` koşusundandır.

## 1. Kapsam ve yol haritasıyla ilişki

| Bölüm | İçerik | Paketler | Yol haritasındaki yeri |
|---|---|---|---|
| **4A** | Hata ayrıştırma, ablasyon, iyileştirme | P0-P4, P6 | Faz 5'in ablasyon kısmı öne alındı |
| **4B** | Açıklanabilirlik (XAI) ve SOC çıktısı | P5 | Faz 4 |

Kaçınma (dolgu/jitter) ve hız testleri Faz 5'te, paketleme Faz 6'da kalır.

## 2. Neden: Faz 3'ten kalan sorular

| Konu | Bulgu |
|---|---|
| Senaryo ipucu | Bütün sızıntılar log-normal aralıklı, zor negatiflerin yalnızca yarısı. `long_periodicity`, TLS/QUIC sızıntısını düzenli zor negatiflerden neredeyse kusursuz ayırıyor (AUC 0,007), log-normal olanlardan ayıramıyor (0,42) |
| Maske uyarısı | `session`'da `long_periodicity` maskesi modele verilmiyor. Ama boş değer `train` medyanıyla (0,72) doluyor ve bu değer hiçbir dolu satırda yok; ağaç maskeyi dolaylı geri kazanabilir |
| DoH dilim süresi | AUC 0,718; sorgu sayısı eşitlenince 0,677. Fazladan sorgu tek başına açıklamıyor |
| İlk pencere | `long_periodicity` ilk pencerede TLS'in %44'ünde, QUIC'in %11'inde boş. QUIC dolu olduğu halde kaçıyor |
| Yanlış alarm | `val`'de en yüksek skorlu 30 negatifin hepsi zor negatif, 28'i log-normal |
| GNN | `val` AP (`pair`): MLP 0,658, yalnız graf 0,620, yalnız GRU 0,612, ikisi birden 0,530. Olası nedenler: tur başına 6 güncelleme, geçmişin özelliklerde zaten bulunması, `in_degree`'nin TLS/QUIC sızıntısı ile zor negatifleri ayırmaması (AUC 0,50) |

## 3. Sızıntısızlık protokolü

1. **`v2_test_01-24` kapalıdır:** eğitim, seçim, eşik ve hata analizinde açılmaz. Faz 4 hipotezleri bu setin hatalarından çıktığı için set bağımsız kanıt da sayılmaz.
2. **Geliştirme verisi:** 10 koşu (`v2_train_01-06`, `v2_val_01-04`), 27 sızıntı olayı. İzin listesi `src/exfilgraph/faz4.py` içindedir; listede olmayan koşu `LeakageError` verir.
3. **`scripts/faz2_egit.py` Faz 4'te kullanılmaz,** çünkü her çalıştırmada `test`i de puanlar.
4. Kabul ölçütleri sonuçtan önce buraya yazılır. Sonradan değişen ölçüt tarihiyle belirtilir.
5. Çıktılar yalnızca `reports/faz4/` altına yazılır.

### Kilitli dosyalar

SHA-256 listesi: `reports/faz4/kilit_sha256.json`. Denetim: `python scripts/faz4_kilit.py --dogrula`.

| Dosya | Neden |
|---|---|
| `flows.py`, `graph.py`, `alt_edges.py`, `history.py`, `analysis.py` | Değişirse önbellek geçersiz olur; yeni özellikler ayrı modüle yazılır |
| `labels.py`, `verify.py`, `senaryo_uret.py`, `senaryo_v2.py`, havuz listeleri | Etiketler ve senaryolar bunlara bağlıdır |
| `data/synthetic/havuz_v2_2s/`, `data/processed/faz2/`, `reports/faz2/`, `reports/faz3/` | Kapanmış veri ve sonuçlar |

## 4. İş paketleri

| Paket | İş | Çıkış ölçütü |
|---|---|---|
| **P0 Kilit** | Özet listesi, üzerine yazma ve `test` koruması | Özetler tutar, bütün testler geçer |
| **P1 Taban** | XGBoost ve MLP çapraz doğrulaması | 27 olay için recall, FPR, ilk alarm, eşik kararlılığı |
| **P2 İpucu** | Periyodiklik, süre ve yanıt boyutu ablasyonları; FPR düzenli/log-normal ayrı | AP kaybı ≤ 0,02 ise özellik çıkarılır; daha büyük kayıp ancak 9 sızıntılı koşunun ≥ 8'inde görülürse sayılır ve bağımlılık sınır olarak yazılır |
| **P3 TLS gecikmesi, ilk pencere** | Önce TLS için pencereler arası kanıt biriktirme; sonra boş değeri koruma, az örneğe dayanıklı özellikler | Bölüm 6 |
| **P4 GNN** | 2×2 ablasyon, daha çok güncelleme, geçmiş özellikleri olmadan GRU | Graf 9 sızıntılı koşunun ≥ 8'inde AP'yi artırır ve XGBoost'u geçer; yoksa GNN kapanır |
| **P5 XAI/SOC (4B)** | Fidelity ölçümü, alarm başına Türkçe özet | İlk 5 özelliği silmek skoru rastgele 5 özellikten fazla düşürür |
| **P6 Karar** | Model ve eşik dondurulur, rapor yazılır | Tek model, tek eşik, kayıtlı özetler |
| **P7 Yeni veri** | 24 yeni koşu, donmuş model tek kez çalıştırılır (27.12.2026'da onaylandı) | Bölüm 13 |

## 5. P1 protokolü (sonuç görülmeden yazıldı)

- **Dış döngü:** her seferinde bir koşu dışarıda (10 kat). Dışarıdaki koşu özellik seçimine, ölçeklemeye, model seçimine ve eşiğe girmez.
- **İç döngü:** kalan 9 koşu 3 gruba bölünür. Her grup, diğer 6 koşuyla eğitilen modelle puanlanır; erken durdurma da bu gruptadır.
- **Eşik:** 9 koşunun iç döngü skorları birleştirilir, %0,05 bütçeyle seçilir.
- **Son model:** seçilen ayarla 9 koşunun hepsinde eğitilir. Ağaç ya da tur sayısı iç döngünün medyanıdır.
- **Modeller:** Faz 3'teki ayarlarla XGBoost ve MLP; `pair` ve `session`, 300 sn, 12 pencere geçmiş. MLP skoru 5 tohumun ortalamasıdır.
- **Raporlanan:** kenar ve olay recall'u, FPR, ilk alarm penceresi, koşu bazlı önyükleme (bootstrap) aralığı, eşiğin katlar arasındaki yayılımı, zor negatif FPR'si (düzenli/log-normal).
- **Bilinen sınırlar:** erken durdurma ile eşik aynı iç gruptadır, eşik biraz iyimser olabilir. Eşik 6 koşuluk modellerden gelip 9 koşuluk modele uygulanır; kayma, dış FPR'de görünür.
- P1 bir taban ölçümüdür, geçme/kalma ölçütü yoktur. Faz 3 `test` sonucuyla yan yana konur ama onun yerine geçmez.
- **Ek tanı (26.12.2026, P1 sonucu görüldükten sonra eklendi):** XGBoost'ta erken durdurma iç modellere çok farklı ağaç sayıları verdi; eşik ile son modelin skorları farklı ölçekte kalabiliyor. Aynı protokol 100, 200 ve 400 sabit ağaçla yinelenir ve üçü de raporlanır. Asıl P1 sonucu değiştirilmez.

## 6. Onaylanan P2/P3 revizyonu (26.12.2026)

P1 sonucu görüldükten sonra değişti. Gerekçeler: [`faz4_raporu.md`](../reports/faz4_raporu.md).

- **Referans:** XGBoost `session`, 200 sabit ağaç.
- **P2 sırası:** 1) periyodiklik, 2) yanıt boyutu, 3) DoH süresi.
- **P2 ölçütü:** AP kaybı ≤ 0,02. Kayıp sayılması için 9 sızıntılı koşunun en az 8'inde görülmeli.
- **P3 önceliği:** önce TLS, pencereler arası kanıt biriktirme.
- **P3 ek ölçütü (27.12.2026'da bölüm 8'dekiyle değiştirildi):** TLS ilk alarm medyanı ≤ 1 pencere ya da kaçan 2 olaydan (`v2_train_01`, `v2_val_04`) en az 1'i yakalanır; yanlış alarm ≤ 12.
- **P3 ilk pencere ölçütü:** 18 TLS/QUIC olayında ≥ 6. Tutmazsa sınır olarak yazılır.
- **Alarm birleştirme** kapsamdan çıktı.

## 7. P2 protokolü (sonuç görülmeden yazıldı)

- **Düzen:** P1 ile aynı iç içe çapraz doğrulama, 10 koşu. Derinlik/yaprak ayarı, ölçek ve eşik her ablasyonda iç döngüde yeniden seçilir.
- **Aileler** (bütün kenarlardan çıkarılır, maskeleriyle birlikte):

| Aile | Özellikler |
|---|---|
| Periyodiklik | `periodicity`, `long_periodicity` |
| Yanıt boyutu | `size_down_mean`, `size_down_std`, `bytes_down` |
| DoH süresi | `session_dur_mean`, `active_span` |

- **AP kaybı:** 10 koşunun birleşik AP'si (her koşu kendi eşiğine göre kaydırılmış skorla; referansta 0,916), referans eksi ablasyon. Koşu sayımı, koşu içi AP'nin referansın altına düştüğü koşulardır.
- **Karar:** aileler sırayla denenir. Her aday, o ana kadar çıkarılanlarla **birlikte** ve hep ilk referansa göre ölçülür; böylece küçük kayıplar üst üste binip gizlenmez. Kayıp > 0,02 **ve** ≥ 8 koşuda ise aile kalır. Kayıp > 0,02 ama < 8 koşuda ise ölçüte göre çıkarılır ve büyüklüğü ayrıca yazılır.
- **Yan ölçüler (karara girmez):** log-normal zor negatif FPR'si, olay ve tür bazlı recall, ilk alarm; ailelerin bütün bileşimleri; referans ve tekli ablasyonlarda 2 ek tohum (gürültü payı).
- **Ek tanılar (karara girmez):** geniş periyodiklik (+ `long_interval`, `iat_mean`, `iat_std`), geniş yanıt boyutu (+ `pkts_down` ve uplink oranları), sürenin yalnızca DoH kenarlarında silinmesi.
- **Denetim:** referans, P1'de kaydedilen 200 ağaçlı skorları birebir vermelidir; vermezse sonuç yazılmaz.

## 8. P3 protokolü (27.12.2026, sonuç görülmeden yazıldı)

- **Başlangıç modeli:** XGBoost `session`, 200 ağaç, periyodiklik ve DoH süresi aileleri olmadan. Tohum 0, P2'de kaydedilen skorları birebir vermelidir.
- **Düzen:** P1/P2 ile aynı iç içe çapraz doğrulama, 10 koşu, 3 tohum (0, 1, 2).

| Bileşen | İş |
|---|---|
| **A. Skor birikimi** | DoH dışı kenarda skor, aynı cihaz-hedef çiftinin önceki 11 penceredeki ortalama skoruyla harmanlanır: `(1-a)·skor + a·geçmiş`, `a = α·n/(n+1)`. `n` önceki etkin pencere sayısıdır; α (0; 0,25; 0,5; 0,75) iç döngü AP'siyle seçilir |
| **B. Birikimli özellikler** | Çiftin son 12 penceresinin paketleri birleştirilerek giden/gelen boyut ortalaması ve sapması, uplink oranı |
| **C. İlk pencere** | Kısmi pencereden az etkilenen oranlar: patlama başına giden/gelen bayt ve giden paket, giden boyut değişkenliği |

- Birikim yalnızca geçmişe bakar. DoH kenarlarında kapalıdır, çünkü çözümleyici meşru trafikle ortaktır.
- **Boş değeri koruma denenmez:** seçilen modelde sızıntı kenarlarındaki boş oranı özellik başına en çok %4.
- **Olası yeni ipucu:** sızıntı oturumları ortanca 7-9, zor negatif oturumları 3 pencere sürüyor. Bu yüzden pencere sayısı yeni özellik olarak verilmez. Başlangıç modelindeki `edge_age` ve `long_presence` bu bilgiyi zaten kısmen taşır.
- **Adaylar, basitten karmaşığa:** A, B, A+B, B+C, A+B+C. Ek ölçütü sağlayan **ilk** aday seçilir; beşi de raporlanır. Beş aday aynı koşularda denendiği için seçim iyimserdir.
- **Ek ölçüt:** (TLS kenar recall'u 3 tohumun her birinde aynı tohumun başlangıç modelinden yüksek **ya da** `v2_val_04/exfil_tls` en az bir tohumda yakalanır) **ve** her tohumda başlangıç modelinin yakaladığı hiçbir olay kaçmaz **ve** her tohumda yanlış alarm ≤ 12.
- **İlk pencere ölçütü:** her tohumda 18 TLS/QUIC olayının ≥ 6'sı ilk pencerede yakalanır. Tutmazsa sınır olarak yazılır.
- Hiçbir aday ek ölçütü sağlamazsa başlangıç modeli kalır ve sonuç sınır olarak yazılır.

## 9. İstisna kararı: yeni referans A (27.12.2026)

**A (skor birikimi) yeni referanstır. Yanlış alarm sınırı iki tohumda 1 aşıldı, istisna sonuç görüldükten sonra verildi.**

- **Ölçüt ne diyordu:** her tohumda yanlış alarm ≤ 12. A 13 / 13 / 12 verdi; bölüm 8'e göre başlangıç modeli kalacaktı.
- **Gerekçe:** 12 ile 13 bu veriyle ayırt edilemiyor (%0,05'lik bütçe 11,65 alarm eder). TLS kenarı ise üç tohumda da belirgin arttı (30 / 31 / 32'den 45 / 41 / 45'e) ve olay kaybı yok.
- **Sonucu:** A, P3 ölçütünü geçmiş sayılmaz; raporlarda bu notla anılır. İlk pencere sınırı değişmez.
- **Referans A:** XGBoost `session`, 200 ağaç, periyodiklik ve DoH süresi yok, skor birikimi açık. AP 0,959 / 0,951 / 0,961 (tohum 0 / 1 / 2).

## 10. P4 protokolü (27.12.2026, sonuç görülmeden yazıldı)

- **Düzen:** aynı iç içe çapraz doğrulama, 10 koşu. Özellikler A ile aynı aileler çıkarılarak seçilir.

| Kol | Graf (GATv2) | GRU | Geçmiş özellikleri |
|---|---|---|---|
| `mlp`, `graf`, `gru`, `graf+gru` | 2×2 | 2×2 | var |
| `mlp_gecmissiz`, `gru_gecmissiz`, `graf+gru_gecmissiz` | yok / yok / var | yok / var / var | yok |

- **Geçmiş özellikleri:** `long_*`, `hist_*`, `is_new_edge`, `edge_age`, `up_vs_history`, `new_dst`, `dst_age`.
- **Daha çok güncelleme:** 30, 60, 120 ya da 240 tur (Faz 3'te en çok 120). Tur sayısı iç döngü AP'siyle seçilir; 3 iç model ve son model **aynı** tur sayısını kullanır. Böylece P1'deki eşik/skor ölçek sorunu oluşmaz.
- **Skor:** 3 tohumun ortalaması. A tek tohumludur; bu fark GNN'in lehinedir.
- **Skor birikimi** A'daki gibi bütün kollara uygulanır (α iç döngüde seçilir). Birikimsiz sonuç da raporlanır, karara girmez.
- **Çıkış ölçütü:** bir graf kolu (1) grafsız eşinin koşu içi AP'sini 9 sızıntılı koşunun ≥ 8'inde artırır **ve** (2) birleşik AP'si A'nın üç tohumunun üçünden de yüksektir. İki koşulu birlikte sağlayan kol yoksa GNN kapanır.
- Eşler: `graf`-`mlp`, `graf+gru`-`gru`, `graf+gru_gecmissiz`-`gru_gecmissiz`.
- **Yan ölçüler (karara girmez):** GRU'nun aynı biçimde eşli katkısı, recall, yanlış alarm, olaylar, grafsız kolların A'ya göre durumu.
- **Sınır:** genişlik (32), öğrenme hızı (0,003) ve seyreltme Faz 3'teki gibidir, aranmaz. Olumsuz sonuç "bu veri ve bu mimariyle katkı gösterilemedi" demektir.

## 11. P6 protokolü: modeli dondurma (27.12.2026, sonuç görülmeden yazıldı)

P6, P5'ten önce yapılır; açıklamalar donmuş model üzerinde ölçülür.

- **Model:** referans A (bölüm 9), tohum 0. Tohum sonuca göre seçilmez; P3'ün ilk tohumudur.
- **Eğitim verisi:** 10 geliştirme koşusunun tamamı.
- **Ayar, α ve eşik:** P3'teki yöntemin aynısı. 10 koşu 3 gruba bölünür; derinlik/yaprak ve α iç grupların AP'siyle, eşik birleşik iç skorlardan %0,05 bütçeyle seçilir. Son model 10 koşunun hepsiyle, 200 ağaçla eğitilir.
- **Denetim:** aynı kod, bir koşu dışarıda bırakılarak 10 kez çalıştırılır ve P3'ün A / tohum 0 skor ve eşiklerini birebir vermelidir. Vermezse hiçbir dosya yazılmaz.
- **Donma:** model, ölçek, özellik listesi, α ve eşik `reports/faz4/` altına yazılır; SHA-256 özetleri `p6_ozetler.json` içindedir. Var olan dosyanın üzerine yazılmaz. 873 dosyalık ilk kilit değiştirilmez.
- **Başarı tahmini P3'tekidir.** Donmuş model bu 10 koşuyu eğitimde gördüğü için onlardaki alarm sayıları başarı ölçüsü olarak yazılmaz.
- **Sonuç (27.12.2026):** tamamlandı; α 0,75, eşik 0,818. Denetim 10 / 10 koşuda birebir.

## 12. P5 protokolü: fidelity ve SOC özeti (27.12.2026, sonuç görülmeden yazıldı)

- **Kapsam:** yalnızca donmuş model; 10 geliştirme koşusunda eşiği aşan bütün kenarlar. Etiket yalnızca sonuçları gruplamak için kullanılır, açıklamaya ve özete girmez.
- **Açıklama:** TreeSHAP (log-odds). Son skor, kenarın ve çiftin önceki pencerelerinin ham skorlarının ağırlıklı toplamıdır; SHAP katkıları aynı ağırlıklarla toplanır. Bir özellik ile maskesi tek birim sayılır.
- **İlk 5:** skoru en çok **yükselten** 5 birim.
- **Silme:** birim, skora giren bütün pencerelerde eğitim medyanıyla değiştirilir. Pencere ağırlıkları sabit tutulur.
- **Rastgele:** bütün birimlerden 5'i, alarm başına 100 çekiliş.
- **Çıkış ölçütü:** (1) skor düşüşü farkının (ilk 5 eksi rastgele 5) ortalaması için koşu bazlı önyüklemenin %95 alt sınırı > 0 **ve** (2) fark TLS, QUIC ve DoH alarmlarının her birinde ortalama > 0.
- **Yan ölçüler (karara girmez):** ilk 1, 3 ve 10; yalnızca ilk 5'i bırakma (yeterlilik); alarmın sönme oranı; ilk 5 dışından rastgele 5; bütün alarmlarda aynı kalan genel ilk 5; medyan yerine rastgele eğitim satırıyla değiştirme.
- **Sınır:** ölçüt kolaydır; SHAP zaten skoru dağıtır. Alarma özgü açıklamanın değerini genel ilk 5 ile karşılaştırma gösterir. Fidelity açıklamanın **modele** sadakatidir, modelin doğruluğu değildir.
- **SOC özeti:** alarm başına sabit şablonlu Türkçe metin (dil modeli yok): zaman, cihaz, hedef, kanal, hacim, skoru yükselten 5 gerekçe ve değerlerinin aynı kanaldaki tipik değerle karşılaştırması, geçmiş pencerelerin payı.
- **Sonuç (27.12.2026):** ölçüt sağlandı; fark 6,74 [6,63-6,86], üç türde de pozitif. Sınırlar: [`faz4_raporu.md`](../reports/faz4_raporu.md), P5.

## 13. P7 protokolü: yeni veride doğrulama (27.12.2026, üretimden önce yazıldı)

- **Veri:** `configs/havuz_v2_p7_dogrulama.json`; 24 koşu, yeni tohumlar (1401-1424), koşu başına 1 saat, 72 sızıntı olayı. Senaryo `v2` ve hız `havuz_v2_2s` ile aynıdır.
- **Model:** P6'da dondurulan A. Eğitim, seçim ve eşik ayarı yoktur. Eşik kayıtlı tam değerdir (0,81778; belgelerde 0,818); yuvarlak değerin kararı değiştirip değiştirmediği ayrıca yazılır.
- **Tek değerlendirme:** betik (`scripts/faz4_p7.py`) 24 koşu da `TAMAM` olmadan çalışmaz ve sonucun üzerine yazmaz. Ara sonuç bakılmaz. Reddedilen koşu aynı tohumla yeniden üretilir, tohum değiştirilmez.
- **Yalıtım:** veri `data/synthetic/havuz_v2_p7/`, sonuç `reports/faz4/p7/` altındadır. Kilitli önbellek (`data/processed/faz2`) kullanılmaz. `v2_test_01-24` kapalı kalır.
- **Hedefler** (projenin hedefleri, iki yanlı %95 kesin aralık):

| Hedef | Kanıtlandı | Nokta tahmini hedefte | Tutmadı |
|---|---|---|---|
| Olay recall'u ≥ %95 | alt sınır ≥ %95 (yalnızca 72 / 72) | 69-71 / 72 | ≤ 68 / 72 |
| Kenar FPR'si ≤ %0,05 | üst sınır ≤ %0,05 (~27.600 zararsız kenarda en çok ~6 alarm) | oran ≤ %0,05 | oran > %0,05 |

- **Beklenti:** P3 çapraz doğrulamasındaki FPR (%0,056) burada ~15 yanlış alarm eder; FPR hedefinin kanıtlanması beklenmiyor.
- **Yan ölçüler (karara girmez):** kenar recall'u, AP, tür bazlı recall, ilk alarm, zor negatif FPR'si (log-normal/düzenli), koşu bazlı önyükleme aralığı.
- **Bilinen sınırlar:** model 2 saatlik koşularla eğitildi. 1 saatlik koşuda olaylar kısalır (~7 yerine ~4 pencere), 1 saatlik geçmiş ancak koşu biterken dolar ve skor birikimine daha az pencere girer. Sonuç bu yüzden P3 ile birebir karşılaştırılamaz. Veri aynı simülasyondandır; gerçek ağ için kanıt değildir.

**Sonuç (28.12.2026, protokol değiştirilmedi):** olay recall'u 63 / 72, **tutmadı**. FPR %0,046 (27.959 zararsız kenarda 13 yanlış alarm), nokta tahmini hedefte, kanıtlanmadı. Ayrıntı: [`faz4_raporu.md`](../reports/faz4_raporu.md), P7 bölümü.
