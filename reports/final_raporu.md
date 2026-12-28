# ExfilGraph final raporu (28.12.2026)

## Sonuç

ExfilGraph, TLS 1.3, DoH ve QUIC trafiğindeki yavaş veri sızıntısını içeriği açmadan bulmayı amaçladı. **Temel başarı hedefleri tutmadı.** Çıkan ürün, sınırları ölçülmüş bir araştırma prototipidir; üretimde kullanılacak bir tespit sistemi değildir.

- **Yakalama:** donmuş model yeni 24 koşuda 72 olayın 63'ünü yakaladı (%87,5; hedef %95).
- **Yanlış alarm:** FPR %0,046. Nokta tahmini %0,05 hedefinin altında, ama kanıtlanmadı (üst sınır %0,080).
- **Kaçınma:** sunucu yanıtlarına eklenen küçük bir dolgu, TLS/QUIC tespitini neredeyse yok ediyor.
- **Graf modeli:** GNN, taban modelleri hiçbir aşamada geçmedi. Seçilen model XGBoost'tur.
- **Hız:** 1 saatlik tabloda çıkarım 85 ms, özellik hesabı dahil ~25 sn. Gerçek zamanlı değildir.

Bütün veri kendi simülasyonumuzdandır; sonuçlar gerçek ağ için kanıt değildir.

## Yöntem

- **Veri:** yalıtılmış ağda üretilen, normal trafik ile TLS, QUIC ve DoH sızıntısı içeren koşular. Yalnızca paket başlıkları ve şifresiz el sıkışma alanları kullanılır.
- **Temsil:** 5 dakikalık pencerelerde cihaz-hedef grafı. Kenarlar boyut, yön, zamanlama ve son 1 saatlik geçmiş özelliklerini taşır.
- **Modeller:** lojistik regresyon, XGBoost, MLP ve zamansal GNN (GATv2 + GRU).
- **Kural:** kabul ölçütleri sonuçtan önce yazıldı. Sapmalar raporlarda işaretlidir.

## Fazların bulguları

| Faz | Yapılan | Bulgu |
|---|---|---|
| 2 (`v1`, 10 koşu) | İlk havuz ve model kıyası | XGBoost `pair`: kenar recall'u 1,00, FPR %0,041, 6 / 6 olay. Havuz kolaydı ve test küçüktü; hedef kanıtlanmadı. GNN'in katkısı gösterilemedi |
| 3 (`v2`, 34 koşu) | Daha zor senaryo: ortak DoH bağlantısı, düzensiz aralık, daha çok zor negatif | XGBoost `session`: 71 / 72 olay, kenar recall'u 0,738, FPR %0,032. Hedef yine kanıtlanmadı |
| 4 (10 geliştirme koşusu + P7) | Ablasyon, skor birikimi, GNN testi, dondurma, yeni veride tek ölçüm | P7: 63 / 72 olay. GNN, seçilen modeli geçmedi ve kapandı. Açıklamalar modele sadık çıktı |
| 5 (kayıtlı P7 verisi) | Yaklaşık kaçınma testi ve hız ölçümü | İki hedef de tutmadı |

Fazlar farklı model, senaryo ve koşu süresi kullanır; satırlar birebir karşılaştırılamaz.

## P7: ana sonuç

| Ölçü | Sonuç | %95 aralık | Hedef |
|---|---|---|---|
| Olay recall'u | 63 / 72 (%87,5) | %77,6-94,1 | ≥ %95: **tutmadı** |
| Kenar FPR'si | %0,046 (13 yanlış alarm) | %0,025-0,080 | ≤ %0,05: nokta tahmini hedefte, kanıtlanmadı |
| AP (PR-AUC) | 0,911 | - | ≥ 0,92: **tutmadı** |
| Kenar recall'u | 0,709 | %65,5-75,9 | - |

DoH 24 / 24, TLS 21 / 24, QUIC 18 / 24 olay yakalandı. Kaçan 9 olayın hepsi TLS ya da QUIC'tir.

**P7 artık görülmüş veridir.** Sonuç yalnızca dondurulan model ve 0,818 eşiği için geçerlidir. Buna bakılarak değiştirilen bir model P7'de yeniden doğrulanmış sayılmaz; yeni veri gerekir. Eşik log-odds ölçeğindedir, olasılık değildir ve başka modele ya da ağa taşınamaz.

