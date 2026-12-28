# ExfilGraph: Şifreli Trafikte Yavaş Veri Sızıntısının İçerik Açılmadan Tespiti ve Sınırları

**Doğukan Çalışkan**

Teknik rapor, 28 Aralık 2026

> **Özet.** TLS 1.3, DNS over HTTPS (DoH) ve QUIC, veri sızıntısını içerik denetiminden gizler. Bu çalışma, yavaş ve düşük hacimli sızıntının yalnızca akış üstverisinden ve cihaz-hedef ilişkilerinden bulunup bulunamayacağını inceler. Yalıtılmış bir laboratuvarda etiketli trafik ürettik; XGBoost, MLP ve zamansal graf sinir ağı (GNN) modellerini karşılaştırdık; kabul ölçütlerini sonuçlardan önce yazdık, sapmaları belirttik. Seçilen XGBoost modelini ve eşiğini dondurup 24 yeni koşuda bir kez çalıştırdık. Model 72 sızıntı olayının 63'ünü yakaladı (%87,5; %95 güven aralığı %77,6-94,1) ve **%95'lik hedefe ulaşamadı**. Yanlış alarm oranı %0,046 ile %0,05 hedefinin altında kaldı, ama üst sınırı %0,080 olduğu için hedef kanıtlanmadı. Graf ve GRU bileşenleri katkı sağlamadı. Yaklaşık bir duyarlılık testinde, sunucu yanıtlarına eklenen en çok 100 baytlık dolgu yakalanan TLS/QUIC olaylarını 39'dan ortalama 4'e indirdi. Sonuçlar tek bir simülasyona aittir ve gerçek ağ için kanıt değildir.

**Anahtar sözcükler:** şifreli trafik analizi, veri sızıntısı, TLS 1.3, QUIC, DoH, graf sinir ağı, negatif sonuç

## 1. Giriş

Şifreleme yaygınlaştıkça, ağ güvenliği araçları paket içeriğini göremez hale geldi. Geriye boyut, yön, zamanlama ve "kim kiminle konuşuyor" bilgisi kalıyor. Saatlere yayılmış, birkaç kilobaytlık gönderimlerden oluşan bir sızıntı bu bilgide de zor görünür: hacmi küçüktür ve yedekleme ya da eşitleme gibi meşru işlere benzer.

Kim, Lee ve Sohn [1], şifreli trafik tespiti üzerine 53 çalışmayı inceledi. Bu 53 çalışma içinde, TLS 1.3/DoH/QUIC üzerinden veri sızıntısını cihaz-hedef grafı ve zamansal GNN ile ele alan bir çalışma yoktur. Bu ifade yalnızca o derleme için geçerlidir; ayrı ve sistematik bir literatür taraması yapmadık.

Çalışma üç soruya yanıt arar:

1. İçerik açılmadan, %0,05 yanlış alarm oranında sızıntı olaylarının en az %95'i yakalanabilir mi?
2. Graf yapısı ve zamansal bellek, aynı girdiyi gören daha basit modellere bir şey katar mı?
3. Model neye dayanıyor ve bu dayanak ne kadar kırılgan?

Kısa yanıtlar: bu veride hayır; gösterilemedi; büyük ölçüde sunucu yanıtlarının boyutuna ve çok kırılgan.

**Katkılar.** (i) Meşru sorgularla aynı bağlantıyı paylaşan DoH tünelleri ve sızıntıya bilerek benzetilmiş zararsız trafik içeren bir deney düzeni; (ii) dondurulmuş modelin yeni veride tek seferlik sınaması; (iii) graf ve GRU bileşenleri için eşli bir negatif sonuç; (iv) yanıt boyutu bağımlılığının üç ayrı yöntemle gösterilmesi.

## 2. Veri ve tehdit modeli

### 2.1 Neden simülasyon

İncelediğimiz açık veri setlerinin hiçbiri; düşük hızlı TLS 1.3/QUIC sızıntısını, güvenilir etiketi ve çok cihazlı bir iletişim grafını birlikte sunmuyordu. Bu yüzden veriyi internete çıkışı olmayan, Linux ağ ad alanlarından kurulu bir laboratuvarda ürettik: 12 iç cihaz, bir ağ geçidi ve 5-60 ms gecikmeli dış hedefler. TLS 1.3 ve QUIC el sıkışmaları gerçektir, gönderilen içerik rastgele bayttır.

