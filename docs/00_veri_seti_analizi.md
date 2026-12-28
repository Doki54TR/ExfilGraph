# Veri seti analizi ve seçimi

**Sonuç:** İncelediğimiz açık veri setlerinin hiçbiri tek başına yeterli değil. Düşük hızlı TLS 1.3/QUIC sızıntısını, güvenilir etiketi ve çok cihazlı bir iletişim grafını birlikte sunan bir set bulamadık. 

**Karar (20.12.2026):** Ana eğitim ve test havuzu kendi yalıtılmış simülasyonumuzdur. CICIDS2017, Bot-IoT, CIRA-CIC-DoHBrw-2020, UNSW-NB15, TQH-C2 ve CTU-13 eğitim kapsamı dışındadır; bu belgede yalnızca referans ve karşılaştırma için durur. Aşağıdaki "İ" düzeyindeki satırlar bu yüzden ayrıca doğrulanmayacak.

Kanıt düzeyi: **D** = dosyayı indirip inceledik, **B** = sahibinin sayfasını ya da makalesini okuduk, **İ** = yalnızca arama özeti ya da ikincil kaynak; kullanmadan önce doğrulanmalı.

## Karşılaştırma

| Veri seti | Şifreli protokol | Sızıntı etiketi | Grafa uygunluk | Başlıca sınırlılık | Kanıt |
|---|---|---|---|---|---|
| **UFU-DoH-EXF** (2026) | DoH (TCP/443) | **Doğrudan**: 32.137 sızıntı, 1.016.438 zararsız | CSV: **yok**. PCAP: zayıf, tek kurban makine | CSV'de IP ve zaman yok | D (CSV), B (PCAP) |
| **CIRA-CIC-DoHBrw-2020** | DoH | Dolaylı: genel DNS tüneli (Tablo 2 toplamı 249.750 akış) | IP listesi var ama **etiketi ele veriyor** | Amaç belirsiz; hız 100-1100 B/sn | B |
| **Bot-IoT** (2018) | Belgede şifreli kanal belirtilmiyor | Doğrudan ama **118 kayıt** | Var (çok cihaz) | 73 milyon kaydın çoğu DoS/DDoS ve tarama | B |
| **CICIDS2017** | HTTPS var; TLS 1.3 standardından (2018) önce | **Yok** | Var (12 makine) | "Infiltration" sızıntı değil; etiket hataları | B |
| **CTU-13** (2011) | Modern şifreleme yok; C2 örneği şifresiz IRC | Yok (botnet) | **Çok iyi**: gerçek kampüs trafiği | Eski; trafiğin çoğu doğrulanmamış arka plan | D (Senaryo 11) |
| **UNSW-NB15** (2015) | TLS 1.3/QUIC öncesi | Yok (9 saldırı sınıfı) | Orta | Yapay saldırı üreteci | İ |
| **TQH-C2** (2026) | TLS, QUIC, HTTP | Yok; yalnızca C2 | Bilinmiyor | Zor negatif olarak değerli | İ |
| **QUIC-Exfil** (2025) | QUIC | Doğrudan: 72 zararlı, 714 zararsız bağlantı göçü | 16 cihaz, 3x24 saat | Araç açık; verinin yayımlandığını doğrulayamadık | B |
| **CESNET-TLS-Year22, QUICEXT-25** | TLS, QUIC | Yok (zararsız) | Doğrulanmadı | Örneklenmiş omurga trafiği | B |

## Kararı belirleyen bulgular

**UFU-DoH-EXF: CSV graf için kullanılamaz.** Dosyada 28 istatistik ve etiket var; IP, port ve zaman damgası yok. Tüm değerler 0-1 arasına normalize edilmiş. Ayrıca:
- Başlıkla birlikte tam 1.048.576 satır var. Bu, Excel'in satır sınırıdır; dosya büyük olasılıkla kesilmiş. Bu bizim çıkarımımız, yazarlar belirtmiyor.
- Sızıntı satırları tek bir kesintisiz blok halinde. Rastgele eğitim/test bölmesi aynı koşunun komşu örneklerini iki tarafa dağıtır. Makaledeki 0,9999 F1 bu yüzden genelleme kanıtı sayılamaz; yazarlar da aynı uyarıyı yapıyor.
- Graf için PCAP gerekir (sıkıştırılmış 14,9 GB). Orada da tek kurban olduğundan graf neredeyse tek merkezli olur.

