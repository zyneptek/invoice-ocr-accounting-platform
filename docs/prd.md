# Artı — Ürün Gereksinim Dokümanı (PRD)
**Versiyon:** MVP 1.0  
**Tarih:** Nisan 2026  
**Dil:** Türkçe  
**Kapsam:** Web Uygulaması

---

## 1. Ürün Vizyonu

Artı, freelancer'lar için geliştirilmiş, yapay zeka destekli web tabanlı bir muhasebe ve vergi hazırlık platformudur.

**Temel Problem:** Bugün birçok freelancer, fatura ve gider belgelerini Excel tabloları, fiziksel klasörler veya cep telefonu galerileri aracılığıyla takip etmektedir. Bu belgeleri muhasebecilerine iletmek için WhatsApp, e-posta veya dosya paylaşım linkleri gibi dağınık kanalları kullanmaktadırlar. Muhasebeciler ise farklı kanallardan gelen bu belgeleri tek tek toplayıp incelemek, ardından muhasebe yazılımlarına manuel olarak veri girmek zorunda kalmaktadır. Bu süreç her iki taraf için de zaman kaybına, veri hatalarına ve iletişim karmaşasına yol açmaktadır.

**Çözüm:** Artı, freelancer ile muhasebeci arasındaki manuel, dağınık ve zaman kaybettiren belge toplama ve ön muhasebe süreçlerini uçtan uca dijitalleştiren modern bir platformdur. Muhasebecinin iş yükünü azaltırken kullanıcıya da gelir-gider ve vergi durumunu şeffaf biçimde sunar.

---

## 2. Kullanıcı Rolleri

Platformda iki ana kullanıcı rolü bulunmaktadır.

### 2.1 Freelancer
- Sisteme giriş yaparak fatura, gider belgesi, fiş veya PDF dokümanlarını yükler. Bu bilgiler OCR tarafından okunarak ilgili muhasebe fişlerine dönüştürülür.
- Yalnızca kendi verilerini görür.
- Tek bir muhasebeci ile çalışır.
- Belgelerinin durumunu ve muhasebecinin kararlarını takip eder.

### 2.2 Muhasebeci
- Kendisine bağlı müşterilerin belgelerini inceler, düzenler, onaylar veya reddeder.
- Maksimum 10 müşteri (freelancer) ile eşzamanlı çalışabilir.
- Müşterilerine ait muhasebe fişlerini ve mizanı yönetir.
- Müşterileriyle belge bazlı mesajlaşma yapabilir.

---

## 3. Kullanıcı Kaydı ve Kimlik Doğrulama

- Kayıt yöntemi: **E-posta ve şifre**
- Kayıt sırasında kullanıcı rolü seçilir: Freelancer veya Muhasebeci
- Oturum yönetimi: JWT tabanlı token doğrulama
- Şifre sıfırlama: E-posta üzerinden

---

## 4. Muhasebeci–Freelancer Eşleştirme Mekanizması

Eşleştirme süreci aşağıdaki adımlarla işler:

1. **Freelancer**, kayıt veya profil ekranından muhasebecisinin e-posta adresini sisteme girer.
2. Sistem, bu e-posta adresine kayıtlı muhasebeci hesabını doğrular ve muhasebeciye bir **eşleşme daveti** gönderir.
3. **Muhasebeci** daveti onaylar.
4. Onay gerçekleşene kadar freelancer hesabı **"Beklemede"** statüsünde kalır; belge yükleme işlemi başlatılamaz.
5. Onay tamamlandıktan sonra her iki taraf için hesap tam olarak aktif hale gelir.

> **Not:** MVP'de bir freelancer yalnızca tek bir muhasebeci ile eşleşebilir. Bir muhasebeci en fazla 10 freelancer müşterisiyle çalışabilir.

---

## 5. Belge Yükleme Modülü

### 5.1 Desteklenen Formatlar
- PDF, PNG, JPG

### 5.2 Yükleme Özellikleri
- Tekli veya toplu (batch) yükleme desteklenir.
- Tek seferde maksimum **20 belge** yüklenebilir.
- Maksimum dosya boyutu: **10 MB / belge**

### 5.3 Belge Durum Akışı
Her yüklenen belge aşağıdaki durum akışını izler:

```
Yüklendi → İşlendi → Değerlendiriliyor → Onaylandı
                                        → Reddedildi
```

