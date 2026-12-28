# Teslim kapsamı ve veri arşivi (28.12.2026)

Ana teslim kod, yapılandırma, belgeler, testler, raporlar, donmuş model ve `ExfilGraph Proje Yol Haritası.pdf` dosyasıdır (~25 MB). Aşağıdakiler teslim dışıdır, `.gitignore` içindedir ve yalnızca yerel yedekte durur.

| Teslim dışı | Boyut | Neden | Nasıl elde edilir |
|---|---|---|---|
| `data/synthetic/` | 1,7 GB | Büyük; simülasyon çıktısı | Ayrı arşiv ya da `configs/` listeleri ve `sim/` ile yeni üretim |
| `data/processed/` | 115 MB | Önbellek | Akış tablolarından yeniden hesaplanır |
| `data/interim/` | 574 MB | Geçici test ve ara dosyaları | Gerekmez |
| `data/raw/` | 132 MB | Başkalarına ait açık veri setleri; UFU CC BY-NC 4.0 | Kaynaklar: [`00_veri_seti_analizi.md`](00_veri_seti_analizi.md) |
| Makale PDF'i (Kim, Lee, Sohn, 2026) | 8 MB | Başkasının eseri | CMES 148(1):5 |

**Lisans:** MIT lisansı yalnızca bu projenin kendi kod ve belgelerini kapsar; `data/raw/` ve makale kendi koşullarına tabidir.

## Veri olmadan ne çalışır

- **Çalışır:** birim testleri, donmuş modelin yüklenmesi, kayıtlı sonuç ve skorların okunması.
- **Veri arşivi ister:** `faz4_kilit.py --dogrula` (873 dosyanın çoğu `data/` altındadır), `faz4_p7.py --sinama`, `faz5_kacinma.py`, `faz5_hiz.py` ve model eğitimi.
- **Yeniden üretim birebir değildir:** tohum aynı senaryoyu verir, ama paket zamanlaması değiştiği için PCAP özetleri tutmaz. Kilit ve P7 yalnızca arşivlenmiş veriyle doğrulanır.
