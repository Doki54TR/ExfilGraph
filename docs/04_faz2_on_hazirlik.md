# Faz 2 ön hazırlığı

Bu belge üç hazırlık modülünü anlatır. Model eğitimi, eşik taraması ve açıklanabilirlik **yapılmadı**. Pilot sayıları tek bir saatlik koşudan ve 14 pozitif kenardan gelir; tasarımı sınar, öznitelik seçimi için kullanılamaz.

## 1. Öznitelik ve korelasyon analizi

Kod: `src/exfilgraph/analysis.py`, `scripts/faz2_oznitelik.py`.

```bash
PY=~/exfilgraph/.venv/bin/python
$PY scripts/faz2_oznitelik.py configs/havuz.json --duzey session   # yalnızca train
$PY scripts/faz2_oznitelik.py configs/pilot.json --onizleme        # betiği sınamak için
```

Çıktı `reports/faz2_on_hazirlik/` altındadır:

- `.csv`: öznitelik başına eksik oranı (sızıntı ve diğer için ayrı), çeyrekler, tek başına AUC ve sızıntı türüne göre AUC
- `.json`: seyrelme, sabit öznitelikler, |Spearman| ≥ 0,9 çiftler, ölçekleyici değerleri

**Sızıntı (leakage) kuralı koda gömülüdür:**

- Betik yalnızca `train` koşularını açar; val ve test dosyaları okunmaz.
- Rapor, korelasyon ve `Scaler.fit` başka bölmeden tek satır görürse `LeakageError` verir.
- Önizleme, ölçekleyici yazmaz ve çıktısına uyarı koyar.
- Eksik oranı iki sınıf için ayrı verilir. Yalnızca bir sınıfta boş kalan özellik, maskesiyle etiketi ele verebilir.

AUC yönlüdür: 0,5 ayrım yok, 0'a yakın değer "sızıntıda daha küçük" demektir. Bir sınıfta 5'ten az dolu değer varsa hesaplanmaz. Aynı sızıntının ardışık pencereleri bağımsız örnek değildir; 14 pozitif kenar aslında 3 sızıntı olayıdır.

## 2. Kanal ve oturum düzeyinde kenar

Kod: `src/exfilgraph/alt_edges.py`. `build_level_graphs(flows, window_s, level)` üç düzeyi destekler. Düğümler ve düğüm özellikleri aynı kalır, aynı çift arasında paralel kenarlar oluşur. Çıktı mevcut `to_heterodata` ile PyG'ye dönüşür.

Pilotta 300 saniyelik pencereyle ölçülen seyrelme:

| Düzey | Kenar | Pozitif | Zararsız trafikle karışık pozitif |
|---|---|---|---|
| `pair` (Faz 1) | 854 | 14 | 4 |
| `channel` | 854 | 14 | **4** |
| `session` | 1.486 | 14 | **0** |

**Kanal düzeyi bu sorunu çözmez.** Tünel de meşru sorgular da aynı çözümleyiciye aynı DoH kanalından gider. Oturum düzeyi ayırır, bedeli 1,7 kat fazla kenardır. Öneri: Faz 2'de çift ve oturum düzeyi karşılaştırılsın.

Dikkat edilecekler:

- Simülasyonda her tünel kendi bağlantısını açar. Gerçekte zararlı yazılım sistemin ortak DoH bağlantısını kullanırsa oturum düzeyi de seyrelir. Faz 2 sonucu bu sınırla birlikte yazılmalı.
- Pilotta DoH tünel oturumu pencere başına ortalama 155 sn, meşru DoH oturumu 10 sn sürüyor. Bu fark senaryo ayarlarımızdan gelir; model yalnızca oturum süresini öğrenirse bu gerçek bir başarı sayılmaz.
- Yanlış alarm oranının birimi kenardır. Oturum düzeyinde kenar sayısı arttığı için %0,05 FPR daha çok günlük alarm demektir. Düzeyler **cihaz başına günlük yanlış alarm** ile karşılaştırılmalı.
- Oturum kimliği port ve IP içerir; yalnızca gruplama anahtarıdır, öznitelik yapılmaz.