**Saldırgan**, bir iç cihazı ele geçirmiştir ve küçük parçaları TLS, QUIC ya da DoH ile dışarı gönderir. Sızdıran cihazlar, adresler ve zamanlar tohumdan rastgele seçilir. **Savunan**, yalnızca paket başlıklarını ve şifresiz el sıkışma alanlarını görür. IP adresi, port, SNI ve mutlak saat modele verilmez.

### 2.2 İki senaryo

İlk havuzda (`v1`) sızıntı görece düzenli aralıklıydı ve DoH tüneli kendi bağlantısını açıyordu. Neredeyse bütün modeller AUC 0,999'u aştı; bu, senaryonun fazla kolay olduğunun işaretiydi. `v2` üç zorluk ekler: tünel sorguları meşru sorgularla **aynı bağlantıdan** geçer, sızıntı aralıkları log-normaldir ve koşu başına 2 yerine 10 zor negatif vardır. Zor negatifler tek cihazın tek hedefe yaptığı, sızıntı benzeri zararsız gönderimlerdir.

**Tablo 1.** Veri havuzları. Bölmeler koşu düzeyindedir.
{: .baslik }

| Havuz | Koşu | Süre | Kullanım | Sınanan sızıntı olayı |
|---|---|---|---|---|
| `v1` (Faz 2) | 10 | 6 saat | 6 eğitim, 2 doğrulama, 2 test | 6 |
| `v2` (Faz 3) | 34 | 2 saat | 6 eğitim, 4 doğrulama, 24 test | 72 |
| `v2` geliştirme (Faz 4) | 10 | 2 saat | `v2`'nin eğitim ve doğrulama koşuları; çapraz doğrulama | 27 |
| P7 (Faz 4) | 24 | 1 saat | Yeni tohumlar; donmuş model bir kez çalıştırıldı | 72 |

### 2.3 Sızıntısızlık disiplini

Buradaki "sızıntı" (leakage), sınama bilgisinin modele karışmasıdır. Alınan önlemler:

- **Koşu düzeyinde bölme.** Aynı koşunun pencereleri iki kümeye dağılmaz. Ölçek ve özellik seçimi yalnızca eğitim verisinden hesaplanır; başka bölmeden satır gelirse kod hata verir.
- **Nedensel özellikler.** Geçmişe dayanan her değer yalnızca önceki pencereleri görür.
- **Kapalı test.** Faz 4 soruları Faz 3 testinin hatalarından doğduğu için, 24 `v2` test koşusu Faz 4 ve 5'te modele verilmedi. Geliştirme kodu, izin listesindeki 10 koşu dışındakileri reddeder.
- **Önceden yazılan ölçütler.** Ablasyon, GNN, dondurma ve doğrulama kuralları kendi sonuçlarından önce yazıldı. İki sapma var: ilk taban ölçümünden sonra referans model ile ablasyon ve birikim ölçütleri yenilendi; seçilen model de istisnayla kabul edildi (Bölüm 4.3).
- **Kilit.** Kapanmış veri, kod ve sonuçlardan oluşan 873 dosyanın SHA-256 özeti kayıtlıdır ve her aşamada yeniden denetlenir.

## 3. Yöntem

### 3.1 Temsil

Trafik 5 dakikalık pencerelere bölünür. Her pencerede iç cihazlar ve dış hedefler düğüm, aralarındaki trafik kenardır. Kenar iki düzeyde tanımlanır: cihaz-hedef çifti (`pair`) ya da tek bağlantı (`session`). Özellikler dört grupta toplanır: boyut ve yön, zamanlama, son 1 saatlik geçmiş ve ilişki (hedefin kaç cihazla konuştuğu, cihazın hedef çeşitliliği gibi).

### 3.2 Modeller

- **Taban modeller:** lojistik regresyon, XGBoost [2] ve MLP.
- **GNN:** pencere içinde iki yönlü GATv2 [3], pencereler arasında düğüm başına GRU [4]. MLP, aynı ağın graf ve GRU'suz halidir; böylece her bileşenin katkısı ayrı ölçülebilir.
- **Skor birikimi:** DoH dışındaki kenarlarda pencerenin skoru *s*, aynı cihaz-hedef çiftinin önceki 11 penceredeki ortalama skoruyla (*g*) harmanlanır:

