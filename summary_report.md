# Pingsy Sentetik Pazar Araştırması — Özet Rapor

> **Oluşturulma:** 2026-12-13 01:52 UTC | **Örneklem:** N = 30 sentetik persona | **Kümeleme Modeli:** `gemini-3.5-flash-lite`

## 1. Nicel Özet

### Varyant Tercih Dağılımı

| Varyant | Adet | Oran (%) |
| :--- | ---: | ---: |
| A: Oyun / Ping Spike | 14 | %46.7 |
| B: ISS / Kanıt | 5 | %16.7 |
| C: Mobil / Kalabalık Ağ | 4 | %13.3 |
| NONE: Hiçbiri / Tıklamam | 7 | %23.3 |

### Varyant Bazlı Tıklama Niyeti ve Güven Skorları (1–5)

| Varyant | n | Click Intent Ort. | Click Std | Trust Score Ort. | Trust Std |
| :--- | ---: | ---: | ---: | ---: | ---: |
| A | 14 | 4.00 | 0.39 | 3.07 | 0.47 |
| B | 5 | 3.80 | 0.45 | 2.60 | 0.55 |
| C | 4 | 4.00 | 0.00 | 3.50 | 0.58 |
| NONE | 7 | 1.00 | 0.00 | 1.29 | 0.49 |
| GENEL | 30 | 3.27 | 1.31 | 2.63 | 0.93 |

### Segment Bazlı Kırılım

| Segment | A | B | C | NONE | Toplam |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `yurt_oyuncu` | 8 (%80) | 1 (%10) | 0 (%0) | 1 (%10) | 10 |
| `ev_oyuncu` | 6 (%75) | 2 (%25) | 0 (%0) | 0 (%0) | 8 |
| `mobil_calisan` | 0 (%0) | 2 (%33) | 4 (%67) | 0 (%0) | 6 |
| `anti_persona` | 0 (%0) | 0 (%0) | 0 (%0) | 6 (%100) | 6 |

## 2. En Sık Tekrar Eden 5 Ana İtiraz Teması (`main_objection`)

**Yönetici Özeti:** Kullanıcılar, Pingsy'nin standart hız testi sitelerinin makyajlanmış bir versiyonu olmasından, teknik terimlerin karmaşıklığından ve oyun içi gerçek UDP/jitter verilerini doğru yansıtıp yansıtmayacağından şüphe duymaktadır. Ürünün başarılı olması için şeffaf teknik altyapısını kanıtlaması, karmaşık terimleri eyleme dönüştürülebilir net tavsiyelere (örn: mobil veriye geç/geçme) çevirmesi ve gereksiz veri toplama endişelerini gidermesi gerekmektedir.

### 1. Sıradan Hız Testi Klonu Endişesi _(Tahmini 8 kişi)_
- **İlgili Personalar:** `P02, P05, P09, P11, P13, P22, P23, P25`
- **Özet:** Kullanıcılar Pingsy'nin mevcut hız testi sitelerinden farklı olmadığını, arkasında gerçek traceroute/mtr veya derinlemesine ağ teşhisi barındırmayan süslü web arayüzleri olduğunu düşünüyor.
- **Örnek İtiraz:** _"Yine süslü laflarla milleti kandıran boş bir hız testi sitesidir diye şüpheleniyorum."_
- **Pingsy İçin Aksiyon Önerisi:** Açılış sayfasında ve arayüzde standart HTTP yerine gerçek UDP/ICMP paket testleri ve MTR verilerini canlı olarak şeffaf bir şekilde görselleştirin.

### 2. Teknik Karmaşa ve Aksiyon Eksikliği _(Tahmini 7 kişi)_
- **İlgili Personalar:** `P03, P04, P10, P16, P17, P29, P30`
- **Özet:** Jitter veya paket kaybı gibi terimlerin ne anlama geldiğini bilmeyen veya bilse bile sorunun kaynağını görmek yerine 'şimdi oyun oynanır mı / sorun nasıl çözülür' sorusunun net yanıtını arayan kullanıcılar var.
- **Örnek İtiraz:** _"Bana direkt şimdi maç atılır mı atılmaz mı onu söylemesi lazım."_
- **Pingsy İçin Aksiyon Önerisi:** Teknik grafikleri arka planda tutarak kullanıcıya doğrudan 'Şu an oyun oynayabilirsin' veya 'Mobil veriye geç' gibi ikili net tavsiye mekanizmaları (traffic light system) ekleyin.

### 3. Güvenilirlik, Gizlilik ve Kaynak Tüketimi Şüphesi _(Tahmini 6 kişi)_
- **İlgili Personalar:** `P08, P12, P15, P18, P21, P28`
- **Özet:** Bilinmeyen araçların arka planda gereksiz kaynak harcamasından, gizli ücretler çıkarmasından veya kullanıcı verilerini toplamasından çekinen şüpheci bir kitle bulunuyor.
- **Örnek İtiraz:** _"Bilinmeyen her araç veri toplamak için bir tuzaktır, kendi router loglarım varken dışarıdan bir siteye asla güvenmem."_
- **Pingsy İçin Aksiyon Önerisi:** Gizlilik politikasını ve veri toplamadığınızı (no-log) ön yüzde açıkça vurgulayın; hafif, tarayıcıyı yormayan ve reklamsız bir deneyim sunun.

### 4. Anlık ve Dinamik Ağ Koşullarına Güvensizlik _(Tahmini 5 kişi)_
- **İlgili Personalar:** `P01, P06, P20, P24, P26`
- **Özet:** Yurt, kafe veya plazalardaki anlık yoğunluk değişimlerinde ve route oynamalarında uygulamanın doğru zamanda doğru yönlendirmeyi yapabileceğinden emin olunamıyor.
- **Örnek İtiraz:** _"KYK Wi-Fi yüzünden anlık ping sıçraması yaşadığımda bu uygulamanın bana gerçekten telefonun mobil verisine geçmem gerektiğini doğru zamanda söyleyip söyleyemeyeceğinden şüpheliyim."_
- **Pingsy İçin Aksiyon Önerisi:** Anlık dalgalanmaları yakalayan eşik tabanlı akıllı bildirimler ve anlık uyarı mekanizmaları geliştirin.

### 5. İSS veya Kurum Nezdinde Geçersizlik _(Tahmini 4 kişi)_
- **İlgili Personalar:** `P07, P14, P19, P27`
- **Özet:** İSS'lere veya yurt yönetimlerine sunulabilecek resmi ve kabul edilebilir nitelikte raporlar sunmadığı sürece bu aracın sadece geçici bir oyuncak olarak kalacağı düşünülüyor.
- **Örnek İtiraz:** _"Yurt yönetimine gittiğimde adamlar speedtest çıktısı istiyor, bu yeni aracın raporunu resmi olarak ciddiye alacaklarından şüpheliyim."_
- **Pingsy İçin Aksiyon Önerisi:** İSS'lere ve teknik destek birimlerine sunulabilecek, detaylı hata logları içeren 'Resmi Destek Raporu' indirme özelliği ekleyin.