`load_flows(koşu, slice_s)` etiketli dilimleri okur. 300 sn dışındaki dilimler PCAP'ten yeniden çıkarılır ve etiketler yeniden denetlenir.

## 3. Uzun geçmişli periyodiklik ve eğilim

Kod: `src/exfilgraph/history.py`.

**Sorun:** Periyodiklik en az 4 gönderim ister. Yavaş TLS/QUIC sızıntısı 30-120 saniyede bir gönderir; aralık uzadıkça 300 saniyelik pencereye yalnızca 2-4 gönderim düşer.

**Tasarım:** Gönderim anları son L pencereden toplanır (varsayılan L = 12, yani 1 saat). En yavaş sızıntıda bile bu yaklaşık 30 gönderim eder.

| Özellik | Tanım |
|---|---|
| `long_n_bursts` | Geçmişteki gönderim sayısı |
| `long_periodicity` | 1 - (aralıkların standart sapması / ortalaması), en az 0. 1 sabit aralık, 0 rastgele |
| `long_interval` | Gönderimler arası medyan süre (sn) |
| `long_bytes_up` | Geçmişte gönderilen toplam bayt |
| `long_presence` | Kenarın etkin olduğu pencere oranı |
| `long_trend` | log2(1 + giden bayt) eğimi; +1 her pencerede ikiye katlanma. En az 3 pencere ister |

Kurallar:

- **Nedensel:** t penceresi yalnızca (t - L, t] aralığını görür. Test, geleceği kesince eski satırların değişmediğini denetler.
- Kenarın ilk görülmesinden önceki süre sessizlik sayılmaz; yeni kenar haksız yere düşük puan almaz.
- Pencere sınırında ikiye bölünen gönderim tek sayılır. Faz 1'in `periodicity` özelliğinde bu düzeltme yoktur.

**Pilotta etkisi** (oturum düzeyi, hesaplanabilen kenar sayısı):

| Sınıf | L = 1 | L = 3 | L = 12 | Medyan (L = 12) |
|---|---|---|---|---|
| `exfil_tls` | 0/5 | 4/5 | 4/5 | 0,62 |
| `exfil_quic` | 0/5 | 4/5 | 4/5 | 0,83 |
| `exfil_doh` | 2/4 | 3/4 | 3/4 | 0,59 |
| `benign_telemetri` | 89/156 | 145/156 | 145/156 | **0,97** |
| `benign_kisisel_senkron` | 6/8 | 8/8 | 8/8 | 0,58 |

Hesaplanamayanların çoğu, kenarın ilk penceresidir. Sonuçlar:

- **Ölçülebilirlik sorunu çözüldü, ayırma sorunu çözülmedi.** Telemetri sızıntıdan daha periyodik, kişisel senkron ise sızıntıya benziyor. Periyodiklik tek başına alarm üretmemeli; yön, hacim ve hedef bilgisiyle birlikte kullanılmalı.
- Çift düzeyinde DoH sızıntısının periyodikliği 0 çıkıyor, çünkü meşru sorgularla karışıyor. Bu özellik DoH'ta ancak oturum düzeyinde anlamlı.
- Oturum düzeyinde `long_trend` kenarların %91'inde boş, çünkü oturumların çoğu 3 pencereden kısa. Eğilim çift düzeyinde kullanılmalı (%19 boş).
- L = 3 ile 12 arasındaki fark pilotta görülemiyor: bir saatlik koşuda sızıntılar yaklaşık 5 pencere sürüyor. L seçimi 6 saatlik `train` koşularıyla yapılmalı.

## Faz 2'ye bırakılanlar

- `build_graphs` yavaş: pilotta 854 kenar 14 saniye. Üretim denetimi aynı kodu kullandığı için havuz bitene kadar değiştirilmedi; analiz betiği koşuları paralel işler.
- Uzun geçmiş özellikleri analiz tablosunda var, `to_heterodata` çıktısına henüz eklenmedi. Hangilerinin kalacağına `train` analizi karar vermeli.
