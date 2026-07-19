# Belge Yaşam Döngüsü

## 1. Yükleme (`POST /documents/upload`)
- Freelancer PDF/PNG/JPG/XML yükler, maks 20 dosya, 10 MB/dosya
- **Aktif ortaklık zorunlu** — muhasebecisi yoksa 403
- Dosya Supabase Storage'a yazılır
- DB'ye `status = "uploaded"` kaydedilir
- `BackgroundTasks` ile `_run_ocr` tetiklenir, response hemen döner

---

## 2. OCR Pipeline (`_run_ocr` — arka planda)

Üç katmanlı, sırayla denenir:

```
XML (UBL-TR)  →  lxml XPath, güven: 0.99
PDF           →  pdfminer gömülü metin; finansal alan bulunamazsa →
PNG/JPG       →  preprocessing (8 adım) + Vision API
```

OCR tamamlanınca üç adım sırayla çalışır:

### a) Kategori tespiti (`classify_document`)
- **Öncelik 1 — kimlik eşleştirme:** `invoice_name` / `tax_number` → seller/buyer karşılaştırması
  - Kullanıcı satıcı ise → `gelir_belgesi`
  - Kullanıcı alıcı ise → kira/ekipman/gider alt türü belirlenir, hiçbir zaman gelir belgesi olmaz
- **Öncelik 2 — keyword fallback:** SMM, makbuz, kira, laptop, sözleşme...

| Kategori | Hesap Kodu | Açıklama |
|----------|-----------|----------|
| `gelir_belgesi` | 600 | Yurt İçi Satışlar |
| `gider_faturasi` | 320 | Satıcılar |
| `kira` | 770 | Genel Yönetim Giderleri |
| `ekipman` | 255 | Demirbaşlar |
| `sozlesme` | 740 | Hizmet Üretim Maliyeti |
| `diger` | 770 | Genel Yönetim Giderleri |

### b) Risk tespiti (`detect_risks`)
Kategoriye göre dallanır, flagler üretir:

| Flag | Kural |
|------|-------|
| `duplicate` | Aynı belge no + tutar + tarih kombinasyonu |
| `low_confidence` | OCR güveni < %70 |
| `amount_anomaly` | Son 90 günlük ortalamanın 3 katı üzeri |
| `date_anomaly` | 2 yıldan eski belge |
| `vat_inconsistency` | KDV matematik tutarsızlığı |
| `stopaj_missing` | SMM'de stopaj gösterilmemiş (GVK Md.94) |
| `smm_sequence_gap` | SMM sıra numarası atlaması |
| `quarterly_income_spike` | Çeyreklik gelir önceki çeyreğin 2 katını aştı |

### c) Taslak muhasebe fişi (`create_draft_entry`)
- `entry_type`: kategori `gelir_belgesi` ise `income`, diğerleri `expense`
- `account_code`: Türkiye tekdüzen hesap planına göre otomatik
- `stopaj_amount`: OCR'dan geliyorsa doğrudan kullanılır; yoksa SMM ise `net × %20` hesaplanır
- `status = "draft"` olarak kaydedilir

Tüm adımlar tamamlanınca belge `status = "processed"` olur.

---

## 3. Muhasebeci İncelemesi

Muhasebeci `processed` belgeleri split-view panelde görür:
- OCR verilerini düzenleyebilir (`PUT /accountant/documents/{id}/ocr`)
- Muhasebe fişini düzenleyebilir (`PUT /accounting-entries/{id}`)
- **Onayla** → belge `approved`, fiş `approved`; freelancer'a bildirim gider
- **Reddet** → belge `rejected`; red kategorisi + açıklama zorunlu; freelancer'a bildirim gider

---

## 4. Freelancer Aksiyonu (Red Sonrası)

- **Yeniden yükle** (`POST /documents/{id}/reupload`) — yeni dosya aynı document'a bağlanır, OCR yeniden çalışır, status `uploaded`'a döner, muhasebeciye bildirim gider
- **Sil** (`DELETE /documents/{id}`) — soft delete; yalnızca `rejected` belgeler silinebilir, `approved` belgeler silinemez

---

## 5. Mesajlaşma (Her Aşamada)

Her belgeye ait bağımsız bir konuşma dizisi var. Freelancer veya muhasebeci istediği zaman mesaj atabilir; karşı tarafa otomatik bildirim gider.

---

## Durum Diyagramı

```
uploaded → processed → approved
                    ↘ rejected → (reupload) → uploaded → ...
                              ↘ (delete/soft)
```

> Not: `reviewing` durumu veritabanı enum'unda tanımlı ancak backend hiçbir zaman set etmiyor; frontend'den de kaldırıldı.