| Durum | Açıklama |
|---|---|
| Yüklendi | Kullanıcı belgeyi sisteme yükledi |
| İşlendi | OCR ve yapay zeka analizi tamamlandı |
| İnceleniyor | Muhasebeci inceliyor |
| Onaylandı | Muhasebeci onayladı, hesaplamalara dahil |
| Reddedildi | Muhasebeci reddetti, aksiyon gerekiyor |

### 5.4 Belge Önizleme
Yüklenen belgeler sistem içinde görüntülenebilir. Her belge için önizleme ekranı sunulur.

---

## 6. Yapay Zeka ve OCR Katmanı

### 6.1 OCR ile Veri Çıkarımı
Yüklenen belgeler OCR servisleri aracılığıyla okunur. Çıkarılan alanlar:

- Belge tarihi
- Toplam tutar
- KDV tutarı ve oranı
- Belge numarası
- Firma / tedarikçi adı

**OCR Servisi:** MVP sürecinde Google Cloud Vision API, Tesseract veya benzeri servisler test edilerek en iyi doğruluğu veren çözüm seçilir.

**Güven Skoru:** OCR sonucunun güven skoru tutulur. Düşük güvenli belgeler muhasebeciye "Dikkat Gerektiriyor" etiketi ile iletilir.

### 6.2 Riskli Belge Tespiti
Sistem aşağıdaki kurallara göre belgeleri riskli olarak işaretler:

| Risk Türü | Açıklama |
|---|---|
| Duplicate (Mükerrer) | Aynı belge numarası + aynı tutar + aynı tarih kombinasyonu |
| Düşük OCR Güveni | Sistem belgeyi okuyamamış, veriler eksik veya tutarsız |
| Tutar Anomalisi | Kullanıcının geçmiş ortalama işlem tutarının anlamlı biçimde üzerinde |
| Tarih Anomalisi | 2 yıldan eski tarihli belge |
| KDV Tutarsızlığı | Toplam tutar ile KDV oranı matematiksel olarak uyuşmuyor |

### 6.3 Otomatik Muhasebe Fişi Oluşturma
OCR sonrası çıkan yapılandırılmış veriler otomatik olarak taslak muhasebe fişine dönüştürülür:

- Belgenin **gelir mi gider mi** olduğu tahmin edilir.
- İlgili **muhasebe hesap kodu** önerilir.
- **KDV etkisi** hesaplanır.
- Fiş, başlangıçta **taslak** statüsünde oluşur; nihai karar muhasebeciye aittir.

---

## 7. Muhasebeci Paneli

Muhasebeci paneli iki bölümden oluşur:

- **Sol:** Yüklenen belgenin görsel önizlemesi
- **Sağ:** Sistemin oluşturduğu işlenmiş muhasebe fişi

### 7.1 Düzenlenebilir Alanlar
Muhasebeci şu alanları düzenleyebilir: tutar, KDV, hesap kodu, gelir/gider tipi.

### 7.2 Onay / Red İşlemi
- Muhasebeci belgeyi **onaylayabilir** veya **reddedebilir**.
- Red işleminde muhasebeci aşağıdaki **red nedeni kategorilerinden** birini seçmek zorundadır:

| Red Nedeni | Freelancer'a Önerilen Aksiyon |
|---|---|
| Belge okunamıyor | Yeni belge yükle |
| Eksik bilgi | Yeni belge yükle |
| Gider kabul edilemez | İtiraz et |
| Mükerrer belge | Yeni belge yükle |
| Diğer | Her ikisi de sunulur |

- Yalnızca **onaylanan** kayıtlar muhasebe ve vergi hesaplamalarına dahil edilir. Ondan öncesinde, kayıtlar onaylanmadan önce freelancer'a yalnızca yaklaşık vergi hesaplamaları sunulur.

---

## 8. Reddedilen Belge İş Akışı (Freelancer Tarafı)

Muhasebeci bir belgeyi reddettiğinde freelancer'a bildirim gönderilir. Freelancer, red nedenine göre sistem tarafından yönlendirilen iki seçenekten birini kullanabilir:

### Seçenek A — Yeni Belge Yükle
- Freelancer mevcut belgeyi siler veya devre dışı bırakır.
- Doğru/okunaklı belgeyi sisteme yeniden yükler.
- Belge tekrar OCR ve muhasebeci inceleme sürecine girer.