*s′ = (1 − a)·s + a·g,  a = α·n / (n + 1)*
{: .formul }

Burada *n* önceki etkin pencere sayısıdır ve α iç döngüde seçilir.

### 3.3 Ölçüler

**Olay recall'u**, en az bir penceresinde alarm verilen sızıntı olaylarının oranıdır. **Yanlış alarm oranı (FPR)**, zararsız kenarlardan alarm verenlerin oranıdır. Aralıklar kesin Clopper-Pearson yöntemiyledir [5]; kenarlar birbirinden bağımsız olmadığı için kenar düzeyindeki aralıklar iyimserdir. "Kanıtlandı" yalnızca güven sınırı hedefi sağlıyorsa kullanılır.

## 4. Bulgular

### 4.1 Faz 2 ve 3: kolay ve zor senaryo

`v1`'de seçilen XGBoost `pair` 132 sızıntı kenarının hepsini ve 6 olayın 6'sını yakaladı (FPR %0,041). Ancak 6 / 6'nın alt sınırı yaklaşık %54'tür; bu test hedefi kanıtlayamazdı.

`v2`'de seçilen XGBoost `session` 72 olayın 71'ini yakaladı. Kenar recall'u 0,738'e indi, FPR %0,032 oldu. Olay recall'unun alt sınırı %92,5, FPR'nin üst sınırı %0,051'dir; hedef yine kanıtlanmadı. GNN iki havuzda da taban modellere üstünlük göstermedi; `v2`'de `pair` düzeyinde AP'si 0,57 iken MLP 0,75, XGBoost 0,94 aldı.

### 4.2 Özellik ablasyonu

Üç özellik ailesinin simülasyona özgü ipucu taşıyıp taşımadığını 10 geliştirme koşusunda, iç içe çapraz doğrulamayla sınadık.

**Tablo 2.** Ablasyon (XGBoost `session`). Tür sütunları yakalanan / toplam kenardır.
{: .baslik }

| Çıkarılan aile | AP | Yanlış alarm | Olay | TLS | QUIC | DoH |
|---|---|---|---|---|---|---|
| Yok (referans) | 0,916 | 12 | 25 / 27 | 24 / 68 | 56 / 77 | 78 / 87 |
| Periyodiklik | 0,913 | 12 | 26 / 27 | 29 / 68 | 58 / 77 | 71 / 87 |
| DoH süresi | 0,916 | 12 | 25 / 27 | 27 / 68 | 53 / 77 | 75 / 87 |
| **Periyodiklik ve DoH süresi** | **0,920** | 12 | 26 / 27 | 30 / 68 | 55 / 77 | 74 / 87 |
| **Yanıt boyutu** | **0,829** | 7 | 19 / 27 | **11 / 68** | **16 / 77** | 79 / 87 |

Periyodiklik ve DoH süresi başarıyı düşürmeden çıkarıldı. Yanıt boyutu çıkarılınca TLS ve QUIC tespiti çöktü. Bu aile modelde kaldı ve bağımlılık bilinen bir sınır olarak yazıldı.

### 4.3 Skor birikimi ve model seçimi

Skor birikimi (model A), üç tohumda AP'yi 0,920 / 0,907 / 0,921'den 0,959 / 0,951 / 0,961'e, yakalanan TLS kenarını 30 / 31 / 32'den 45 / 41 / 45'e çıkardı; hiçbir olay kaybedilmedi.

**Ölçüt yine de sağlanmadı:** yanlış alarm 13 / 13 / 12 çıktı, önceden yazılan sınır 12'ydi. Model, sonuç görüldükten sonra verilen bir **istisnayla** kabul edildi. Gerekçe, 12 ile 13 alarmın bu veriyle ayırt edilememesidir. İlk pencerede yakalama ölçütü (18 TLS/QUIC olayının en az 6'sı) da tutmadı: 5 / 4 / 5.

### 4.4 Negatif sonuç: graf ve GRU

