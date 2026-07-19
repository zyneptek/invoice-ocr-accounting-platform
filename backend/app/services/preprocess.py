"""
Fiş fotoğrafı ön işleme (preprocessing) pipeline.

Akış:
  raw JPEG/PNG bytes
    → _auto_orient()          EXIF rotasyonu düzelt
    → _resize_if_needed()     çok büyükse küçült (Vision API limiti)
    → _to_grayscale()         gri tona çevir
    → _denoise()              gürültü gider
    → _deskew()               eğikliği gider (küçük açılar)
    → _perspective_correct()  perspektif çarpıklığını düzelt (kenar algılama)
    → _binarize()             adaptif eşikleme (termal baskı için)
    → _sharpen()              keskinleştir
    → PNG bytes               Vision API'ye gönderilmeye hazır

Entegrasyon (ocr.py):
  Görüntü PNG/JPEG ise ve _is_likely_photo() True dönerse preprocessing çalışır.
  PDF için çalışmaz (pdfminer/PyMuPDF zaten temiz metin/render verir).
"""

import io
import math

import cv2
import numpy as np
from PIL import Image, ImageOps


# ---------------------------------------------------------------------------
# Sabitler
# ---------------------------------------------------------------------------

MAX_LONG_EDGE = 3000   # Vision API önerilen max boyut
MIN_CONTOUR_AREA = 0.10  # görüntü alanının en az %10'u kadar dörtgen → perspektif için


# ---------------------------------------------------------------------------
# Ana giriş noktası
# ---------------------------------------------------------------------------

def preprocess_receipt(image_bytes: bytes) -> bytes:
    """Ham fiş fotoğrafını Vision API için hazırlar.

    Döndürülen değer her zaman PNG formatında bytes'tır.
    Herhangi bir adım başarısız olursa o adım atlanır, pipeline devam eder.
    """
    img = _load(image_bytes)

    img = _auto_orient(image_bytes, img)
    img = _resize_if_needed(img)
    img = _to_grayscale(img)
    img = _denoise(img)
    img = _deskew(img)
    img = _perspective_correct(img)
    img = _binarize(img)
    img = _sharpen(img)

    return _to_png_bytes(img)


def should_preprocess(content_type: str) -> bool:
    """Yalnızca el kamerası/telefon görüntüsü için preprocessing uygula."""
    return content_type in ("image/jpeg", "image/jpg", "image/png")


# ---------------------------------------------------------------------------
# 1. Yükleme
# ---------------------------------------------------------------------------

def _load(image_bytes: bytes) -> np.ndarray:
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Görüntü okunamadı")
    return img


# ---------------------------------------------------------------------------
# 2. EXIF rotasyonu düzelt (telefon fotoğrafları için kritik)
# ---------------------------------------------------------------------------

def _auto_orient(original_bytes: bytes, img: np.ndarray) -> np.ndarray:
    try:
        pil = Image.open(io.BytesIO(original_bytes))
        pil = ImageOps.exif_transpose(pil)
        arr = np.array(pil.convert("RGB"))
        return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    except Exception:
        return img


# ---------------------------------------------------------------------------
# 3. Boyut sınırlama
# ---------------------------------------------------------------------------

def _resize_if_needed(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    long_edge = max(h, w)
    if long_edge <= MAX_LONG_EDGE:
        return img
    scale = MAX_LONG_EDGE / long_edge
    new_w, new_h = int(w * scale), int(h * scale)
    return cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)


# ---------------------------------------------------------------------------
# 4. Gri tona çevirme
# ---------------------------------------------------------------------------

def _to_grayscale(img: np.ndarray) -> np.ndarray:
    if len(img.shape) == 2:
        return img
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


# ---------------------------------------------------------------------------
# 5. Gürültü giderme
# ---------------------------------------------------------------------------

def _denoise(img: np.ndarray) -> np.ndarray:
    # fastNlMeansDenoising: termal baskı beneklerini temizler
    return cv2.fastNlMeansDenoising(img, h=10, templateWindowSize=7, searchWindowSize=21)


# ---------------------------------------------------------------------------
# 6. Eğiklik düzeltme (deskew) — küçük açılar için
# ---------------------------------------------------------------------------