### Seçenek B — İtiraz Et
- Freelancer belgenin doğru olduğunu düşünüyorsa itiraz başlatır.
- İtiraz, belgeye ait konuşma dizisi üzerinden muhasebeciye iletilir.
- Muhasebeci itirazı değerlendirerek kararını değiştirebilir veya red kararını koruyabilir.

---

## 9. Belge Bazlı Mesajlaşma (Konuşma Dizisi)

Her belgenin kendi konuşma dizisi bulunur. Bu yapının mantığı şudur: genel bir chat yerine belgeye özel konuşma, hem denetlenebilirliği artırır hem de ileride hukuki gereksinim doğduğunda belgeye ait tüm yazışma geçmişi tek bir yerde bulunur.

- Muhasebeci belgeyle ilgili soru sorabilir veya düzeltme talep edebilir.
- Freelancer cevap verebilir veya itiraz başlatabilir.
- Tüm mesajlar zaman damgalı ve değiştirilemez şekilde saklanır.
- Yeni mesaj geldiğinde ilgili taraf bildirim alır.

---

## 10. Bildirim Sistemi

| Tetikleyici Olay | Bildirim Alan Taraf |
|---|---|
| Freelancer yeni belge yükledi | Muhasebeci |
| Muhasebeci belgeyi onayladı | Freelancer |
| Muhasebeci belgeyi reddetti | Freelancer |
| Muhasebeci mesaj gönderdi | Freelancer |
| Freelancer mesaj gönderdi / itiraz etti | Muhasebeci |
| Eşleşme daveti gönderildi | Muhasebeci |
| Eşleşme daveti onaylandı | Freelancer |

- Bildirimler **in-app** (uygulama içi) ve **e-posta** olarak iletilir.

---

## 11. Freelancer Dashboard

Freelancer'ın ana ekranı aşağıdaki bileşenlerden oluşur. Teknik muhasebe detayı yerine kullanıcının anlayabileceği özet bilgiler sunulur.