GNN'in kalması için bir graf kolunun, grafsız eşini 9 sızıntılı koşunun en az 8'inde geçmesi **ve** A'dan yüksek AP alması gerekiyordu. Hiçbir kol iki koşuldan birini bile sağlamadı.

![P4 kollarının ortalama kesinliği](sekiller/p4_gnn_ap.svg)

**Şekil 1.** 10 geliştirme koşusunda birleşik AP. A üç tohumun AP ortalaması, diğerleri 3 tohumluk skor ortalamasıdır. Bütün kollarda skor birikimi açıktır.
{: .sekil }

**Tablo 3.** Eşli katkılar: bileşen eklenince AP farkı ve AP'nin arttığı sızıntılı koşu sayısı.
{: .baslik }

| Eklenen | Karşılaştırma | AP farkı | Arttığı koşu |
|---|---|---|---|
| Graf | Graf − MLP | −0,139 | 0 / 9 |
| Graf | (Graf + GRU) − GRU | −0,041 | 5 / 9 |
| Graf | (Graf + GRU) − GRU, geçmiş özellikleri yok | −0,029 | 5 / 9 |
| GRU | GRU − MLP | −0,493 | 0 / 9 |
| GRU | (Graf + GRU) − Graf | −0,396 | 1 / 9 |
| GRU | GRU − MLP, geçmiş özellikleri yok | −0,392 | 0 / 9 |

GRU'nun zayıflığı, geçmişin zaten özelliklerde bulunmasıyla açıklanamaz: o özellikler çıkarılınca da GRU 9 koşunun 9'unda zarar verdi. Öte yandan eğitim başına en çok 9 koşu vardı, mimari ve öğrenme hızı aranmadı, MLP bütün katlarda ve graf 10 katın 7'sinde izin verilen en uzun eğitimi seçti. Doğru ifade "graf işe yaramaz" değil, **"bu veri ve bu mimariyle graf katkısı gösterilemedi"**dir.

### 4.5 Dondurulan model

**Tablo 4.** Doğrulamadan önce dondurulan model (P6).
{: .baslik }

| Konu | Değer |
|---|---|
| Model | XGBoost `session`, 200 ağaç, derinlik 5, tohum 0; skor birikimi α = 0,75 |
| Çıkarılan özellikler | Periyodiklik ve DoH süresi aileleri |
| Eğitim | 10 geliştirme koşusu; 23.531 kenar, 232'si sızıntı |
| Eşik | **0,818 log-odds** (kayıtlı tam değer 0,81778) |

Eşik, geliştirme koşularının iç skorlarından %0,05 bütçeyle seçildi. **Bir olasılık değildir**, yalnızca bu modelin birikimli skoruna uygulanır ve başka modele, ağa ya da bütçeye taşınamaz.

### 4.6 Açıklanabilirlik ve SOC özetleri

Alarmları TreeSHAP [6] ile açıkladık ve açıklamanın modele sadakatini (fidelity) silme deneyiyle ölçtük. En etkili 5 özelliği silmek skoru ortalama 10,27, rastgele 5 özelliği silmek 3,53 düşürdü. Fark 6,74'tür [%95 GA 6,63-6,86] ve 232 alarmın hepsinde pozitiftir; önceden yazılan ölçüt sağlandı.

Sonucun üç sınırı var. Birincisi, bütün alarmlarda aynı 5 özelliği silmek de neredeyse aynı etkiyi verdi (9,72); alarma özgü açıklamanın ek değeri küçüktür. İkincisi, yalnızca ilk 5 özellik bırakılınca hiçbir TLS/QUIC alarmı sürmedi; liste kararın tamamını açıklamaz. Üçüncüsü, alarmlar modelin eğitimde gördüğü koşulardandır.

Her alarm için güvenlik analistine (SOC) yönelik, sabit şablonlu bir Türkçe özet üretilir: zaman, cihaz, hedef, kanal, hacim ve skoru yükselten 5 etken, aynı kanaldaki tipik değerlerle birlikte. Dil modeli kullanılmaz. Metinlerin analistlere yararı sınanmadı.

### 4.7 P7: yeni veride tek seferlik doğrulama

Donmuş model, yeni tohumlu 24 adet 1 saatlik koşuda bir kez çalıştırıldı (14,5 milyon paket, düşen paket yok).

