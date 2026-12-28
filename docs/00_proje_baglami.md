# Proje bağlamı: makale ve hedeflenen boşluk

Kaynak: Kim, Lee, Sohn (2026), *A Survey of AI-Based Encrypted Traffic Detection*, CMES 148(1):5. Bölüm ve tablo numaraları bu makaleye aittir.

## Üç katmanlı taksonomi

| Seviye | Soru | Sınıflar |
|---|---|---|
| 1: Saldırı amacı (3.2) | Saldırgan ne istiyor? | Keşif, Sızma/İstismar, C2, **Veri Sızıntısı**, Hizmet Engelleme |
| 2: Gözlemlenebilir davranış (3.3) | Şifreleme altında ne görünüyor? | Hız/Patlama, Paket Boyutu/Yön, Zaman/Periyodiklik, Bağlantı/Oturum, **Hedef/İletişim İlişkisi** |
| 3: Tespit modeli (4.5) | Hangi model? | Klasik ML, CNN, RNN, Transformer, **GNN**, ön eğitimli, üretici vb. |

Makalenin ana tezi: model seçimini saldırı amacı değil, davranış temsili belirler. İlişkisel temsil GNN ile eşleşir (4.5.2). Amaç ile davranış arasındaki ilişki çoktan çoğadır; tek bir davranış amacı kanıtlamaz (3.4).

Tablo 5'e göre Veri Sızıntısı ile **güçlü** ilişkili davranışlar Paket Boyutu/Yön ve Hedef/İlişki'dir. Diğer üçü bağlama bağlıdır. Özellik sözlüğümüz bu önceliği izler.

## Boşluk: doğru ifade

Makalede Veri Sızıntısı'na ayrılan tek çalışma **P05**'tir (Tablo 8) ve Tablo 9'da Hedef/İlişki hücresinde yer alır. Dolayısıyla "bu kesişimde hiç çalışma yok" demek **yanlış olur**. Ek A'ya göre P05:

- KMIP (anahtar yönetimi) protokolünün üstverisinde anomali arar,
- simüle kurumsal veri ve LSTM otokodlayıcı kullanır; GNN kullanmaz,
- TLS 1.3, DoH ya da QUIC sızıntısını hedeflemez.

**Projenin kullandığı iddia (tüm belgelerde bu ifade geçerlidir):** *Makalenin incelediği 53 çalışma içinde, TLS 1.3/DoH/QUIC üzerinden veri sızıntısını cihaz-hedef grafı ve zamansal GNN ile ele alan bir çalışma yoktur.* Bu iddia yalnızca makalenin derlemesi (Ocak 2023 - Şubat 2026) için geçerlidir. Yaptığımız kısa web aramasında birebir eşleşen çalışma çıkmadı, ancak bu sistematik bir tarama değildir. Yayın iddiasından önce ayrı bir literatür taraması gerekir.

## Yanlış alarm hedefi

**Hedef: en çok %0,05 yanlış alarm oranı (FPR), en az %95 yakalama ile birlikte.** Yol haritasındaki %1 hedefinin yerini alır. Kenarların %1'i sızıntıyken:

| FPR | Kesinlik | Anlamı |
|---|---|---|
| %1 (eski) | %49,0 | Alarmların yarısı yanlış |
| **%0,05 (yeni)** | **%95,0** | 20 alarmdan 1'i yanlış |

Birim, bir zaman penceresindeki (cihaz, hedef) kenarıdır. Operasyonel karşılığı **cihaz başına günlük yanlış alarm sayısıdır**:

`FPR × bir cihazın bir günde ürettiği zararsız kenar sayısı`

Kenar sayısı pencere boyuna bağlı olduğundan her sonuç iki ölçüyle birlikte ve pencere boyu belirtilerek raporlanır. Ölçülmüş değer `reports/faz1_ozet_raporu.md` içindedir.

## Makaledeki iç tutarsızlıklar

Alıntı yaparken bunlara dikkat edilmeli:

| Konu | Bir yerde | Başka yerde |
|---|---|---|
| Hedef/İlişki çalışmaları | 4 (4.4.1 metni) | 2 (Tablo 9 toplamı; Tablo 13: P05, P53) |
| P05'in Seviye 2 sınıfı | Hedef/İlişki (Tablo 9, 13) | Zamansal + istatistiksel anomali (Ek A) |
| Saldırı odaklı olmayan çalışma | 36 | Tablo 8'de 35 kimlik; P47 hiçbir satırda yok |
| Hizmet engelleme odaklı çalışma | 2 (Tablo 8) | "hiçbiri" (4.3.2 metni) |
| Veri sızıntısı çalışması | 1 (Tablo 8) | Ek A'da P18 ve P24 de kısmen sızıntı |

Yol haritasındaki "4 çalışma" ifadesi makale metninden geliyor. "Metne göre 4, Tablo 9 ve 13'e göre 2" diye yazılması daha doğru olur.
