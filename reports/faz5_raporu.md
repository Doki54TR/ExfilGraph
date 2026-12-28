# Faz 5 raporu (28.12.2026)

**Sonuç:** kaçınma ve hız hedefleri **tutmadı**.

- **Yanıt dolgusu:** sunucu yanıtlarına eklenen küçük bir dolgu TLS/QUIC tespitini neredeyse sıfırlıyor (39 / 48 olaydan 3-6'ya). DoH etkilenmiyor (24 / 24).
- **Hız:** 1 saatlik tabloda çıkarım 85 ms (medyan), özellik hesabı dahil ~25 sn. Hedef 50 ms idi.
- **Kesin kanıt değildir:** kaçınma testi kayıtlı akış tablolarında yapılan yaklaşık bir duyarlılık testidir ve görülmüş veri (P7) üzerindedir.

Model ve eşik (0,818) bu sonuçlara göre değiştirilmedi.

## 1. Protokol (sonuç görülmeden yazıldı)

**Kaçınma, yaklaşık duyarlılık testi** (`scripts/faz5_kacinma.py`)

- **Veri:** P7'nin 24 koşusunun kayıtlı akış tabloları. PCAP okunmaz ve üretilmez. Model ve eşik donmuştur, sonuca göre değiştirilmez.
- **Dolgu:** sızıntının veri paketlerine 0-100, 0-300 ya da 0-600 bayt arası rastgele ek; giden, gelen ve iki yönde ayrı ayrı. Paket 1.500 baytı aşamaz, ACK'lere dokunulmaz.
- **Titreşim:** her sızıntı gönderimine 0-30, 0-120 ya da 0-300 sn arası rastgele gecikme. Pencere değiştiren gönderim, hacim payıyla yeni pencereye taşınır.
- **Birlikte:** iki yönde 300 bayt dolgu ve 120 sn titreşim.
- **DoH:** bozma yalnızca tünelin sorgu payına uygulanır.
- **Kontrol:** bozmasız kol P7 skorlarını birebir vermelidir. Titreşim kolları dilimleri yeniden kurduğu için, 0 saniyelik yeniden kurma ayrıca ölçülür.
- **Ölçüt** (yol haritası): olay recall'undaki bağıl kayıp < %5. Taban bozmasız sonuçtur (63 / 72), 3 tohumun ortalaması alınır. Kenar recall'u, AP ve yanlış alarm yan ölçüdür.

**Hız** (`scripts/faz5_hiz.py`)

- **Veri:** P7'nin ilk 8 koşusu; tek süreç, tek iş parçacığı. Çıkarım koşu başına 20 kez, özellik hesabı 1 kez ölçülür. İlk plan 24 koşu ve 5 tekrardı; ön denemede özellik hesabının koşu başına ~20 sn sürdüğü görülünce, ölçümden önce daraltıldı.
- **Ölçüt** (yol haritası): pencere başına çıkarım < 50 ms (95. yüzdelik). Özellik hesabı dahil uçtan uca süre ayrıca yazılır.

## 2. Kaçınma sonucu (`reports/faz5/kacinma.json`)

3 tohumun ortalaması; 72 olay. Kayıp, bozmasız sonuca göre bağıl düşüştür; eksi değer artış demektir.

| Bozma | Olay | Kayıp | < %5 | Kenar recall'u | AP | Yanlış alarm |
|---|---|---|---|---|---|---|
| Bozmasız (P7 ile birebir) | 63 | - | - | 0,709 | 0,911 | 13 |
| Kontrol: yalnızca yeniden kurma | 63 | %0 | - | 0,706 | 0,910 | 13 |
| Giden dolgu 100 / 300 / 600 bayt | 65,0 / 63,3 / 62,3 | -%3,2 / -%0,5 / %1,1 | Evet | 0,711 / 0,691 / 0,673 | 0,912 / 0,907 / 0,901 | 13 |
| **Gelen dolgu 100 / 300 / 600 bayt** | **28,0 / 27,0 / 30,3** | **%55,6 / %57,1 / %51,9** | **Hayır** | 0,380 / 0,370 / 0,378 | 0,629 / 0,579 / 0,587 | 13 |
| **İki yönde 100 / 300 / 600 bayt** | **27,0 / 26,3 / 26,7** | **%57,1 / %58,2 / %57,7** | **Hayır** | 0,377 / 0,365 / 0,346 | 0,638 / 0,565 / 0,561 | 13 |
| Titreşim 30 sn | 62,3 | %1,1 | Evet | 0,671 | 0,878 | 14-15 |
| **Titreşim 120 / 300 sn** | **55,0 / 54,3** | **%12,7 / %13,8** | **Hayır** | 0,573 / 0,567 | 0,837 / 0,827 | 15-16 / 17-19 |
| **Birlikte: 300 bayt, 120 sn** | **25,7** | **%59,3** | **Hayır** | 0,370 | 0,567 | 15-17 |

- **Zayıf nokta yanıt boyutu:** Faz 4'te (P2, P5) yazılan bağımlılık burada doğrudan görülüyor. Sunucuyu da yöneten bir saldırgan bunu ucuza kullanabilir. Etki 100 baytta doyuyor; daha küçük dolgu denenmedi.
- **Yalnızca giden trafiği doldurmak** tespiti neredeyse etkilemiyor.
- **Titreşim** 120 sn'den itibaren olay kaybettiriyor ve yanlış alarmı artırıyor (300 sn'de FPR %0,066).
- **DoH** bütün kollarda 24 / 24. Tünel meşru sorgularla karışık olduğu ve bozma yalnızca payına uygulandığı için bu sonuç da yaklaşıktır.