**Tablo 5.** P7 sonuçları. İlk iki satır önceden belirlenen hedeflerdir.
{: .baslik }

| Ölçü | Sonuç | %95 aralık | Değerlendirme |
|---|---|---|---|
| **Olay recall'u** (hedef ≥ %95) | **63 / 72 (%87,5)** | %77,6-94,1 | **Tutmadı** |
| **Kenar FPR'si** (hedef ≤ %0,05) | **%0,046** (13 / 27.959) | %0,025-0,080 | Nokta tahmini hedefte, kanıtlanmadı |
| Kenar recall'u | 0,709 (217 / 306) | 0,655-0,759 | - |
| AP | 0,911 | - | Yol haritası hedefi 0,92: tutmadı |
| Kesinlik (precision) | 0,943 | - | - |
| Cihaz başına günlük yanlış alarm | 1,08 | - | - |

![P7'de türe göre olay recall'u](sekiller/p7_olay_recall.svg)

**Şekil 2.** P7'de yakalanan olay oranı ve %95 kesin aralıkları.
{: .sekil }

DoH olaylarının hepsi yakalandı, 23'ü ilk pencerede. Kaçan 9 olayın hepsi TLS (3) ya da QUIC'tir (6). 13 yanlış alarmın hepsi zor negatiflerden geldi.

Sonuç, çapraz doğrulamadaki 27 / 27 olaydan düşüktür. Kısa koşu bunu tek başına açıklamaz: geliştirme olaylarının yalnızca ilk 4 penceresi sayılsa bile model 25-26 / 27'sini yakalardı. Farkın kesin nedeni bu veriyle ayrılamaz. P7 artık **görülmüş veridir**; ona bakılarak değiştirilen bir model P7'de yeniden doğrulanmış sayılmaz.

### 4.8 Kaçınma: yanıt boyutu kırılganlığı

Faz 5'te P7'nin kayıtlı akış tablolarına yapay dolgu ve gecikme ekleyip donmuş modeli yeniden çalıştırdık. Yol haritasındaki ölçüt, yakalanan olaylarda %5'ten az bağıl kayıptı.

![Bozma türüne göre yakalanan olay](sekiller/faz5_kacinma.svg)

**Şekil 3.** Bozma türüne göre yakalanan olay, 3 tohum ortalaması. Bayt ve saniye değerleri rastgele eklemenin üst sınırıdır.
{: .sekil }

- **Giden dolgu** neredeyse etkisizdir: kayıp en çok %1,1.
- **Yanıt dolgusu** olayların %52-57'sini kaybettirir. 100 baytta yakalanan TLS/QUIC olayı 39'dan ortalama 4'e iner.
- **Titreşim** 30 sn'de %1, 120-300 sn'de %13-14 kayba yol açar ve yanlış alarmı 13'ten 15-19'a çıkarır.
- **DoH** bütün kollarda 24 / 24 kalır.

Aynı bağımlılık üç ayrı yoldan görüldü: ablasyonda (Tablo 2), açıklamalarda (TLS/QUIC alarmlarının hepsinde ilk 5 etkenden en az biri yanıt boyutudur) ve burada. Sızıntının gittiği sunucuyu da yöneten bir saldırgan için yanıt boyutunu değiştirmek kolaydır.

**Bu test kesin kanıt değildir.** Gerçek paketler değil özet tablolar bozuldu; paket boyutları iki noktalı bir dağılımla yaklaşıklandı ve veri görülmüştü.

### 4.9 Hız

**Tablo 6.** 1 saatlik tablonun işlenme süresi (Intel i5-1135G7, tek iş parçacığı, 8 koşu).
{: .baslik }

| Adım | Medyan | En çok | Hedef (< 50 ms) |
|---|---|---|---|
| Çıkarım | 85 ms (95. yüzdelik 185 ms) | 235 ms | Tutmadı |
| Özellik hesabı + çıkarım | 24,8 sn | 38,8 sn | Tutmadı |

Darboğaz model değil, her pencerede bütün geçmişi baştan işleyen özellik hesabıdır. 12 cihazlık ağda 5 dakikalık pencereye yetişir; daha büyük ağda ölçülmedi.

## 5. Tartışma