def _deskew(img: np.ndarray) -> np.ndarray:
    try:
        # Kenarları bul
        edges = cv2.Canny(img, 50, 150, apertureSize=3)
        # Hough çizgileri ile baskın açıyı bul
        lines = cv2.HoughLines(edges, 1, np.pi / 180, threshold=100)
        if lines is None:
            return img

        angles = []
        for rho, theta in lines[:, 0]:
            angle = math.degrees(theta) - 90
            if abs(angle) < 45:   # 45°'den büyük açılar perspektif sorunudur, deskew değil
                angles.append(angle)

        if not angles:
            return img

        median_angle = float(np.median(angles))
        if abs(median_angle) < 0.5:   # 0.5°'den küçük açı — düzeltmeye gerek yok
            return img

        h, w = img.shape[:2]
        center = (w // 2, h // 2)
        M = cv2.getRotationMatrix2D(center, median_angle, 1.0)
        rotated = cv2.warpAffine(img, M, (w, h),
                                 flags=cv2.INTER_CUBIC,
                                 borderMode=cv2.BORDER_REPLICATE)
        return rotated
    except Exception:
        return img


# ---------------------------------------------------------------------------
# 7. Perspektif düzeltme — fişin dört köşesini bul, düzleştir
# ---------------------------------------------------------------------------

def _perspective_correct(img: np.ndarray) -> np.ndarray:
    try:
        h, w = img.shape[:2]
        img_area = h * w

        # Kenar tespiti
        blurred = cv2.GaussianBlur(img, (5, 5), 0)
        edges = cv2.Canny(blurred, 30, 120)
        edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)

        # Kontur bul
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return img

        # En büyük dörtgeni bul
        best_quad = None
        best_area = 0

        for cnt in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
            if len(approx) == 4:
                area = cv2.contourArea(approx)
                if area > best_area and area > img_area * MIN_CONTOUR_AREA:
                    best_area = area
                    best_quad = approx

        if best_quad is None:
            return img

        # Köşeleri sırala: sol-üst, sağ-üst, sağ-alt, sol-alt
        pts = best_quad.reshape(4, 2).astype(np.float32)
        rect = _order_points(pts)

        # Hedef boyutu hesapla
        (tl, tr, br, bl) = rect
        width  = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
        height = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))

        if width < 100 or height < 100:
            return img

        dst = np.array([[0, 0], [width - 1, 0],
                        [width - 1, height - 1], [0, height - 1]], dtype=np.float32)
        M = cv2.getPerspectiveTransform(rect, dst)
        warped = cv2.warpPerspective(img, M, (width, height))
        return warped
    except Exception:
        return img


def _order_points(pts: np.ndarray) -> np.ndarray:
    """4 noktayı: sol-üst, sağ-üst, sağ-alt, sol-alt sırasına koy."""
    rect = np.zeros((4, 2), dtype=np.float32)
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]   # sol-üst: en küçük toplam
    rect[2] = pts[np.argmax(s)]   # sağ-alt: en büyük toplam
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]  # sağ-üst: en küçük fark
    rect[3] = pts[np.argmax(diff)]  # sol-alt: en büyük fark
    return rect


# ---------------------------------------------------------------------------
# 8. Binarizasyon — adaptif eşikleme (termal baskı için optimal)
# ---------------------------------------------------------------------------

def _binarize(img: np.ndarray) -> np.ndarray:
    try:
        # OTSU global eşikleme ile dene, sonra adaptif
        _, otsu = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        # Adaptif eşikleme: aydınlatma farklılıklarını tolere eder
        adaptive = cv2.adaptiveThreshold(
            img, 255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            blockSize=15,
            C=10,
        )

        # İkisini birleştir: daha az siyah piksel olan seçim (daha temiz)
        otsu_black = np.sum(otsu == 0)
        adaptive_black = np.sum(adaptive == 0)

        # Fiş metni: siyah piksel oranı %5-%40 arası olmalı
        total = img.shape[0] * img.shape[1]
        for result, black in [(otsu, otsu_black), (adaptive, adaptive_black)]:
            ratio = black / total
            if 0.05 <= ratio <= 0.40:
                return result

        # Her ikisi de makul değilse adaptif kullan
        return adaptive
    except Exception:
        return img


# ---------------------------------------------------------------------------
# 9. Keskinleştirme
# ---------------------------------------------------------------------------

def _sharpen(img: np.ndarray) -> np.ndarray:
    kernel = np.array([
        [ 0, -1,  0],
        [-1,  5, -1],
        [ 0, -1,  0],
    ], dtype=np.float32)
    sharpened = cv2.filter2D(img, -1, kernel)
    # Orijinal ile %70/%30 blend — aşırı keskinleşmeyi önle
    return cv2.addWeighted(sharpened, 0.7, img, 0.3, 0)


# ---------------------------------------------------------------------------
# 10. PNG'ye çevir
# ---------------------------------------------------------------------------

def _to_png_bytes(img: np.ndarray) -> bytes:
    success, buf = cv2.imencode(".png", img)
    if not success:
        raise RuntimeError("PNG encode başarısız")
    return buf.tobytes()