**Model istisnayla kabul edildi:** P3'teki yanlış alarm sınırını (12) üç tohumun ikisinde 1 aştı. İstisna, sonuç görüldükten sonra verildi.

## En önemli zayıflık: yanıt boyutu

Üç ayrı ölçüm aynı bağımlılığı gösteriyor:

1. **Ablasyon (P2):** yanıt boyutu özellikleri çıkarılınca yakalanan QUIC kenarı 56'dan 16'ya, TLS kenarı 24'ten 11'e düştü.
2. **Açıklamalar (P5):** TLS ve QUIC alarmlarının hepsinde ilk 5 etkenden en az biri yanıt boyutuydu.
3. **Kaçınma (Faz 5):** aşağıdaki tablo.

| Bozma | Olay (72) | Bağıl kayıp |
|---|---|---|
| Yok | 63 | - |
| Yalnızca giden dolgu, 100-600 bayt | 62-65 | en çok %1 |
| **Yanıt dolgusu, 100-600 bayt** | **27-30** | **%52-57** |
| Titreşim, 30 sn | 62 | %1 |
| **Titreşim, 120-300 sn** | **54-55** | **%13-14** |

100 bayta kadar yanıt dolgusunda yakalanan TLS/QUIC olayı 39'dan ortalama 4'e düştü; DoH 24 / 24 kaldı. Alıcı sunucuyu da yöneten bir saldırgan bunu kolayca yapabilir.

**Bu test kesin kanıt değildir:** gerçek paketler değil kayıtlı akış tabloları bozuldu, paket boyutları varsayımla dağıtıldı ve P7 görülmüş veridir.

## Hız

| Adım (1 saatlik tablo, tek iş parçacığı) | Süre | Hedef |
|---|---|---|
| Çıkarım | medyan 85 ms, 95. yüzdelik 185 ms | < 50 ms: **tutmadı** |
| Özellik hesabı + çıkarım | medyan ~25 sn, en çok ~39 sn | < 50 ms: **tutmadı** |

Darboğaz özellik hesabıdır: her yeni pencerede 1 saatlik geçmiş baştan işlenir. 12 cihazlık simülasyonda 5 dakikalık pencereye yetişir; daha büyük ağda ölçülmedi.

## Söylenebilecekler ve söylenemeyecekler

**Söylenebilir:** bu simülasyonda, meşru sorgularla aynı bağlantıyı kullanan DoH tünelleri içerik açılmadan bulunabildi (24 / 24). Skoru zaman içinde biriktirmek geliştirme verisinde TLS yakalamasını artırdı. Bu veri ve mimarilerle graf katkısı gösterilemedi.

**Söylenemez:** %95 yakalama hedefine ulaşıldığı, FPR hedefinin kanıtlandığı, modelin kaçınmaya dayanıklı ya da gerçek zamanlı olduğu, sonuçların gerçek ağda geçerli olduğu.

## Kapsam ve teslim

- **Kapsam dışı:** Docker/FastAPI paketlemesi yapılmadı. Yol haritasındaki Random Forest ve LSTM/Transformer kıyasları da yapılmadı.
- **Teslim dışı:** `data/` ve makale PDF'i ayrı arşivdedir: [`docs/08_veri_ve_kapsam.md`](../docs/08_veri_ve_kapsam.md).
- **Lisans:** MIT ([`LICENSE`](../LICENSE)).
- **Kurulum denemesi:** boş ev klasöründe `ortam_kur.sh` hatasız bitti; veri olmadan 175 test geçti, 5 atlandı ([kayıt](faz5/temiz_kurulum.md)).

## Sonraki çalışma için öneri

1. Yanıt boyutuna daha az dayanan özellikler; doğrulaması dolgulu ve titreşimli **yeni** trafikle.
2. Özelliklerin artımlı hesaplanması.
3. Gerçek ya da bağımsız bir ağdan alınmış zararsız trafikte FPR ölçümü.

## Ayrıntılı raporlar

[Faz 1](faz1_ozet_raporu.md) · [Faz 2](faz2_raporu.md) · [Faz 3](faz3_raporu.md) · [Faz 4](faz4_raporu.md) · [Faz 5](faz5_raporu.md) · [Teslim listesi](../docs/07_faz5_teslim_listesi.md)