### 11.1 Özet Kartlar
- **Bu ay gelir:** Onaylanan gelir belgelerinin toplamı (Henüz hiçbiri onaylanmadıysa, OCR'dan çıkan verilerin toplamı)
- **Bu ay gider:** Onaylanan gider belgelerinin toplamı (Henüz hiçbiri onaylanmadıysa, OCR'dan çıkan verilerin toplamı)
- **Bu ay KDV tahmini:** Aylık tahmini KDV yükümlülüğü (Henüz hiçbiri onaylanmadıysa, OCR'dan çıkan verilerin toplamı)
- **Bu çeyrek geçici vergi tahmini** (Henüz hiçbiri onaylanmadıysa, OCR'dan çıkan verilerin toplamı)
- **Bu yıl gelir vergisi tahmini** (Henüz hiçbiri onaylanmadıysa, OCR'dan çıkan verilerin toplamı)

### 11.2 Bekleyen Belgeler
- Henüz muhasebeci tarafından incelenmemiş belgeler listelenir. Eğer hiç belge yoksa, "Henüz belge yüklemediniz" mesajı gösterilir.

### 11.3 Belgelerim
Tüm belgeler durum bilgisiyle listelenir. Riskli olarak işaretlenen belgeler (duplicate, düşük OCR skoru vb.) özel bir etiketle vurgulanır. Freelancer belgelerine "Belgelerim" kısmından ulaşabilir. Freelancer her belgenin:
- Mevcut durumunu (Yüklendi / İşlendi / Onaylandı / Reddedildi)
- Red nedenini (varsa)
- Konuşma dizisini görebilir ve aksiyon alabilir.

---

## 12. Vergi Modülü

Türkiye vergi mevzuatına göre üç temel vergi yükümlülüğü desteklenir:

| Vergi Türü | Dönem | Açıklama |
|---|---|---|
| KDV Beyannamesi | Aylık | Her ayın 26'sına kadar |
| Geçici Vergi | 3 aylık (yılda 4 dönem) | Yıl içi gelir vergisi ön ödemesi |
| Yıllık Gelir Vergisi | Yıllık (Mart ayı) | Net gelir üzerinden hesaplanan nihai vergi |

### 12.1 Vergi Matrahı Hesaplama Mantığı

```
Toplam Onaylanan Gelir
− İndirilebilir Onaylanan Giderler
= Vergi Matrahı (Net Kazanç)

Vergi Matrahı × İlgili Vergi Oranı = Tahmini Vergi
```

- Bu hesaplamalar yalnızca **onaylanmış belgeler** üzerinden yapılır.
- Sonuçlar **simüle edilmiş tahmini değerlerdir**; resmi beyanname değildir.
- Sistem, bu hesaplamalardan bir **simüle vergi beyanı özeti** oluşturabilir.

### 12.2 KDV Hesaplama
- Hesaplanan KDV (gelir belgelerinden): satışlar üzerinden tahsil edilen KDV
- İndirilecek KDV (gider belgelerinden): alışlar üzerinden ödenen KDV
- **Ödenecek KDV = Hesaplanan KDV − İndirilecek KDV**

---

## 13. Mizan Modülü

Mizan yalnızca **muhasebeci** tarafından görüntülenebilir.

- Onaylanan muhasebe fişlerinden otomatik olarak üretilir.
- Her hesap için borç, alacak ve bakiye bilgileri gösterilir.
- Dönem filtresi uygulanabilir (ay veya dönem bazlı).
- MVP için sadeleştirilmiş hesap planı kullanılır:
  - Gelirler
  - Giderler
  - Hesaplanan KDV
  - İndirilecek KDV

---

## 14. Dışa Aktarma (Export)

- Muhasebeci onaylanan kayıtları **Excel formatında (.xlsx)** dışa aktarabilir.
- Export edilen dosya Logo, Mikro, Luca gibi muhasebe yazılımlarına manuel olarak yüklenebilecek şekilde yapılandırılır.
- İleride doğrudan entegrasyon için API altyapısı hazır tutulur (MVP sonrası).

---

## 15. Veri Saklama ve Silme Politikası

- Kullanıcı hesabını silerse belgeler sistem tarafından **30 gün süre boyunca** saklanır, ardından kalıcı olarak silinir.
- Muhasebeci hesabı silindiğinde bağlı müşteri hesapları "Muhasebecisiz" statüsüne geçer; belgeler korunur.
- Tüm belgeler ve konuşma kayıtları değiştirilemez şekilde (immutable) saklanır.

---

## 16. MVP Kapsamı — Özet

| Özellik | MVP'de Var mı? |
|---|---|
| E-posta/şifre ile kayıt | ✅ |
| Freelancer–Muhasebeci eşleştirme | ✅ |
| Belge yükleme (PDF, PNG, JPG) | ✅ |
| OCR ile otomatik veri çıkarımı | ✅ |
| Riskli belge tespiti (5 kural) | ✅ |
| Otomatik taslak muhasebe fişi | ✅ |
| Muhasebeci paneli (inceleme/onay/red) | ✅ |
| Reddedilen belge iş akışı (itiraz/yeniden yükleme) | ✅ |
| Belge bazlı mesajlaşma | ✅ |
| Bildirim sistemi (in-app + e-posta) | ✅ |
| Freelancer dashboard (gelir/gider/vergi özeti) | ✅ |
| KDV + Geçici Vergi + Gelir Vergisi tahmini | ✅ |
| Simüle vergi beyanı özeti | ✅ |
| Mizan (sadece muhasebeci) | ✅ |
| Excel export | ✅ |
| Ücretsiz / Pro plan ayrımı | ❌ (MVP sonrası) |
| Logo/Mikro doğrudan entegrasyon | ❌ (MVP sonrası) |
| Google ile giriş | ❌ (MVP sonrası) |
| Mobil uygulama | ❌ (MVP sonrası) |

---

## 17. Teknik Notlar

- **Uygulama Türü:** Web tabanlı (responsive)
- **Dil:** Türkçe
- **OCR:** Google Cloud Vision API veya Tesseract (MVP'de test edilecek)
- **Export Formatı:** .xlsx (Excel)
- **Kimlik Doğrulama:** JWT tabanlı
- **Vergi Mevzuatı:** Türkiye Gelir İdaresi Başkanlığı (GİB) standartları esas alınır
- **Hesap Planı:** Türkiye Muhasebe Standartları'na uygun sadeleştirilmiş plan

---

*Bu doküman, Artı platformunun MVP geliştirme sürecinde temel referans kaynağı olarak kullanılmak üzere hazırlanmıştır.*