**CIRA-CIC-DoHBrw-2020: graf kurulursa etiket sızar.** Zararsız trafik 192.168.20.111-113 ve .191'den, tüneller ise .144 ve .204-.212'den geliyor. Kaynak cihaz sınıfı tek başına belirliyor; cihaz düzeyindeki her özellik kopya çekmek olur. Akış düzeyinde kullanılabilir.

**Bot-IoT: 118 kayıt eğitim için yetersiz.** Sızıntı, Meterpreter'ın "reverse tcp" bağlantısı üzerinden yapılmış. Aynı makalede çok sınıflı modellerin en kötü sonucu yine bu sınıfta.

**CICIDS2017: Infiltration sızıntı sayılmamalı.** Senaryo, kurbanın Dropbox'tan zararlı dosya *indirmesi* ve ardından iç ağda port taraması. Yön sızıntının tersi. Düzeltilmiş sürümde temizlik sonrası yalnızca 36 benzersiz akış kalıyor.

**CTU-13 Senaryo 11: etiketler dikkat istiyor.** 107.251 akışın 96.377'si (%89,9) doğrulanmamış arka plan. Veri sahibi `To-Botnet` akışlarının tek başına zararlı sayılmaması gerektiğini yazıyor.

## Yol haritasına göre değişiklik

İlk satır karara bağlandı. Diğerleri, ileride dış sınama istenirse kullanılacak notlardır.

| Yol haritası | Yeni rol | Gerekçe |
|---|---|---|
| Bot-IoT, DoHBrw, CICIDS2017 ana eğitim verisi | Ana veri: **kendi simülasyonumuz** | Üçünde de uygun sızıntı örneği yok ya da çok az |
| - | Dış sınama: **UFU-DoH-EXF PCAP** | Doğrudan sızıntı etiketli DoH |
| CIRA-CIC-DoHBrw-2020 | Yalnızca akış düzeyi kıyaslama | Cihaz IP'si etiketi ele veriyor |
| - | Zor negatif: **TQH-C2** (erişim doğrulanırsa) | C2 ile sızıntıyı ayırma sınavı |
| - | Yanlış alarm sınaması: **CTU-13** | Gerçek çok cihazlı topoloji |
| Bot-IoT | 118 kayıtla vaka incelemesi | İstatistiksel sonuç çıkarılamaz |
| CICIDS2017 | Çıkarılsın | Sızıntı yok |

## Erişim ve lisans

- UFU: CC BY-NC 4.0, ticari kullanım yasak. Lisans metni `data/raw/ufu_doh_exf/` içinde.
- UNSW sayfaları (503) ve Zenodo (403) otomatik erişimi reddetti. UNSW-NB15 ve TQH-C2 satırları bu yüzden "İ" düzeyinde kaldı. Eğitimde kullanılmadıkları için bu Faz 1'i engellemez.

## Kaynaklar

- UFU: [makale](https://arxiv.org/pdf/2611.36105), [depo](https://github.com/CborgesUFU/DNS-360-Dataset)
- DoHBrw: [CIC](https://www.unb.ca/cic/datasets/dohbrw-2020.html). Düşük hız ve kaçınma eleştirisi: [DohExfTlk](https://arxiv.org/pdf/2512.20423)
- Bot-IoT: [makale, Tablo 5](https://arxiv.org/pdf/1811.00701). PDF'ten çıkarılan tabloda satırlar kaymış; 118 ve 1.469 sayılarının sınıflarını [bu çalışma](https://link.springer.com/article/10.1186/s40537-021-00558-z) doğruluyor (arama özetinden)
- CICIDS2017: [CIC](https://www.unb.ca/cic/datasets/ids-2017.html), [düzeltilmiş sürümle çalışma](https://arxiv.org/pdf/2611.00713)
- CTU-13: [Senaryo 11](https://mcfp.felk.cvut.cz/publicDatasets/CTU-Malware-Capture-Botnet-52/)
- UNSW-NB15: [UNSW](https://research.unsw.edu.au/projects/unsw-nb15-dataset)
- TQH-C2: [Zenodo](https://zenodo.org/records/23905375). Yalnızca C2 içerdiği bilgisi: [Dataset Observatory](https://arxiv.org/pdf/2611.20812)
- QUIC-Exfil: [makale](https://arxiv.org/pdf/2505.05292)
- CESNET: [DataZoo](https://cesnet.github.io/cesnet-datazoo/datasets_overview/)
