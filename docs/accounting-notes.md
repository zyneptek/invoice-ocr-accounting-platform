# Muhasebe Notlari - Borc / Alacak Ornekleri

## Temel Kural

Her islemde iki taraf vardir ve toplam borc = toplam alacak.

| Hesap Turu          | Borc (Sol) | Alacak (Sag) |
|---------------------|------------|--------------|
| Varlik (banka, nakit) | Artar    | Azalir       |
| Gider               | Artar      | Azalir       |
| Gelir               | Azalir     | Artar        |
| Yukumluluk (vergi borcu, odeme) | Azalir | Artar |

---

## Senaryo 1: SMM Kesildi, Para Geldi

**Durum:** Bir sirkete 100.000 TL'lik yazilim danismanligi yapildi.
SMM kesildi, sirket odedi.

### Ne oldu?
1. 100.000 TL gelir olustu
2. 20.000 TL KDV toplandi (sirketin odemesi gereken)
3. 20.000 TL stopaj kesildi (sirket freelancer adina devlete yatirdi)
4. Banka hesabina 100.000 TL geldi (100.000 net + 20.000 KDV - 20.000 stopaj)

### Muhasebe fisi:

```
                     BORC      ALACAK
120 Alicilar        100.000           <- sirket 100.000 TL borclu
360 Stopaj           20.000           <- stopaj devletten alacak (pesin odendi)
600 Gelir                    100.000  <- kazanc kayit altina girdi
391 Hesaplanan KDV           20.000   <- bu KDV devlete odenicek
----------------------------------------------
TOPLAM              120.000  120.000  v
```

Para geldiginde (120 hesabi kapanir, banka acilir):

```
                     BORC      ALACAK
102 Banka           100.000           <- hesaba gelen para
120 Alicilar                 100.000  <- alacak tahsil edildi, kapandi
----------------------------------------------
TOPLAM              100.000  100.000  v
```

### Uygulamada (AccountingEntry):
```
entry_type    = "income"
account_code  = "600"
amount        = 100_000
vat_amount    = 20_000    -> 391 hesabina alacak
stopaj_amount = 20_000    -> 360 hesabina alacak
```

### Mizan gorunumu:
| Hesap | Borc | Alacak |
|-------|------|--------|
| 600   | 0    | 100.000 |
| 391   | 0    | 20.000  |
| 360   | 0    | 20.000  |

---

## Senaryo 2: Gider Faturasi Alindi, Henuz Odenmedi

**Durum:** Adobe aboneligi icin 5.000 TL + KDV fatura geldi,
henuz banka odemesi yapilmadi.