**Yüksek skor, kolay senaryonun ürünü olabilir.** `v1`'de neredeyse kusursuz görünen modeller, sızıntı düzensizleşip zor negatifler artınca kenarların dörtte birini kaçırdı. Tek bir kolay senaryoda bildirilen başarı temkinle okunmalıdır.

**DoH neden daha kolay çıktı?** Tünel, meşru sorgularla aynı bağlantıda olmasına rağmen, bağlantının sorgu yoğunluğunu ve boyutlarını değiştiriyor. Bu bir yorumdur; ayrı bir deneyle sınanmadı ve HTTP/2 kullanan gerçek istemcilerde farklı olabilir.

**Yanlış alarm oranı trafik karışımına bağlıdır.** Bütün yanlış alarmlar bizim tasarladığımız zor negatiflerden geldi. Bu tür trafiğin payı değişirse FPR de değişir.

## 6. Sınırlar

- **Tek simülasyon.** Trafik, zor negatifler ve paket boyutları bizim seçimimizdir. Gerçek ağda hiçbir ölçüm yapılmadı.
- **Protokol sadeleştirmeleri.** DoH HTTP/1.1 üzerindedir, QUIC akışında HTTP/3 çerçeveleri yoktur; 12 cihaz küçük bir ağdır.
- **Süre farkı.** Model 2 saatlik koşularla eğitildi, 1 saatlik koşularda sınandı.
- **İstisnayla seçim.** Model kendi seçim ölçütünü tam sağlamadı (Bölüm 4.3).
- **Yaklaşık kaçınma testi.** Yanıt dolgusunun gerçek etkisi ancak yeni trafikle ölçülebilir.
- **Yapılmayan kıyaslar.** Random Forest, LSTM ve Transformer modelleri denenmedi. Servis paketlemesi (Docker/FastAPI) kapsam dışı bırakıldı.

## 7. Sonuç

Şifreli trafikteki yavaş sızıntı, bu simülasyonda içerik açılmadan önemli ölçüde bulunabildi; ama ne %95 yakalama hedefi tutturuldu ne de yanlış alarm hedefi kanıtlandı. Graf ve GRU bileşenleri katkı göstermedi. En önemli bulgu kırılganlıktır: TLS/QUIC tespiti, saldırganın denetleyebildiği yanıt boyutuna dayanır. ExfilGraph bu haliyle bir araştırma prototipidir, üretimde kullanılacak bir tespit sistemi değildir.

Sonraki adımlar: yanıt boyutuna daha az dayanan özellikler, bunların dolgulu ve gecikmeli **yeni** trafikle sınanması, özelliklerin artımlı hesaplanması ve bağımsız, gerçek bir ağda yanlış alarm ölçümü.

## Kod ve veri

Kod, donmuş model, kayıtlı skorlar ve ayrıntılı faz raporları MIT lisansıyla [github.com/Doki54TR/ExfilGraph](https://github.com/Doki54TR/ExfilGraph) adresindedir. Büyük trafik verisi depoda yoktur; kapsam `docs/08_veri_ve_kapsam.md` dosyasında açıklanır.

## Kaynaklar

1. Y. Kim, C. Lee, K. Sohn. A Survey of AI-Based Encrypted Traffic Detection: Multi-Level Taxonomy and Structural Analysis of Intent-Behavior-Model Coupling. *Computer Modeling in Engineering & Sciences*, 148(1):5, 2026. [doi:10.32604/cmes.2026.083669](https://doi.org/10.32604/cmes.2026.083669)
2. T. Chen, C. Guestrin. XGBoost: A Scalable Tree Boosting System. *KDD*, 2016.
3. S. Brody, U. Alon, E. Yahav. How Attentive are Graph Attention Networks? *ICLR*, 2022.
4. K. Cho ve ark. Learning Phrase Representations using RNN Encoder-Decoder for Statistical Machine Translation. *EMNLP*, 2014.
5. C. J. Clopper, E. S. Pearson. The Use of Confidence or Fiducial Limits Illustrated in the Case of the Binomial. *Biometrika*, 26(4):404-413, 1934.
6. S. M. Lundberg ve ark. From Local Explanations to Global Understanding with Explainable AI for Trees. *Nature Machine Intelligence*, 2:56-67, 2020.