### Sınırlar

- **Paketler değil tablolar bozuldu.** Paket boyutları iki noktalı (ACK ve tek veri boyu) varsayıldı; gönderimler dilim hacmini eşit paylaştı. TCP, QUIC ve sunucu davranışının dolguya tepkisi modellenmedi.
- Kontrol kolu, yeniden kurma yaklaşıklığının olay sayısını değiştirmediğini gösterir; dolgu varsayımının gerçek pakete uyduğunu göstermez.
- Veri tek simülasyondandır ve görülmüştür. Kesin sonuç, dolgulu ve titreşimli yeni trafik üretmeyi gerektirir.
- Titreşim kollarında sızıntı daha çok pencereye yayıldığı için kenar sayısı değişir (306 yerine 310-353); kenar recall'ları birebir karşılaştırılamaz.

## 3. Hız sonucu (`reports/faz5/hiz.json`)

Intel i5-1135G7, WSL2, tek iş parçacığı; 8 koşu, 9.431 akış dilimi.

| Adım | Medyan | 95. yüzdelik | En çok | Hedef 50 ms |
|---|---|---|---|---|
| Çıkarım (ölçekleme, ağaçlar, skor birikimi) | 85 ms | 185 ms | 235 ms | **Tutmadı** |
| Özellik hesabı | 24,7 sn | - | 38,8 sn | - |
| Uçtan uca (özellik + çıkarım) | 24,8 sn | - | 38,8 sn | **Tutmadı** |

- **Ölçülen birim:** her çağrı 1 saatlik tablonun tamamını işler; bugünkü kodda yeni bir 5 dakikalık pencerenin bedeli budur. Toplu işlemede pencere başına ortalama 2,1 sn'dir.
- **İşlem hızı:** özellik ve çıkarımda saniyede 43 akış dilimi; PCAP okumada saniyede 158 bin paket. En çok 636 MiB bellek kullanıldı.
- **Darboğaz özellik hesabıdır,** model değil. 12 cihazlık bu ölçekte 5 dakikalık pencereye yetişir, ama gerçek zamanlı sayılmaz. Artımlı hesap süreyi düşürebilir; denenmedi.
- Uçtan uca satırı koşu başına tek ölçümdür (8 ölçüm), bu yüzden 95. yüzdelik verilmedi.

## 4. Kapsam dışı

**Docker ve FastAPI paketlemesi yapılmadı** (yol haritasında Faz 6; 28.12.2026 kararı). Proje araştırma kodu olarak teslim edilir, çalışan bir servis içermez.