### Ne oldu?
1. 5.000 TL gider olustu
2. 1.000 TL KDV odenecek (ama 391'den dusulebilinir)
3. Adobe'ye 6.000 TL borc var

### Muhasebe fisi:

```
                        BORC    ALACAK
770 Genel Giderler     5.000           <- gider kayit altina girdi
191 Indirilebilir KDV  1.000           <- bu KDV devletten geri alinacak
320 Saticilar                  6.000   <- Adobe'ye borc olusstu
----------------------------------------------
TOPLAM                 6.000   6.000   v
```

Odeme yapildiginda (320 kapanir):

```
                     BORC    ALACAK
320 Saticilar        6.000           <- borc odendi, kapandi
102 Banka                    6.000   <- bankadan para cikti
----------------------------------------------
TOPLAM               6.000   6.000   v
```

### Uygulamada (AccountingEntry):
```
entry_type   = "expense"
account_code = "770"
amount       = 5_000
vat_amount   = 1_000    -> 191 hesabina borc
```

---

## Senaryo 3: KDV Beyannamesi

**Durum:** Ceyrek bitti.
- 391'de 20.000 TL birikti (topladigi KDV)
- 191'de  1.000 TL var (odedigi KDV)
- Devlete net 19.000 TL odenecek

### Mahsup fisi:

```
                        BORC    ALACAK
391 Hesaplanan KDV    20.000           <- bu hesabi sifirla
191 Indirilebilir KDV          1.000   <- bu hesabi sifirla
360 Odenecek Vergi            19.000   <- devlete bu kadar borc
----------------------------------------------
TOPLAM                20.000  20.000   v
```

Odeme yapilinca:

```
                     BORC    ALACAK
360 Odenecek Vergi  19.000           <- borc odendi
102 Banka                   19.000   <- bankadan cikti
----------------------------------------------
TOPLAM              19.000  19.000   v
```

### Uygulamada (ManualEntry - muhasebeci ekler):
```
entry_type     = "kdv_beyan"
debit_account  = "391"
credit_account = "360"
amount         = 19_000
period         = "2025-03"
```

---

## Senaryo 4: Stopaj Mahsubu (Yil Sonu)

**Durum:** Yil boyunca 20.000 TL stopaj kesildi (360 hesabinda).
Gelir vergisi 15.000 TL hesaplandi. Devlet 5.000 TL iade edecek.

### Mahsup fisi (stopaj alacagi tasiniyor):

```
                          BORC    ALACAK
193 Pesin Odenen Vergi  20.000           <- stopaj alacagi buraya tasinir
360 Stopaj                       20.000  <- 360 hesabi kapandi
----------------------------------------------
TOPLAM                  20.000  20.000   v
```

### Vergi beyannamesi sonucu:

```
                          BORC    ALACAK
370 Gelir Vergisi Borcu  20.000           <- vergi borcunu kapatiyoruz
193 Pesin Odenen Vergi            15.000  <- vergi borcuyla mahsup
136 Vergi Iadeleri                 5.000  <- devletten alacak kaldi
----------------------------------------------
TOPLAM                  20.000   20.000   v
```

### Uygulamada (ManualEntry - muhasebeci ekler):
```
entry_type     = "stopaj"
debit_account  = "193"
credit_account = "360"
amount         = 20_000
period         = "2025-12"
```

---

## Mahsup Nedir?

Mahsup = birbirini dengeleyen iki hesabi karsilikli silmek.
Borc ile alacak ayni anda kapaniyor, ikisi birbirini yiyor.

Gunluk dil ornegi: markette 100 TL alisveris yaptin,
marketten onceden 30 TL alacagin vardi.
Kasada "30 TL mahsup edelim" dedi, 70 TL odedin.

### Stopaj Mahsubu — Adim Adim

**Durum:** Yil boyunca 100.000 TL net gelir elde edildi.
Musteri firmalar toplam 20.000 TL stopaj kesti ve devlete odedi.
Yil sonu gelir vergisi hesabi: 15.000 TL.

**Adim 1 — Vergi borcunu hesapla:**
```
Yillik net kazanc   : 100.000 TL
Gelir vergisi dilimi: ilk 110.000 TL -> %15
Hesaplanan vergi    :  15.000 TL
```

**Adim 2 — Mahsup:**
```
Hesaplanan gelir vergisi   : 15.000 TL  (borcun)
Kesilen stopaj             : 20.000 TL  (devletten alacagin)
─────────────────────────────────────────────────────
Mahsup sonucu              :  0 TL borc
                              + 5.000 TL devlet iade eder
```

**Muhasebe fisi:**
```
                          BORC    ALACAK
370 Gelir Vergisi Borcu  15.000           <- vergi borcunu kapatiyoruz
136 Vergi Iadeleri        5.000           <- devletten alacak kaldi
193 Pesin Odenen Vergi            20.000  <- stopaj alacagi mahsup edildi
----------------------------------------------
TOPLAM                   20.000  20.000   v
```

**Sonuc:** Freelancer bu donem cebinden 0 TL gelir vergisi odedi.
5.000 TL de devletten iade alacak.

---

## Tum Senaryolarin Toplam Mizan Gorunumu

| Hesap | Isim                  | Borc    | Alacak  | Bakiye   |
|-------|-----------------------|---------|---------|----------|
| 102   | Banka                 | 100.000 | 25.000  | +75.000  |
| 191   | Indirilebilir KDV     | 1.000   | 1.000   | 0        |
| 360   | Stopaj / Od. Vergi    | 20.000  | 20.000  | 0        |
| 391   | Hesaplanan KDV        | 20.000  | 20.000  | 0        |
| 600   | Gelir                 | 0       | 100.000 | +100.000 |
| 770   | Gider                 | 5.000   | 0       | -5.000   |

Borc toplami = Alacak toplami -> denge korunuyor v

---

## Hesap Kodlari Referansi (Tek Duzen Hesap Plani)

| Kod | Isim                  | Tur          |
|-----|-----------------------|--------------|
| 102 | Bankalar              | Varlik       |
| 120 | Alicilar              | Varlik       |
| 136 | Diger Alacaklar       | Varlik       |
| 191 | Indirilebilir KDV     | Varlik       |
| 193 | Pesin Odenen Vergiler | Varlik       |
| 320 | Saticilar             | Yukumluluk   |
| 360 | Odenecek Vergi/Fon    | Yukumluluk   |
| 370 | Donem Kari Vergi Kars.| Yukumluluk   |
| 391 | Hesaplanan KDV        | Yukumluluk   |
| 600 | Yurt Ici Satislar     | Gelir        |
| 740 | Hizmet Uretim Mal.    | Gider        |
| 770 | Genel Yonetim Gid.    | Gider        |

---

## Uygulamada Otomatik / Manuel Ayrim

| Islem                        | Kim yapiyor    | Nasil                          |
|------------------------------|----------------|--------------------------------|
| Gelir fisi (600, 391, 360)   | Sistem         | OCR -> AccountingEntry otomatik|
| Gider fisi (770, 191)        | Sistem         | OCR -> AccountingEntry otomatik|
| KDV beyannamesi mahsubu      | Muhasebeci     | Manuel Fis ekler (kdv_beyan)   |
| Stopaj mahsubu               | Muhasebeci     | Manuel Fis ekler (stopaj)      |
| Amortisman                   | Muhasebeci     | Manuel Fis ekler, aylara boler |
