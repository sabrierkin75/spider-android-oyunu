import re
import os
import cv2
import math
import numpy as np
from PIL import Image

DESTEKLENEN_RESIMLER = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')
DESTEKLENEN_VIDEOLAR = ('.mp4', '.avi', '.mov', '.mkv', '.webm')

def rgb_to_hex(rgb):
    r, g, b = rgb[:3]
    return f"#{r:02X}{g:02X}{b:02X}"

def _hedef_dosyalari_al(kaynak_yol, uzantilar=DESTEKLENEN_RESIMLER):
    """Yol bir dosya ise (üst_klasör, [dosya_adı]), klasör ise (klasör, [dosyalar]) döner."""
    if os.path.isfile(kaynak_yol):
        return os.path.dirname(kaynak_yol), [os.path.basename(kaynak_yol)]
    if os.path.isdir(kaynak_yol):
        dosyalar = [f for f in os.listdir(kaynak_yol) if f.lower().endswith(uzantilar)]
        return kaynak_yol, dosyalar
    return kaynak_yol, []

def guvenli_cikti_klasoru(kaynak_yol, ek_etiket="Sonuclar", ozel_alt_ad=None):
    """Android kök dizin (/storage/emulated/0) izin hatasını önleyerek güvenli çıktı klasörü yolu üretir."""
    norm_yol = os.path.normpath(kaynak_yol)
    ana_dizin = os.path.dirname(norm_yol) if os.path.isfile(norm_yol) else norm_yol
    gercek_dizin = os.path.realpath(ana_dizin)

    if ozel_alt_ad:
        return os.path.join(ana_dizin, ozel_alt_ad)

    kok_mu = (
        ana_dizin in ("/storage/emulated/0", "/sdcard", "/")
        or gercek_dizin in ("/storage/emulated/0", "/sdcard", "/")
        or os.path.dirname(gercek_dizin) in ("/storage/emulated", "/mnt")
    )

    if kok_mu:
        temiz_etiket = ek_etiket.strip("_").capitalize() + "_Sonuclar"
        return os.path.join(ana_dizin, temiz_etiket)

    return f"{ana_dizin}_{ek_etiket.strip('_')}"

def cv2_oku_guvenli(dosya_yolu, flags=cv2.IMREAD_UNCHANGED):
    """Türkçe karakter içeren dosya yollarını OpenCV ile hatasız okur."""
    try:
        veri = np.fromfile(dosya_yolu, dtype=np.uint8)
        return cv2.imdecode(veri, flags)
    except Exception:
        return None

def cv2_yaz_guvenli(dosya_yolu, img):
    """Türkçe karakter içeren dosya yollarına OpenCV ile hatasız kaydeder."""
    try:
        uzanti = os.path.splitext(dosya_yolu)[1] or ".png"
        basarili, tampon = cv2.imencode(uzanti, img)
        if basarili:
            tampon.tofile(dosya_yolu)
            return True
    except Exception:
        pass
    return False

def _kenar_hare_temizle(bgr, alpha, hedef_rgb=None, tiras_px=1):
    """Şeffaf sınırda kalan arka plan renk sızıntısını (halo/fringe) ve yarım pikselleri temizler."""
    kernel = np.ones((3, 3), np.uint8)
    adim = max(0, int(tiras_px))

    if adim > 0:
        ic_maske = cv2.erode(alpha, kernel, iterations=adim)
    else:
        ic_maske = alpha.copy()

    yeni_alpha = np.where(ic_maske > 127, 255, 0).astype(np.uint8)

    temiz_bgr = bgr.copy()
    if hedef_rgb is not None:
        sinir_hatti = cv2.subtract(cv2.dilate(yeni_alpha, kernel, iterations=1), cv2.erode(yeni_alpha, kernel, iterations=1))
        sinir_mask = (sinir_hatti > 0) & (yeni_alpha > 0)

        if np.any(sinir_mask):
            saf_ic = cv2.erode(yeni_alpha, kernel, iterations=2)
            saf_bgr = bgr.copy()
            saf_bgr[saf_ic == 0] = 0
            genis_bgr = cv2.dilate(saf_bgr, kernel, iterations=2)
            gecerli = sinir_mask & (np.sum(genis_bgr, axis=2) > 0)
            temiz_bgr[gecerli] = genis_bgr[gecerli]

    return temiz_bgr, yeni_alpha

def _zemin_gucu_hesapla(bgr, hedef_renk):
    """Seçilen hedef renge yakınlığı ve baskın renk kanalı gücünü (0..255) hesaplar."""
    hr, hg, hb = [float(c) for c in hedef_renk[:3]]
    b, g, r = cv2.split(bgr.astype(np.float32))

    renk_farki = np.sqrt((r - hr) ** 2 + (g - hg) ** 2 + (b - hb) ** 2)
    renk_yakinligi = np.clip(255.0 - (renk_farki * 0.65), 0, 255)

    if hr >= hg and hr >= hb and (hr - min(hg, hb)) > 25:
        kanal_baskinlik = np.clip(r - np.maximum(g, b * 0.85), 0, 255) * 1.4
    elif hg >= hr and hg >= hb and (hg - min(hr, hb)) > 25:
        kanal_baskinlik = np.clip(g - np.maximum(r, b * 0.85), 0, 255) * 1.4
    elif hb >= hr and hb >= hg and (hb - min(hr, hg)) > 25:
        kanal_baskinlik = np.clip(b - np.maximum(r, g * 0.85), 0, 255) * 1.4
    else:
        kanal_baskinlik = np.max(bgr.astype(np.float32), axis=2) * 0.85

    return np.maximum(renk_yakinligi, kanal_baskinlik)


def _despill_kenar_yansima_temizle(bgr, alfa, hedef_renk):
    """Yarı şeffaf kenarlarda kalan arka plan renk yansımasını (yeşil/mavi/kırmızı halo) nötrleştirir."""
    hr, hg, hb = [float(c) for c in hedef_renk[:3]]
    if max(hr, hg, hb) - min(hr, hg, hb) <= 25:
        return bgr

    yansima_mask = (alfa > 0) & (alfa < 245)
    if not np.any(yansima_mask):
        return bgr

    sonuc = bgr.astype(np.float32)
    b, g, r = sonuc[:, :, 0], sonuc[:, :, 1], sonuc[:, :, 2]

    if hg >= hr and hg >= hb:
        g[yansima_mask] = np.minimum(g[yansima_mask], np.maximum(r[yansima_mask], b[yansima_mask]))
    elif hb >= hr and hb >= hg:
        b[yansima_mask] = np.minimum(b[yansima_mask], np.maximum(r[yansima_mask], g[yansima_mask]))
    elif hr >= hg and hr >= hb:
        r[yansima_mask] = np.minimum(r[yansima_mask], np.maximum(g[yansima_mask], b[yansima_mask]))

    return np.clip(sonuc, 0, 255).astype(np.uint8)


def resim_parlayan_nesne_seffaf_yap(dosya_yolu, kayit_klasoru, hedef_renk=(0, 140, 255), esik=35, yumusatma=45, log_cb=print, tiras_px=1):
    """Karanlık zeminde parlayan nesneleri seçilen renge duyarlı olarak ince damarları koruyarak şeffaflaştırır."""
    try:
        resim = cv2_oku_guvenli(dosya_yolu, cv2.IMREAD_UNCHANGED)
        if resim is None:
            return False

        if resim.ndim == 2:
            bgr = cv2.cvtColor(resim, cv2.COLOR_GRAY2BGR)
        elif resim.ndim == 3 and resim.shape[-1] == 4:
            bgr = resim[:, :, :3]
        else:
            bgr = resim

        ham_alfa = _zemin_gucu_hesapla(bgr, hedef_renk)

        bolen = max(1.0, (255.0 - float(esik) - float(yumusatma)))
        alfa = (ham_alfa - float(esik)) * (255.0 / bolen)
        alfa = np.clip(alfa, 0, 255).astype(np.uint8)

        _, ikili_maske = cv2.threshold(alfa, 25, 255, cv2.THRESH_BINARY)
        cekirdek_bagla = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
        birlesik_maske = cv2.morphologyEx(ikili_maske, cv2.MORPH_CLOSE, cekirdek_bagla)

        konturlar, _ = cv2.findContours(birlesik_maske, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if konturlar:
            en_buyuk_kontur = max(konturlar, key=cv2.contourArea)
            guvenli_alan = np.zeros_like(alfa)
            cv2.drawContours(guvenli_alan, [en_buyuk_kontur], -1, 255, thickness=cv2.FILLED)

            cekirdek_genislet = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))
            guvenli_alan = cv2.dilate(guvenli_alan, cekirdek_genislet, iterations=1)
            guvenli_alan = cv2.GaussianBlur(guvenli_alan, (15, 15), 0)
            alfa = cv2.bitwise_and(alfa, guvenli_alan)

        adim = max(0, int(tiras_px))
        if adim > 0:
            _, kati_maske = cv2.threshold(alfa, 140, 255, cv2.THRESH_BINARY)
            koruma_cekirdek = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
            kalin_govde = cv2.morphologyEx(kati_maske, cv2.MORPH_OPEN, koruma_cekirdek)
            kalin_govde = cv2.dilate(kalin_govde, koruma_cekirdek, iterations=1)

            boyut = adim * 2 + 1
            cekirdek_tiras = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (boyut, boyut))
            tirasli_alfa = cv2.erode(alfa, cekirdek_tiras, iterations=1)
            alfa = np.where(kalin_govde > 0, tirasli_alfa, alfa).astype(np.uint8)

        alfa = cv2.GaussianBlur(alfa, (3, 3), 0)
        son_resim = cv2.merge([bgr[:, :, 0], bgr[:, :, 1], bgr[:, :, 2], alfa])

        dosya_adi, _ = os.path.splitext(os.path.basename(dosya_yolu))
        cv2_yaz_guvenli(os.path.join(kayit_klasoru, f"{dosya_adi}_seffaf.png"), son_resim)
        log_cb(f" — Parlayan Nesne Şeffaflaştırıldı: {os.path.basename(dosya_yolu)}")
        return True
    except Exception as e:
        log_cb(f" — Hata ({os.path.basename(dosya_yolu)}): {e}")
        return False


def resim_parlayan_arka_plan_seffaf_yap(dosya_yolu, kayit_klasoru, hedef_renk=(0, 255, 0), esik=35, yumusatma=45, log_cb=print, tiras_px=1):
    """Seçilen renge ve parlaklığa göre yumuşak geçişle arka planı şeffaflaştırıp ön nesneyi despill ile korur."""
    try:
        resim = cv2_oku_guvenli(dosya_yolu, cv2.IMREAD_UNCHANGED)
        if resim is None:
            return False

        if resim.ndim == 2:
            bgr = cv2.cvtColor(resim, cv2.COLOR_GRAY2BGR)
        elif resim.ndim == 3 and resim.shape[-1] == 4:
            bgr = resim[:, :, :3]
        else:
            bgr = resim

        ham_zemin_gucu = _zemin_gucu_hesapla(bgr, hedef_renk)

        bolen = max(1.0, (255.0 - float(esik) - float(yumusatma)))
        arka_plan_alfa = (ham_zemin_gucu - float(esik)) * (255.0 / bolen)
        arka_plan_alfa = np.clip(arka_plan_alfa, 0, 255).astype(np.uint8)

        alfa = 255 - arka_plan_alfa

        _, ikili_maske = cv2.threshold(alfa, 25, 255, cv2.THRESH_BINARY)
        cekirdek_bagla = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
        birlesik_maske = cv2.morphologyEx(ikili_maske, cv2.MORPH_CLOSE, cekirdek_bagla)

        konturlar, _ = cv2.findContours(birlesik_maske, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if konturlar:
            en_buyuk_kontur = max(konturlar, key=cv2.contourArea)
            guvenli_alan = np.zeros_like(alfa)
            cv2.drawContours(guvenli_alan, [en_buyuk_kontur], -1, 255, thickness=cv2.FILLED)

            cekirdek_genislet = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))
            guvenli_alan = cv2.dilate(guvenli_alan, cekirdek_genislet, iterations=1)
            guvenli_alan = cv2.GaussianBlur(guvenli_alan, (15, 15), 0)
            alfa = cv2.bitwise_and(alfa, guvenli_alan)

        adim = max(0, int(tiras_px))
        if adim > 0:
            _, kati_maske = cv2.threshold(alfa, 140, 255, cv2.THRESH_BINARY)
            koruma_cekirdek = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
            kalin_govde = cv2.morphologyEx(kati_maske, cv2.MORPH_OPEN, koruma_cekirdek)
            kalin_govde = cv2.dilate(kalin_govde, koruma_cekirdek, iterations=1)

            boyut = adim * 2 + 1
            cekirdek_tiras = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (boyut, boyut))
            tirasli_alfa = cv2.erode(alfa, cekirdek_tiras, iterations=1)
            alfa = np.where(kalin_govde > 0, tirasli_alfa, alfa).astype(np.uint8)

        alfa = cv2.GaussianBlur(alfa, (3, 3), 0)
        temiz_bgr = _despill_kenar_yansima_temizle(bgr, alfa, hedef_renk)
        son_resim = cv2.merge([temiz_bgr[:, :, 0], temiz_bgr[:, :, 1], temiz_bgr[:, :, 2], alfa])

        dosya_adi, _ = os.path.splitext(os.path.basename(dosya_yolu))
        cv2_yaz_guvenli(os.path.join(kayit_klasoru, f"{dosya_adi}_seffaf.png"), son_resim)
        log_cb(f" — Renk Duyarlı Ters Biyolüminesans Tamamlandı: {os.path.basename(dosya_yolu)}")
        return True
    except Exception as e:
        log_cb(f" — Hata ({os.path.basename(dosya_yolu)}): {e}")
        return False

def resim_rengini_seffaf_yap_akilli(dosya_yolu, hedef_renk, kayit_klasoru, tolerans=30, mod="sel", log_cb=print, tiras_px=1):
    try:
        hr, hg, hb = hedef_renk
        resim = cv2_oku_guvenli(dosya_yolu, cv2.IMREAD_UNCHANGED)
        if resim is None:
            return False

        if resim.ndim == 2:
            bgr = cv2.cvtColor(resim, cv2.COLOR_GRAY2BGR)
            alpha = np.ones((resim.shape[0], resim.shape[1]), dtype=np.uint8) * 255
        elif resim.ndim == 3 and resim.shape[-1] == 3:
            bgr = resim
            alpha = np.ones((resim.shape[0], resim.shape[1]), dtype=np.uint8) * 255
        else:
            bgr = resim[:, :, :3]
            alpha = resim[:, :, 3]

        if mod == "sel":
            h, w = bgr.shape[:2]
            mask = np.zeros((h + 2, w + 2), np.uint8)
            yeni_alpha = alpha.copy()
            calisma_bgr = bgr.copy()
            dolgu_rengi = (255, 255, 255) if (hr == 0 and hg == 0 and hb == 0) else (0, 0, 0)

            kenar_noktalari = []
            for x in range(0, w, max(1, w // 40)):
                kenar_noktalari.extend([(x, 0), (x, h - 1)])
            for y in range(0, h, max(1, h // 40)):
                kenar_noktalari.extend([(0, y), (w - 1, y)])

            esik = 0 if tolerans == 0 else tolerans + 12
            for kx, ky in kenar_noktalari:
                if mask[ky + 1, kx + 1] == 0:
                    pb, pg, pr = calisma_bgr[ky, kx]
                    if abs(int(pb) - hb) <= esik and abs(int(pg) - hg) <= esik and abs(int(pr) - hr) <= esik:
                        cv2.floodFill(
                            calisma_bgr, mask, (kx, ky), dolgu_rengi,
                            (tolerans, tolerans, tolerans),
                            (tolerans, tolerans, tolerans)
                        )
            yeni_alpha[mask[1:-1, 1:-1] != 0] = 0
            alpha = yeni_alpha
        else:
            renk_mesafesi = np.sqrt(
                (bgr[:, :, 2].astype(np.float32) - hr) ** 2 +
                (bgr[:, :, 1].astype(np.float32) - hg) ** 2 +
                (bgr[:, :, 0].astype(np.float32) - hb) ** 2
            )
            alpha[renk_mesafesi <= tolerans] = 0

        temiz_bgr, keskin_alpha = _kenar_hare_temizle(bgr, alpha, hedef_rgb=hedef_renk, tiras_px=tiras_px)

        son_resim = cv2.merge([temiz_bgr[:, :, 0], temiz_bgr[:, :, 1], temiz_bgr[:, :, 2], keskin_alpha])
        dosya_adi, _ = os.path.splitext(os.path.basename(dosya_yolu))
        cv2_yaz_guvenli(os.path.join(kayit_klasoru, f"{dosya_adi}_seffaf.png"), son_resim)
        log_cb(f" — Keskin Şeffaflaştırıldı: {os.path.basename(dosya_yolu)}")
        return True
    except Exception as e:
        log_cb(f" — Hata ({os.path.basename(dosya_yolu)}): {e}")
        return False
def resim_arka_planini_otomatik_sil_opencv(dosya_yolu, kayit_klasoru, log_cb=print, tiras_px=1):
    try:
        img = cv2_oku_guvenli(dosya_yolu, cv2.IMREAD_UNCHANGED)
        if img is None:
            return False
        bgr = img[:, :, :3] if (len(img.shape) == 3 and img.shape[2] == 4) else img
        h, w = bgr.shape[:2]
        maske = np.zeros((h, w), np.uint8)
        bgdModel = np.zeros((1, 65), np.float64)
        fgdModel = np.zeros((1, 65), np.float64)
        emniyet = (4, 4, max(1, w - 8), max(1, h - 8))

        cv2.grabCut(bgr, maske, emniyet, bgdModel, fgdModel, 7, cv2.GC_INIT_WITH_RECT)
        ham_alpha = np.where((maske == 2) | (maske == 0), 0, 255).astype(np.uint8)

        kose_bgr = bgr[0, 0]
        kose_rgb = (int(kose_bgr[2]), int(kose_bgr[1]), int(kose_bgr[0]))
        temiz_bgr, keskin_alpha = _kenar_hare_temizle(bgr, ham_alpha, hedef_rgb=kose_rgb, tiras_px=tiras_px)

        son_resim = cv2.merge([temiz_bgr[:, :, 0], temiz_bgr[:, :, 1], temiz_bgr[:, :, 2], keskin_alpha])
        dosya_adi, _ = os.path.splitext(os.path.basename(dosya_yolu))
        cv2_yaz_guvenli(os.path.join(kayit_klasoru, f"{dosya_adi}_keskin_seffaf.png"), son_resim)
        log_cb(f" — Keskin Otomatik Silindi: {os.path.basename(dosya_yolu)}")
        return True
    except Exception as e:
        log_cb(f" — Hata ({os.path.basename(dosya_yolu)}): {e}")
        return False

def akilli_isaretli_kesim(img_bgra, koru_maske=None, sil_maske=None, tiras_px=0):
    """
    Kırmızı işaretlemeye gerek kalmadan, yalnızca Yeşil (koru_maske) işaretlenen
    bölgeyi ve şekil sınırlarını koruyup dışındaki her yeri otomatik siler.
    """
    bgr = img_bgra[:, :, :3].copy()
    h, w = bgr.shape[:2]

    koru_var = koru_maske is not None and np.any(koru_maske > 0)
    sil_var = sil_maske is not None and np.any(sil_maske > 0)

    if not koru_var:
        return img_bgra.copy()

    yumusak_bgr = cv2.bilateralFilter(bgr, d=5, sigmaColor=45, sigmaSpace=45)
    gc_maske = np.full((h, w), cv2.GC_BGD, dtype=np.uint8)

    genis_alan = cv2.dilate(koru_maske, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)), iterations=1)
    gc_maske[genis_alan > 0] = cv2.GC_PR_FGD
    gc_maske[koru_maske > 0] = cv2.GC_FGD

    if sil_var:
        gc_maske[sil_maske > 0] = cv2.GC_BGD

    bgdModel = np.zeros((1, 65), np.float64)
    fgdModel = np.zeros((1, 65), np.float64)

    try:
        cv2.grabCut(yumusak_bgr, gc_maske, None, bgdModel, fgdModel, 8, cv2.GC_INIT_WITH_MASK)
    except Exception:
        pass

    sekil_maske = np.where((gc_maske == cv2.GC_FGD) | (gc_maske == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)

    num_labels, labels = cv2.connectedComponents(sekil_maske)
    temas_edenler = np.unique(labels[koru_maske > 0])
    temiz_sekil = np.zeros_like(sekil_maske)
    for lbl in temas_edenler:
        if lbl > 0:
            temiz_sekil[labels == lbl] = 255

    if np.any(temiz_sekil > 0):
        sekil_maske = temiz_sekil

    sekil_maske[koru_maske > 0] = 255
    if sil_var:
        sekil_maske[sil_maske > 0] = 0

    yumusak_alpha = cv2.GaussianBlur(sekil_maske, (3, 3), 0)
    return cv2.merge([bgr[:, :, 0], bgr[:, :, 1], bgr[:, :, 2], yumusak_alpha])

def dosya_isimlerini_temizle(hedef_dizin, silinecek_metin, log_cb=print):
    if os.path.isfile(hedef_dizin):
        hedef_dizin, dosyalar = os.path.dirname(hedef_dizin), [os.path.basename(hedef_dizin)]
    else:
        dosyalar = os.listdir(hedef_dizin)
    degisen = 0
    for dosya_adi in dosyalar:
        tam_eski = os.path.join(hedef_dizin, dosya_adi)
        if os.path.isfile(tam_eski) and silinecek_metin in dosya_adi:
            ad_kismi, uzanti = os.path.splitext(dosya_adi)
            yeni_ad = ad_kismi.replace(silinecek_metin, "")
            tam_yeni = os.path.join(hedef_dizin, f"{yeni_ad}{uzanti}")
            sayac = 1
            while os.path.exists(tam_yeni):
                tam_yeni = os.path.join(hedef_dizin, f"{yeni_ad}_{sayac}{uzanti}")
                sayac += 1
            os.rename(tam_eski, tam_yeni)
            log_cb(f" — {dosya_adi} -> {os.path.basename(tam_yeni)}")
            degisen += 1
    return degisen

def dinamik_kareleri_kirp(hedef_dizin, cikis_klasoru, miktarlar, log_cb=print):
    os.makedirs(cikis_klasoru, exist_ok=True)
    hedef_dizin, dosyalar = _hedef_dosyalari_al(hedef_dizin)
    sayac = 0
    for dosya in dosyalar:
        resim = cv2_oku_guvenli(os.path.join(hedef_dizin, dosya), cv2.IMREAD_UNCHANGED)
        if resim is None:
            continue
        h, w = resim.shape[:2]
        ust = miktarlar.get(1, 0)
        alt = h - miktarlar.get(2, 0)
        sol = miktarlar.get(3, 0)
        sag = w - miktarlar.get(4, 0)
        if sag <= sol or alt <= ust:
            log_cb(f" — Atlandı (kırpma boyutu resimden büyük): {dosya}")
            continue
        cv2_yaz_guvenli(os.path.join(cikis_klasoru, dosya), resim[ust:alt, sol:sag])
        log_cb(f" — Kırpıldı: {dosya}")
        sayac += 1
    log_cb(f"TAMAMLANDI! {sayac} dosya '{os.path.basename(cikis_klasoru)}' klasörüne kaydedildi.")

def toplu_dondur_ve_aynala(hedef_dizin, action, log_cb=print):
    hedef_dizin, dosyalar = _hedef_dosyalari_al(hedef_dizin)
    for dosya in dosyalar:
        path = os.path.join(hedef_dizin, dosya)
        img = cv2_oku_guvenli(path, cv2.IMREAD_UNCHANGED)
        if img is None:
            continue
        if action == '1': img = cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)
        elif action == '2': img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
        elif action == '3': img = cv2.rotate(img, cv2.ROTATE_180)
        elif action == '4': img = cv2.flip(img, 1)
        elif action == '5': img = cv2.flip(img, 0)
        cv2_yaz_guvenli(path, img)
        log_cb(f" — Dönüştürüldü: {dosya}")

def roket_merkezini_bul(img_np, govde_rgb, kanat_rgb):
    if img_np is None or len(img_np.shape) < 3:
        return None
    if img_np.shape[2] == 4:
        alpha = img_np[:, :, 3]
        bgr = img_np[:, :, :3]
    else:
        alpha = np.ones((img_np.shape[0], img_np.shape[1]), dtype=np.uint8) * 255
        bgr = img_np

    b, g, r = bgr[:, :, 0], bgr[:, :, 1], bgr[:, :, 2]
    gr, gg, gb = govde_rgb[:3]
    kr, kg, kb = kanat_rgb[:3]
    govde_m = (np.abs(r.astype(int) - gr) < 35) & (np.abs(g.astype(int) - gg) < 35) & (np.abs(b.astype(int) - gb) < 35)
    kanat_m = (np.abs(r.astype(int) - kr) < 35) & (np.abs(g.astype(int) - kg) < 35) & (np.abs(b.astype(int) - kb) < 35)
    uygun = np.where((alpha > 50) & (govde_m | kanat_m))
    if uygun[0].size > 0:
        return int(np.mean(uygun[1])), int(np.mean(uygun[0]))
    if img_np.shape[2] == 4:
        coords = np.argwhere(alpha > 10)
        if coords.size > 0:
            return int(np.mean(coords[:, 1])), int(np.mean(coords[:, 0]))
    return None


def _bgra_roket_ortala(bgra, govde_rgb, kanat_rgb, tuval_boyutu):
    tw, th = tuval_boyutu
    merkez = roket_merkezini_bul(bgra, govde_rgb, kanat_rgb)
    if merkez:
        dx = (tw // 2) - merkez[0]
        dy = (th // 2) - merkez[1]
        M = np.float32([[1, 0, dx], [0, 1, dy]])
        return cv2.warpAffine(
            bgra, M, (tw, th),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0, 0)
        ), True
    return bgra, False


def resimleri_roket_merkezle(kaynak_yol, cikis_klasoru, govde_rgb, kanat_rgb, tuval_boyutu=(600, 600), log_cb=print):
    """Tek bir resmi veya klasördeki resimleri seçilen renklere göre tuval merkezine hizalar."""
    os.makedirs(cikis_klasoru, exist_ok=True)
    dizin, dosyalar = _hedef_dosyalari_al(kaynak_yol, DESTEKLENEN_RESIMLER)
    dosyalar.sort(key=lambda m: [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', m)])
    if not dosyalar:
        log_cb(" — İşlenecek uygun resim bulunamadı.")
        return 0

    sayac = 0
    for dosya in dosyalar:
        img = cv2_oku_guvenli(os.path.join(dizin, dosya), cv2.IMREAD_UNCHANGED)
        if img is None:
            continue
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
        elif img.shape[2] == 3:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)

        ortali, bulundu = _bgra_roket_ortala(img, govde_rgb, kanat_rgb, tuval_boyutu)
        ad_kok, _ = os.path.splitext(dosya)
        onek = "sabit_" if bulundu else "bos_"
        cv2_yaz_guvenli(os.path.join(cikis_klasoru, f"{onek}{ad_kok}.png"), ortali)
        log_cb(f" — {'Ortalandı' if bulundu else 'Renk bulunamadı (ham kaydedildi)'}: {dosya}")
        sayac += 1

    log_cb(f"TAMAMLANDI! Toplam {sayac} kare '{os.path.basename(cikis_klasoru)}' klasörüne kaydedildi.")
    return sayac


def roket_onizleme_kareleri_uret(kaynak_yol, govde_rgb, kanat_rgb, tuval_boyutu=(600, 600)):
    """GIF, tek resim veya klasör için canlı önizleme oynatıcısına uygun RGBA kare listesi üretir."""
    kareler_rgba = []

    def _ekle_bgra(bgra):
        ortali, _ = _bgra_roket_ortala(bgra, govde_rgb, kanat_rgb, tuval_boyutu)
        if max(ortali.shape[:2]) > 512:
            olcek = 512.0 / float(max(ortali.shape[:2]))
            ortali = cv2.resize(
                ortali,
                (max(16, int(ortali.shape[1] * olcek)), max(16, int(ortali.shape[0] * olcek))),
                interpolation=cv2.INTER_AREA
            )
        rgba = cv2.cvtColor(ortali, cv2.COLOR_BGRA2RGBA)
        kareler_rgba.append(cv2.flip(rgba, 0))

    if os.path.isfile(kaynak_yol) and kaynak_yol.lower().endswith(".gif"):
        gif_img = Image.open(kaynak_yol)
        while True:
            k_rgba = gif_img.convert("RGBA")
            bgra = cv2.cvtColor(np.array(k_rgba), cv2.COLOR_RGBA2BGRA)
            _ekle_bgra(bgra)
            try:
                gif_img.seek(gif_img.tell() + 1)
            except EOFError:
                break
    else:
        dizin, dosyalar = _hedef_dosyalari_al(kaynak_yol, DESTEKLENEN_RESIMLER)
        dosyalar.sort(key=lambda m: [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', m)])
        for dosya in dosyalar[:60]:
            img = cv2_oku_guvenli(os.path.join(dizin, dosya), cv2.IMREAD_UNCHANGED)
            if img is None:
                continue
            if img.ndim == 2:
                img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
            elif img.shape[2] == 3:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
            _ekle_bgra(img)

    return kareler_rgba

def gif_karelerini_ayir_ve_merkezle(gif_yolu, cikis_klasoru, odakli=False, govde_rgb=None, kanat_rgb=None, tuval_boyutu=(600, 600), log_cb=print):
    os.makedirs(cikis_klasoru, exist_ok=True)
    gif_img = Image.open(gif_yolu)
    kare_no = 0
    tw, th = tuval_boyutu
    while True:
        kare_rgba = Image.new("RGBA", gif_img.size)
        kare_rgba.paste(gif_img.convert("RGBA"))
        frame_bgra = cv2.cvtColor(np.array(kare_rgba), cv2.COLOR_RGBA2BGRA)
        if odakli and govde_rgb and kanat_rgb:
            merkez = roket_merkezini_bul(frame_bgra, govde_rgb, kanat_rgb)
            if merkez:
                dx = (tw // 2) - merkez[0]
                dy = (th // 2) - merkez[1]
                M = np.float32([[1, 0, dx], [0, 1, dy]])
                yeni_tuval = cv2.warpAffine(frame_bgra, M, (tw, th), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
                cv2_yaz_guvenli(os.path.join(cikis_klasoru, f"sabit_kare_{kare_no}.png"), yeni_tuval)
            else:
                cv2_yaz_guvenli(os.path.join(cikis_klasoru, f"bos_kare_{kare_no}.png"), frame_bgra)
        else:
            cv2_yaz_guvenli(os.path.join(cikis_klasoru, f"kare_{kare_no}.png"), frame_bgra)
        log_cb(f"— Kare {kare_no} işlendi.")
        kare_no += 1
        try:
            gif_img.seek(gif_img.tell() + 1)
        except EOFError:
            break
    log_cb(f"— Toplam {kare_no} kare aktarıldı.")
    
def maske_ve_duz_renk_uret(hedef_dizin, secilen_rgb, log_cb=print):
    hedef_dizin, dosyalar = _hedef_dosyalari_al(hedef_dizin)
    r, g, b = secilen_rgb[:3]
    secilen_bgr = [b, g, r]
    hex_adi = f"{r:02x}{g:02x}{b:02x}"
    for dosya in dosyalar:
        if f"_{hex_adi}" in dosya or "_m." in dosya:
            continue
        resim = cv2_oku_guvenli(os.path.join(hedef_dizin, dosya), cv2.IMREAD_UNCHANGED)
        if resim is None:
            continue
        if resim.ndim == 2:
            bgr = cv2.cvtColor(resim, cv2.COLOR_GRAY2BGR)
            alpha = np.ones(resim.shape[:2], dtype=np.uint8) * 255
        elif resim.shape[2] == 4:
            bgr, alpha = resim[:, :, :3], resim[:, :, 3]
        else:
            bgr, alpha = resim, np.ones(resim.shape[:2], dtype=np.uint8) * 255
        dosya_adi, uzanti = os.path.splitext(dosya)
        _, maske = cv2.threshold(alpha, 1, 255, cv2.THRESH_BINARY)
        cv2_yaz_guvenli(os.path.join(hedef_dizin, f"{dosya_adi}_m{uzanti}"), maske)
        b_arka = np.zeros_like(bgr, dtype=np.uint8)
        b_arka[:] = secilen_bgr
        maske_3k = cv2.merge([maske, maske, maske])
        cv2_yaz_guvenli(os.path.join(hedef_dizin, f"{dosya_adi}_{hex_adi}{uzanti}"), np.where(maske_3k == 255, bgr, b_arka))
        log_cb(f" — Maskelendi: {dosya}")

def toplu_resimden_gif_uret(hedef_dizin, cikis_gif_adi, kare_hizi_ms=100, sonsuz_dongu=True, log_cb=print):
    dosyalar = [f for f in os.listdir(hedef_dizin) if f.lower().endswith(DESTEKLENEN_RESIMLER)]
    if not dosyalar:
        log_cb(" — Klasörde resim bulunamadı.")
        return False
    dosyalar.sort(key=lambda m: [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', m)])
    kareler = []
    for d in dosyalar:
        try:
            kareler.append(Image.open(os.path.join(hedef_dizin, d)).convert("RGBA"))
        except Exception as e:
            log_cb(f" — {d} atlandı: {e}")
    if not kareler:
        return False
    cikis_yolu = os.path.join(hedef_dizin, f"{cikis_gif_adi}.gif")
    sayac = 1
    while os.path.exists(cikis_yolu):
        cikis_yolu = os.path.join(hedef_dizin, f"{cikis_gif_adi}_{sayac}.gif")
        sayac += 1
    kareler[0].save(cikis_yolu, save_all=True, append_images=kareler[1:], duration=kare_hizi_ms, loop=0 if sonsuz_dongu else 1, disposal=2)
    log_cb(f" — GIF Üretildi: {os.path.basename(cikis_yolu)}")
    return True

def resimleri_orantili_boyutlandir(hedef_dizin, cikis_klasoru, yeni_genislik=None, yeni_yukseklik=None, yuzde_oran=None, log_cb=print):
    os.makedirs(cikis_klasoru, exist_ok=True)
    hedef_dizin, dosyalar = _hedef_dosyalari_al(hedef_dizin)
    for dosya in dosyalar:
        img = cv2_oku_guvenli(os.path.join(hedef_dizin, dosya), cv2.IMREAD_UNCHANGED)
        if img is None:
            continue
        y, g = img.shape[:2]
        if yuzde_oran:
            h_g, h_y = int(g * yuzde_oran), int(y * yuzde_oran)
        elif yeni_genislik:
            h_g, h_y = yeni_genislik, int(y * (yeni_genislik / float(g)))
        elif yeni_yukseklik:
            h_g, h_y = int(g * (yeni_yukseklik / float(y))), yeni_yukseklik
        else:
            continue
        if h_g <= 0 or h_y <= 0:
            continue
        interp = cv2.INTER_AREA if (h_g < g) else cv2.INTER_CUBIC
        cv2_yaz_guvenli(os.path.join(cikis_klasoru, dosya), cv2.resize(img, (h_g, h_y), interpolation=interp))
        log_cb(f" — Boyutlandırıldı: {dosya} -> {h_g}x{h_y}")

def tuval_boyutunu_genislet_gelismis(hedef_dizin, cikis_klasoru, mod="kenar", miktarlar=None, hedef_w=None, hedef_h=None, hiza=5, dolgu_tipi="sabit", arka_plan_bgra=(0, 0, 0, 0), log_cb=print):
    os.makedirs(cikis_klasoru, exist_ok=True)
    hedef_dizin, dosyalar = _hedef_dosyalari_al(hedef_dizin)
    for dosya in dosyalar:
        img = cv2_oku_guvenli(os.path.join(hedef_dizin, dosya), cv2.IMREAD_UNCHANGED)
        if img is None:
            continue
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
        elif img.ndim == 3 and img.shape[-1] == 3:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
        h, w = img.shape[:2]
        ust = alt = sol = sag = 0
        if mod == "kenar":
            ust = miktarlar.get(1, 0)
            alt = miktarlar.get(2, 0)
            sol = miktarlar.get(3, 0)
            sag = miktarlar.get(4, 0)
        else:
            fw, fh = max(0, hedef_w - w), max(0, hedef_h - h)
            if hiza in (1, 4, 7):
                sol, sag = 0, fw
            elif hiza in (2, 5, 8):
                sol, sag = fw // 2, fw - (fw // 2)
            elif hiza in (3, 6, 9):
                sol, sag = fw, 0
            if hiza in (1, 2, 3):
                ust, alt = 0, fh
            elif hiza in (4, 5, 6):
                ust, alt = fh // 2, fh - (fh // 2)
            elif hiza in (7, 8, 9):
                ust, alt = fh, 0

        b_type = cv2.BORDER_REPLICATE if dolgu_tipi == "uzat" else (cv2.BORDER_REFLECT_101 if dolgu_tipi == "yansit" else cv2.BORDER_CONSTANT)
        genis = cv2.copyMakeBorder(img, ust, alt, sol, sag, borderType=b_type, value=arka_plan_bgra)
        ad, uz = os.path.splitext(dosya)
        hedef_uz = ".png" if (dolgu_tipi == "sabit" and arka_plan_bgra[3] == 0) else uz
        cv2_yaz_guvenli(os.path.join(cikis_klasoru, f"{ad}{hedef_uz}"), genis)
        log_cb(f" — Kanvas Hazır: {dosya}")

def video_bilgisi_al(video_yolu):
    """Videonun FPS, toplam kare ve süre bilgisini hızlıca okur."""
    if not video_yolu or not os.path.exists(video_yolu):
        return ""
    try:
        cap = cv2.VideoCapture(video_yolu)
        if cap.isOpened():
            fps = cap.get(cv2.CAP_PROP_FPS)
            toplam = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            cap.release()
            if fps and fps > 0 and not math.isnan(fps):
                sure = (toplam / fps) if toplam > 0 else 0
                if toplam > 0:
                    return f"{fps:.1f} FPS | {toplam} Kare | {sure:.1f} sn"
                return f"{fps:.1f} FPS"
    except Exception:
        pass

    try:
        from jnius import autoclass
        Build_VERSION = autoclass("android.os.Build$VERSION")
        MediaMetadataRetriever = autoclass("android.media.MediaMetadataRetriever")
        retriever = MediaMetadataRetriever()
        retriever.setDataSource(video_yolu)

        sure_str = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)
        sure_ms = int(sure_str) if sure_str else 0

        toplam_kare = 0
        if Build_VERSION.SDK_INT >= 28:
            kare_str = retriever.extractMetadata(32)
            if kare_str and int(kare_str) > 0:
                toplam_kare = int(kare_str)

        retriever.release()

        if toplam_kare > 0 and sure_ms > 0:
            fps = toplam_kare / (sure_ms / 1000.0)
            return f"{fps:.1f} FPS | {toplam_kare} Kare | {sure_ms/1000:.1f} sn"
        elif sure_ms > 0:
            return f"~30.0 FPS | {sure_ms/1000:.1f} sn"
    except Exception:
        pass

    return ""
def videoyu_png_karelerine_ayir(video_yolu, cikis_klasoru, mod="tum", deger=1, log_cb=print):
    """Renk kanallarını (RGB/BGR) bozmadan videoyu PNG karelerine ayırır."""
    os.makedirs(cikis_klasoru, exist_ok=True)
    if not os.path.exists(video_yolu):
        log_cb(f"HATA: Video bulunamadı -> {video_yolu}")
        return

    try:
        from jnius import autoclass
        Build_VERSION = autoclass("android.os.Build$VERSION")
        sdk = Build_VERSION.SDK_INT

        MediaMetadataRetriever = autoclass("android.media.MediaMetadataRetriever")
        CompressFormat = autoclass("android.graphics.Bitmap$CompressFormat")
        FileOutputStream = autoclass("java.io.FileOutputStream")

        retriever = MediaMetadataRetriever()
        retriever.setDataSource(video_yolu)

        sure_str = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)
        sure_ms = int(sure_str) if sure_str else 0
        if sure_ms <= 0:
            retriever.release()
            log_cb("HATA: Video süresi okunamadı.")
            return

        toplam_kare = 0
        if sdk >= 28:
            try:
                kare_str = retriever.extractMetadata(32)
                if kare_str and int(kare_str) > 0:
                    toplam_kare = int(kare_str)
            except Exception:
                toplam_kare = 0

        kaydedilen = 0

        if toplam_kare > 0 and sure_ms > 0:
            gercek_fps = toplam_kare / (sure_ms / 1000.0)
            if mod == "tum":
                adim_kare = 1
            elif mod == "fps":
                adim_kare = max(1, int(round(gercek_fps / max(0.1, float(deger)))))
            elif mod == "saniye":
                adim_kare = max(1, int(round(gercek_fps * max(0.1, float(deger)))))
            else:
                adim_kare = max(1, int(round(float(deger))))

            log_cb(f"Android Çözücü: {toplam_kare} kare ({gercek_fps:.1f} FPS) | Her {adim_kare} karede 1 alınıyor...")

            for idx in range(0, toplam_kare, adim_kare):
                bmp = retriever.getFrameAtIndex(idx)
                if bmp is not None:
                    hedef_dosya = os.path.join(cikis_klasoru, f"kare_{kaydedilen:04d}.png")
                    fos = FileOutputStream(hedef_dosya)
                    bmp.compress(CompressFormat.PNG, 100, fos)
                    fos.flush()
                    fos.close()
                    bmp.recycle()

                    kaydedilen += 1
                    if kaydedilen % 15 == 0:
                        log_cb(f"{kaydedilen} kare kaydedildi...")

            retriever.release()
            if kaydedilen > 0:
                log_cb(f"TAMAMLANDI! Toplam {kaydedilen} orijinal renkli PNG karesi çıkarıldı.")
                return

        video_fps = 30.0
        if mod == "tum":
            adim_us = int(1_000_000 / video_fps)
        elif mod == "fps":
            adim_us = int(1_000_000 / max(0.1, float(deger)))
        elif mod == "saniye":
            adim_us = int(max(0.1, float(deger)) * 1_000_000)
        else:
            adim_us = int((1_000_000 / video_fps) * max(1, int(round(float(deger)))))

        toplam_us = sure_ms * 1000
        log_cb(f"Android zaman tabanlı çözücü aktif | Süre: {sure_ms/1000:.1f} sn...")

        su_an_us = 0
        onceki_kucuk = None
        OPTION_CLOSEST = 3

        while su_an_us <= toplam_us:
            bmp = retriever.getFrameAtTime(su_an_us, OPTION_CLOSEST)
            if bmp is not None:
                kucuk = bmp.createScaledBitmap(bmp, 32, 32, False)
                ayni_kare = False
                if onceki_kucuk is not None and kucuk.sameAs(onceki_kucuk):
                    ayni_kare = True

                if not ayni_kare:
                    hedef_dosya = os.path.join(cikis_klasoru, f"kare_{kaydedilen:04d}.png")
                    fos = FileOutputStream(hedef_dosya)
                    bmp.compress(CompressFormat.PNG, 100, fos)
                    fos.flush()
                    fos.close()

                    if onceki_kucuk is not None:
                        onceki_kucuk.recycle()
                    onceki_kucuk = kucuk
                    kaydedilen += 1
                    if kaydedilen % 15 == 0:
                        log_cb(f"{kaydedilen} kare kaydedildi...")
                else:
                    kucuk.recycle()

                bmp.recycle()
            su_an_us += adim_us

        if onceki_kucuk is not None:
            onceki_kucuk.recycle()
        retriever.release()

        if kaydedilen > 0:
            log_cb(f"TAMAMLANDI! Toplam {kaydedilen} PNG karesi çıkarıldı.")
            return
    except ImportError:
        pass
    except Exception as e:
        log_cb(f"Android çözücü uyarısı: {e}")

    try:
        cap = cv2.VideoCapture(video_yolu)
        if cap.isOpened():
            video_fps = cap.get(cv2.CAP_PROP_FPS)
            if not video_fps or video_fps <= 0 or math.isnan(video_fps):
                video_fps = 30.0

            if mod == "tum":
                atlama_adimi = 1
            elif mod == "fps":
                atlama_adimi = max(1, int(round(video_fps / max(0.1, float(deger)))))
            elif mod == "saniye":
                atlama_adimi = max(1, int(round(video_fps * max(0.1, float(deger)))))
            else:
                atlama_adimi = max(1, int(deger))

            okunan = 0
            kaydedilen = 0
            while True:
                ret, frame = cap.read()
                if not ret or frame is None:
                    break
                if okunan % atlama_adimi == 0:
                    cv2_yaz_guvenli(os.path.join(cikis_klasoru, f"kare_{kaydedilen:04d}.png"), frame)
                    kaydedilen += 1
                    if kaydedilen % 20 == 0:
                        log_cb(f"{kaydedilen} kare kaydedildi...")
                okunan += 1
            cap.release()

            if kaydedilen > 0:
                log_cb(f"TAMAMLANDI! Toplam {kaydedilen} PNG karesi çıkarıldı.")
                return
    except Exception as e:
        log_cb(f"Video hatası: {e}")

def coklu_bolgesel_animasyon_uret(resim_yolu, cikis_klasoru, bolge_ayarlari, kare_sayisi=8, log_cb=print):
    """Birden fazla bölgeyi önizlemedekiyle birebir aynı doğrulukta bükerek animasyon üretir."""
    os.makedirs(cikis_klasoru, exist_ok=True)
    img = cv2_oku_guvenli(resim_yolu, cv2.IMREAD_UNCHANGED)
    if img is None:
        log_cb(" — Resim okunamadı!")
        return 0

    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    elif img.ndim == 3 and img.shape[2] == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)

    h, w = img.shape[:2]
    grid_y, grid_x = np.indices((h, w), dtype=np.float32)

    hazir_bolgeler = []
    for ayar in bolge_ayarlari:
        bx, by, bw, bh = ayar["rect"]
        bx = max(0, min(w - 1, bx))
        by = max(0, min(h - 1, by))
        bw = min(w - bx, bw)
        bh = min(h - by, bh)
        if bw <= 2 or bh <= 2:
            continue

        agirlik = np.zeros((h, w), dtype=np.float32)
        t_harita = np.zeros((h, w), dtype=np.float32)
        roi_y, roi_x = np.indices((bh, bw), dtype=np.float32)
        kok = ayar["kok_yonu"]
        kok_cizgi = ayar.get("kok_cizgi", [])

        if kok == "elle" and kok_cizgi and len(kok_cizgi) >= 2:
            kok_mask = np.full((bh, bw), 255, dtype=np.uint8)
            yerel_pts = np.array([[p[0] - bx, p[1] - by] for p in kok_cizgi], dtype=np.int32).reshape((-1, 1, 2))
            cv2.polylines(kok_mask, [yerel_pts], isClosed=False, color=0, thickness=3)
            mesafe = cv2.distanceTransform(kok_mask, cv2.DIST_L2, 5)
            max_mesafe = max(1.0, float(np.max(mesafe)))
            t = np.clip(mesafe / max_mesafe, 0.0, 1.0)
            ramp = np.maximum(0.0, np.sin((np.pi / 2.0) * t)) ** 2.0
            agirlik[by:by+bh, bx:bx+bw] = ramp

            dx_k = abs(kok_cizgi[-1][0] - kok_cizgi[0][0])
            dy_k = abs(kok_cizgi[-1][1] - kok_cizgi[0][1])
            oto_eksen = "sol" if dy_k >= dx_k else "ust"
        else:
            if kok == "sol":
                t = roi_x / float(bw - 1)
            elif kok == "sag":
                t = 1.0 - (roi_x / float(bw - 1))
            elif kok == "ust":
                t = roi_y / float(bh - 1)
            else:
                t = 1.0 - (roi_y / float(bh - 1))

            ramp = np.maximum(0.0, np.sin((np.pi / 2.0) * t)) ** 2.2
            kenar_x = (np.maximum(0.0, np.sin(np.pi * (roi_x / float(bw - 1)))) ** 0.7) if kok in ("ust", "alt") else 1.0
            kenar_y = (np.maximum(0.0, np.sin(np.pi * (roi_y / float(bh - 1)))) ** 0.7) if kok in ("sol", "sag") else 1.0
            agirlik[by:by+bh, bx:bx+bw] = ramp * kenar_x * kenar_y
            oto_eksen = kok

        agirlik = cv2.GaussianBlur(agirlik, (31, 31), 0)

        noktalar = ayar.get("noktalar", [])
        if noktalar and len(noktalar) >= 3:
            poligon_maske = np.zeros((h, w), dtype=np.float32)
            pts = np.array(noktalar, dtype=np.int32).reshape((-1, 1, 2))
            cv2.fillPoly(poligon_maske, [pts], 1.0)
            poligon_maske = cv2.GaussianBlur(poligon_maske, (11, 11), 0)
            agirlik = agirlik * poligon_maske

        t_harita[by:by+bh, bx:bx+bw] = t

        hazir_bolgeler.append({
            "agirlik": agirlik,
            "t_harita": t_harita,
            "hareket_tipi": ayar["hareket_tipi"],
            "kok_yonu": oto_eksen,
            "genlik_px": ayar["genlik_px"],
            "faz_farki": ayar.get("faz_farki", 0.0),
            "dalga_sayisi": ayar.get("dalga_sayisi", 1.0)
        })

    dosya_adi, _ = os.path.splitext(os.path.basename(resim_yolu))

    for i in range(kare_sayisi):
        temel_faz = (2.0 * math.pi * i) / kare_sayisi
        map_x = grid_x.copy()
        map_y = grid_y.copy()

        for b in hazir_bolgeler:
            faz = temel_faz + b["faz_farki"] - (b["t_harita"] * b["dalga_sayisi"] * math.pi)
            sinyal = np.sin(faz)
            agirlik = b["agirlik"]
            kok = b["kok_yonu"]
            genlik = b["genlik_px"]
            h_tipi = b["hareket_tipi"]

            if h_tipi == "1":
                if kok in ("sol", "sag"):
                    map_y -= agirlik * (sinyal * genlik)
                else:
                    map_x -= agirlik * (sinyal * genlik)
            elif h_tipi == "2":
                guvenli_uzama = min(genlik, 15.0)
                if kok == "sol":
                    map_x -= agirlik * (sinyal * guvenli_uzama)
                elif kok == "sag":
                    map_x += agirlik * (sinyal * guvenli_uzama)
                elif kok == "ust":
                    map_y -= agirlik * (sinyal * guvenli_uzama)
                else:
                    map_y += agirlik * (sinyal * guvenli_uzama)
            elif h_tipi == "3":
                sinyal2 = np.cos(faz)
                uzama_genlik = min(genlik * 0.18, 8.0)
                if kok == "sol":
                    map_y -= agirlik * (sinyal * genlik)
                    map_x -= agirlik * (sinyal2 * uzama_genlik)
                elif kok == "sag":
                    map_y -= agirlik * (sinyal * genlik)
                    map_x += agirlik * (sinyal2 * uzama_genlik)
                elif kok == "ust":
                    map_x -= agirlik * (sinyal * genlik)
                    map_y -= agirlik * (sinyal2 * uzama_genlik)
                else:
                    map_x -= agirlik * (sinyal * genlik)
                    map_y += agirlik * (sinyal2 * uzama_genlik)

        yeni_kare = cv2.remap(
            img, map_x, map_y,
            interpolation=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0, 0)
        )

        cikis_yolu = os.path.join(cikis_klasoru, f"{dosya_adi}_anim_{i}.png")
        cv2_yaz_guvenli(cikis_yolu, yeni_kare)
        log_cb(f" — Kare üretildi ({i+1}/{kare_sayisi}): {os.path.basename(cikis_yolu)}")

    log_cb(f"TAMAMLANDI! Toplam {kare_sayisi} kare üretildi.")
    return kare_sayisi

def tek_kare_kaydir_ve_kaydet(resim_yolu, kayit_yolu, dx, dy, aci_derece=0.0):
    """Şeffaf PNG resmini tek geçişte merkezinden döndürür, (dx, dy) piksel kaydırır ve kaydeder."""
    img = cv2_oku_guvenli(resim_yolu, cv2.IMREAD_UNCHANGED)
    if img is None:
        return False
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    elif img.ndim == 3 and img.shape[2] == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)

    h, w = img.shape[:2]

    M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), aci_derece, 1.0)
    M[0, 2] += dx
    M[1, 2] += dy

    sonuc = cv2.warpAffine(
        img, M, (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0, 0)
    )
    os.makedirs(os.path.dirname(kayit_yolu), exist_ok=True)
    return cv2_yaz_guvenli(kayit_yolu, sonuc)
def coklu_bolgesel_animasyon_onizleme_uret(resim_yolu, bolge_ayarlari, kare_sayisi=8):
    """Diske yazmadan doğrudan canlı önizleme oynatıcısı için RGBA kare listesi üretir."""
    img = cv2_oku_guvenli(resim_yolu, cv2.IMREAD_UNCHANGED)
    if img is None:
        return []

    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    elif img.ndim == 3 and img.shape[2] == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)

    h, w = img.shape[:2]
    max_boyut = 512
    if max(h, w) > max_boyut:
        olcek = max_boyut / float(max(h, w))
        yeni_w, yeni_h = max(16, int(w * olcek)), max(16, int(h * olcek))
        img = cv2.resize(img, (yeni_w, yeni_h), interpolation=cv2.INTER_AREA)
    else:
        olcek = 1.0
        yeni_w, yeni_h = w, h

    grid_y, grid_x = np.indices((yeni_h, yeni_w), dtype=np.float32)

    hazir_bolgeler = []
    for ayar in bolge_ayarlari:
        bx, by, bw, bh = [int(v * olcek) for v in ayar["rect"]]
        bx = max(0, min(yeni_w - 1, bx))
        by = max(0, min(yeni_h - 1, by))
        bw = min(yeni_w - bx, bw)
        bh = min(yeni_h - by, bh)
        if bw <= 2 or bh <= 2:
            continue

        agirlik = np.zeros((yeni_h, yeni_w), dtype=np.float32)
        t_harita = np.zeros((yeni_h, yeni_w), dtype=np.float32)
        roi_y, roi_x = np.indices((bh, bw), dtype=np.float32)
        kok = ayar["kok_yonu"]
        kok_cizgi = ayar.get("kok_cizgi", [])

        if kok == "elle" and kok_cizgi and len(kok_cizgi) >= 2:
            kok_mask = np.full((bh, bw), 255, dtype=np.uint8)
            yerel_pts = np.array([[int(p[0] * olcek) - bx, int(p[1] * olcek) - by] for p in kok_cizgi], dtype=np.int32).reshape((-1, 1, 2))
            cv2.polylines(kok_mask, [yerel_pts], isClosed=False, color=0, thickness=3)
            mesafe = cv2.distanceTransform(kok_mask, cv2.DIST_L2, 5)
            max_mesafe = max(1.0, float(np.max(mesafe)))
            t = np.clip(mesafe / max_mesafe, 0.0, 1.0)
            ramp = np.maximum(0.0, np.sin((np.pi / 2.0) * t)) ** 2.0
            agirlik[by:by+bh, bx:bx+bw] = ramp

            dx_k = abs(kok_cizgi[-1][0] - kok_cizgi[0][0])
            dy_k = abs(kok_cizgi[-1][1] - kok_cizgi[0][1])
            oto_eksen = "sol" if dy_k >= dx_k else "ust"
        else:
            if kok == "sol":
                t = roi_x / float(bw - 1)
            elif kok == "sag":
                t = 1.0 - (roi_x / float(bw - 1))
            elif kok == "ust":
                t = roi_y / float(bh - 1)
            else:
                t = 1.0 - (roi_y / float(bh - 1))

            ramp = np.maximum(0.0, np.sin((np.pi / 2.0) * t)) ** 2.2
            kenar_x = (np.maximum(0.0, np.sin(np.pi * (roi_x / float(bw - 1)))) ** 0.7) if kok in ("ust", "alt") else 1.0
            kenar_y = (np.maximum(0.0, np.sin(np.pi * (roi_y / float(bh - 1)))) ** 0.7) if kok in ("sol", "sag") else 1.0
            agirlik[by:by+bh, bx:bx+bw] = ramp * kenar_x * kenar_y
            oto_eksen = kok

        noktalar = ayar.get("noktalar", [])
        if noktalar and len(noktalar) >= 3:
            poligon_maske = np.zeros((yeni_h, yeni_w), dtype=np.float32)
            pts = np.array([[int(p[0] * olcek), int(p[1] * olcek)] for p in noktalar], dtype=np.int32).reshape((-1, 1, 2))
            cv2.fillPoly(poligon_maske, [pts], 1.0)
            agirlik = agirlik * poligon_maske

        blur_boy = max(5, int(31 * olcek) | 1)
        agirlik = cv2.GaussianBlur(agirlik, (blur_boy, blur_boy), 0)
        t_harita[by:by+bh, bx:bx+bw] = t

        hazir_bolgeler.append({
            "agirlik": agirlik,
            "t_harita": t_harita,
            "hareket_tipi": ayar["hareket_tipi"],
            "kok_yonu": oto_eksen,
            "genlik_px": ayar["genlik_px"] * olcek,
            "faz_farki": ayar.get("faz_farki", 0.0),
            "dalga_sayisi": ayar.get("dalga_sayisi", 1.0)
        })

    kareler_rgba = []
    for i in range(kare_sayisi):
        temel_faz = (2.0 * math.pi * i) / kare_sayisi
        map_x = grid_x.copy()
        map_y = grid_y.copy()

        for b in hazir_bolgeler:
            faz = temel_faz + b["faz_farki"] - (b["t_harita"] * b["dalga_sayisi"] * math.pi)
            sinyal = np.sin(faz)
            agirlik = b["agirlik"]
            kok = b["kok_yonu"]
            genlik = b["genlik_px"]
            h_tipi = b["hareket_tipi"]

            if h_tipi == "1":
                if kok in ("sol", "sag"):
                    map_y -= agirlik * (sinyal * genlik)
                else:
                    map_x -= agirlik * (sinyal * genlik)
            elif h_tipi == "2":
                guvenli_uzama = min(genlik, 15.0 * olcek)
                if kok == "sol":
                    map_x -= agirlik * (sinyal * guvenli_uzama)
                elif kok == "sag":
                    map_x += agirlik * (sinyal * guvenli_uzama)
                elif kok == "ust":
                    map_y -= agirlik * (sinyal * guvenli_uzama)
                else:
                    map_y += agirlik * (sinyal * guvenli_uzama)
            elif h_tipi == "3":
                sinyal2 = np.cos(faz)
                uzama_genlik = min(genlik * 0.18, 8.0 * olcek)
                if kok == "sol":
                    map_y -= agirlik * (sinyal * genlik)
                    map_x -= agirlik * (sinyal2 * uzama_genlik)
                elif kok == "sag":
                    map_y -= agirlik * (sinyal * genlik)
                    map_x += agirlik * (sinyal2 * uzama_genlik)
                elif kok == "ust":
                    map_x -= agirlik * (sinyal * genlik)
                    map_y -= agirlik * (sinyal2 * uzama_genlik)
                else:
                    map_x -= agirlik * (sinyal * genlik)
                    map_y += agirlik * (sinyal2 * uzama_genlik)

        yeni_kare = cv2.remap(img, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        rgba = cv2.cvtColor(yeni_kare, cv2.COLOR_BGRA2RGBA)
        rgba = cv2.flip(rgba, 0)
        kareler_rgba.append(rgba)

    return kareler_rgba

def _android_bitmap_to_bgr(bmp):
    """Android Bitmap nesnesini PyJNIus tampon hatasına düşmeden BGR NumPy dizisine çevirir."""
    from jnius import autoclass
    CompressFormat = autoclass("android.graphics.Bitmap$CompressFormat")
    ByteArrayOutputStream = autoclass("java.io.ByteArrayOutputStream")

    baos = ByteArrayOutputStream()
    bmp.compress(CompressFormat.JPEG, 90, baos)
    veri = bytes(baos.toByteArray())
    baos.close()

    arr = np.frombuffer(veri, dtype=np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)

def video_kare_ve_bilgi_getir(video_yolu, zaman_sn=0.0):
    """Android MediaMetadataRetriever veya OpenCV ile videonun bilgilerini ve istenen saniyedeki karesini (BGR) döner."""
    if not video_yolu or not os.path.exists(video_yolu):
        return None, 30.0, 0.0, 640, 360

    try:
        from jnius import autoclass
        Build_VERSION = autoclass("android.os.Build$VERSION")
        MediaMetadataRetriever = autoclass("android.media.MediaMetadataRetriever")

        retriever = MediaMetadataRetriever()
        retriever.setDataSource(video_yolu)

        sure_str = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)
        sure_sn = (int(sure_str) / 1000.0) if sure_str else 0.0

        toplam_kare = 0
        if Build_VERSION.SDK_INT >= 28:
            kare_str = retriever.extractMetadata(32)
            if kare_str and int(kare_str) > 0:
                toplam_kare = int(kare_str)

        fps = (toplam_kare / sure_sn) if (toplam_kare > 0 and sure_sn > 0) else 30.0

        hedef_us = int(max(0.0, min(sure_sn, zaman_sn)) * 1_000_000)
        bmp = retriever.getFrameAtTime(hedef_us, 3)
        if bmp is None:
            bmp = retriever.getFrameAtTime(-1)
        retriever.release()

        if bmp is not None:
            w = bmp.getWidth()
            h = bmp.getHeight()
            bgr = _android_bitmap_to_bgr(bmp)
            bmp.recycle()
            if bgr is not None:
                return bgr, fps, round(sure_sn, 2), w, h
    except Exception:
        pass

    try:
        cap = cv2.VideoCapture(video_yolu)
        if cap.isOpened():
            fps = cap.get(cv2.CAP_PROP_FPS)
            if not fps or fps <= 0 or math.isnan(fps):
                fps = 30.0
            toplam_kare = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 640
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 360
            sure_sn = round(toplam_kare / fps, 2) if toplam_kare > 0 else 0.0

            cap.set(cv2.CAP_PROP_POS_FRAMES, int(zaman_sn * fps))
            ret, frame = cap.read()
            cap.release()
            if ret and frame is not None:
                return frame, fps, sure_sn, w, h
    except Exception:
        pass

    return None, 30.0, 0.0, 640, 360
class _AndroidMp4Yazici:
    """Android donanım kodlayıcısı (MediaCodec + MediaMuxer) ile doğrudan MP4 yazar."""
    def __init__(self, cikis_yolu, genislik, yukseklik, fps=30.0):
        from jnius import autoclass
        self.MediaCodec = autoclass("android.media.MediaCodec")
        self.MediaFormat = autoclass("android.media.MediaFormat")
        self.MediaMuxer = autoclass("android.media.MediaMuxer")
        self.BufferInfo = autoclass("android.media.MediaCodec$BufferInfo")

        self.w = genislik if genislik % 2 == 0 else max(2, genislik - 1)
        self.h = yukseklik if yukseklik % 2 == 0 else max(2, yukseklik - 1)
        self.fps = max(1, int(round(fps)))
        self.kare_indeks = 0
        self.track_index = -1
        self.muxer_basladi = False

        mime = "video/avc"
        fmt = self.MediaFormat.createVideoFormat(mime, self.w, self.h)
        fmt.setInteger(self.MediaFormat.KEY_COLOR_FORMAT, 21)
        fmt.setInteger(self.MediaFormat.KEY_BIT_RATE, max(1_500_000, self.w * self.h * 4))
        fmt.setInteger(self.MediaFormat.KEY_FRAME_RATE, self.fps)
        fmt.setInteger(self.MediaFormat.KEY_I_FRAME_INTERVAL, 1)

        self.codec = self.MediaCodec.createEncoderByType(mime)
        self.codec.configure(fmt, None, None, self.MediaCodec.CONFIGURE_FLAG_ENCODE)
        self.codec.start()

        self.muxer = self.MediaMuxer(cikis_yolu, 0)
        self.buffer_info = self.BufferInfo()

    def _bgr_to_nv12(self, bgr):
        if bgr.shape[1] != self.w or bgr.shape[0] != self.h:
            bgr = cv2.resize(bgr, (self.w, self.h))
        yuv_i420 = cv2.cvtColor(bgr, cv2.COLOR_BGR2YUV_I420).flatten()
        y_boyut = self.w * self.h
        uv_boyut = y_boyut // 4
        y = yuv_i420[:y_boyut]
        u = yuv_i420[y_boyut:y_boyut + uv_boyut]
        v = yuv_i420[y_boyut + uv_boyut:y_boyut + 2 * uv_boyut]
        uv = np.empty(uv_boyut * 2, dtype=np.uint8)
        uv[0::2] = u
        uv[1::2] = v
        return np.concatenate([y, uv]).tobytes()

    def _cikti_bosalt(self, son_kare=False):
        while True:
            out_idx = self.codec.dequeueOutputBuffer(self.buffer_info, 10000)
            if out_idx == -1:
                if not son_kare:
                    break
            elif out_idx == -2:
                if not self.muxer_basladi:
                    self.track_index = self.muxer.addTrack(self.codec.getOutputFormat())
                    self.muxer.start()
                    self.muxer_basladi = True
            elif out_idx >= 0:
                out_buf = self.codec.getOutputBuffer(out_idx)
                if (self.buffer_info.flags & 2) != 0:
                    self.buffer_info.size = 0
                if self.buffer_info.size > 0 and self.muxer_basladi:
                    out_buf.position(self.buffer_info.offset)
                    out_buf.limit(self.buffer_info.offset + self.buffer_info.size)
                    self.muxer.writeSampleData(self.track_index, out_buf, self.buffer_info)
                self.codec.releaseOutputBuffer(out_idx, False)
                if (self.buffer_info.flags & 4) != 0:
                    break

    def write(self, bgr):
        nv12_bytes = self._bgr_to_nv12(bgr)
        in_idx = self.codec.dequeueInputBuffer(10000)
        if in_idx >= 0:
            in_buf = self.codec.getInputBuffer(in_idx)
            in_buf.clear()
            in_buf.put(nv12_bytes)
            pts_us = int(self.kare_indeks * 1_000_000 // self.fps)
            self.codec.queueInputBuffer(in_idx, 0, len(nv12_bytes), pts_us, 0)
            self.kare_indeks += 1
        self._cikti_bosalt(son_kare=False)

    def release(self):
        try:
            in_idx = self.codec.dequeueInputBuffer(10000)
            if in_idx >= 0:
                pts_us = int(self.kare_indeks * 1_000_000 // self.fps)
                self.codec.queueInputBuffer(in_idx, 0, 0, pts_us, 4)
            self._cikti_bosalt(son_kare=True)
        except Exception:
            pass
        finally:
            try:
                self.codec.stop()
                self.codec.release()
            except Exception:
                pass
            if self.muxer_basladi:
                try:
                    self.muxer.stop()
                except Exception:
                    pass
            try:
                self.muxer.release()
            except Exception:
                pass

def _video_yazici_olustur(cikis_yolu, genislik, yukseklik, fps, log_cb=print):
    """Önce Android donanım kodlayıcısını, yoksa OpenCV codec'lerini dener."""
    try:
        yazici = _AndroidMp4Yazici(cikis_yolu, genislik, yukseklik, fps)
        log_cb("Android donanım MP4 kodlayıcı (MediaCodec) aktif.")
        return yazici
    except Exception:
        pass

    for codec in ("mp4v", "avc1", "H264", "XVID", "MJPG"):
        try:
            fourcc = cv2.VideoWriter_fourcc(*codec)
            out = cv2.VideoWriter(cikis_yolu, fourcc, fps, (genislik, yukseklik))
            if out.isOpened():
                log_cb(f"OpenCV kodlayıcı ({codec}) aktif.")
                return out
        except Exception:
            pass
    return None

def video_duzenle_islem(
    video_yolu, cikis_yolu,
    baslangic_sn=0.0, bitis_sn=0.0,
    kirp_ust=0, kirp_alt=0, kirp_sol=0, kirp_sag=0,
    dondur_secenek="0", ek_video_yolu=None,
    yeni_genislik=0, yeni_yukseklik=0, yeni_fps=0.0, log_cb=print
):
    """Android MediaMetadataRetriever/MediaCodec veya OpenCV ile videoyu keser, kırpar, boyutlandırır, FPS değiştirir, döndürür ve birleştirir."""
    if not os.path.exists(video_yolu):
        log_cb("HATA: Ana video bulunamadı!")
        return False

    def _kare_isle(frame):
        h, w = frame.shape[:2]
        u = max(0, min(h - 2, kirp_ust))
        a = max(u + 2, h - max(0, kirp_alt))
        s = max(0, min(w - 2, kirp_sol))
        sg = max(s + 2, w - max(0, kirp_sag))
        frame = frame[u:a, s:sg]

        if dondur_secenek == "1":
            frame = cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
        elif dondur_secenek == "2":
            frame = cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
        elif dondur_secenek == "3":
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        elif dondur_secenek == "4":
            frame = cv2.flip(frame, 1)
        elif dondur_secenek == "5":
            frame = cv2.flip(frame, 0)
        return frame

    ornek_bgr, kaynak_fps, sure_sn, _, _ = video_kare_ve_bilgi_getir(video_yolu, baslangic_sn)
    if ornek_bgr is None:
        log_cb("HATA: Videodan görüntü karesi okunamadı!")
        return False

    cikis_fps = float(yeni_fps) if (yeni_fps and yeni_fps > 0.5) else kaynak_fps
    ornek_islenmis = _kare_isle(ornek_bgr)
    ham_h, ham_w = ornek_islenmis.shape[:2]

    if yeni_genislik > 0 and yeni_yukseklik > 0:
        hedef_w, hedef_h = yeni_genislik, yeni_yukseklik
    elif yeni_genislik > 0:
        hedef_w = yeni_genislik
        hedef_h = max(2, int(round(ham_h * (yeni_genislik / float(ham_w)))))
    elif yeni_yukseklik > 0:
        hedef_h = yeni_yukseklik
        hedef_w = max(2, int(round(ham_w * (yeni_yukseklik / float(ham_h)))))
    else:
        hedef_w, hedef_h = ham_w, ham_h

    hedef_w = hedef_w if hedef_w % 2 == 0 else max(2, hedef_w - 1)
    hedef_h = hedef_h if hedef_h % 2 == 0 else max(2, hedef_h - 1)

    out = _video_yazici_olustur(cikis_yolu, hedef_w, hedef_h, cikis_fps, log_cb)
    if out is None:
        log_cb("HATA: Cihazda uygun MP4 video kodlayıcı bulunamadı!")
        return False

    try:
        bitis_hedef = bitis_sn if bitis_sn > baslangic_sn else sure_sn
        log_cb(f"Video işleniyor ({hedef_w}x{hedef_h} | {cikis_fps:.1f} FPS | {baslangic_sn:.1f}-{bitis_hedef:.1f} sn)...")

        android_basarili = False
        try:
            from jnius import autoclass
            MediaMetadataRetriever = autoclass("android.media.MediaMetadataRetriever")

            def _retriever_ile_yaz(kaynak_yol, bas_s, bit_s, donustur_uygula=True):
                ret_obj = MediaMetadataRetriever()
                ret_obj.setDataSource(kaynak_yol)
                s_str = ret_obj.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)
                max_s = (int(s_str) / 1000.0) if s_str else 0.0
                son_s = min(max_s, bit_s) if bit_s > 0 else max_s

                adim_us = int(1_000_000 / max(1.0, cikis_fps))
                su_an_us = int(max(0.0, bas_s) * 1_000_000)
                bitis_us = int(son_s * 1_000_000)
                sayac = 0

                while su_an_us <= bitis_us:
                    bmp = ret_obj.getFrameAtTime(su_an_us, 3)
                    if bmp is not None:
                        bgr = _android_bitmap_to_bgr(bmp)
                        bmp.recycle()
                        if bgr is not None:
                            if donustur_uygula:
                                bgr = _kare_isle(bgr)
                            if bgr.shape[1] != hedef_w or bgr.shape[0] != hedef_h:
                                interp = cv2.INTER_AREA if hedef_w < bgr.shape[1] else cv2.INTER_CUBIC
                                bgr = cv2.resize(bgr, (hedef_w, hedef_h), interpolation=interp)
                            out.write(bgr)
                            sayac += 1
                            if sayac % 45 == 0:
                                log_cb(f" — {sayac} kare yazıldı...")
                    su_an_us += adim_us
                ret_obj.release()
                return sayac

            yazilan = _retriever_ile_yaz(video_yolu, baslangic_sn, bitis_hedef, donustur_uygula=True)
            if yazilan > 0:
                if ek_video_yolu and os.path.exists(ek_video_yolu):
                    log_cb(f"Ek video ekleniyor: {os.path.basename(ek_video_yolu)}...")
                    _retriever_ile_yaz(ek_video_yolu, 0.0, 0.0, donustur_uygula=False)
                android_basarili = True
        except ImportError:
            pass
        except Exception as e:
            log_cb(f"Android yazıcı uyarısı: {e}")

        if not android_basarili:
            cap = cv2.VideoCapture(video_yolu)
            bas_k = int(baslangic_sn * kaynak_fps)
            bit_k = int(bitis_hedef * kaynak_fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, bas_k)
            idx = bas_k
            adim_oran = kaynak_fps / cikis_fps
            sonraki_hedef_k = float(bas_k)
            while idx < bit_k:
                ret, frame = cap.read()
                if not ret or frame is None:
                    break
                if idx >= int(round(sonraki_hedef_k)):
                    isl = _kare_isle(frame)
                    if isl.shape[1] != hedef_w or isl.shape[0] != hedef_h:
                        interp = cv2.INTER_AREA if hedef_w < isl.shape[1] else cv2.INTER_CUBIC
                        isl = cv2.resize(isl, (hedef_w, hedef_h), interpolation=interp)
                    out.write(isl)
                    sonraki_hedef_k += adim_oran
                idx += 1
            cap.release()

            if ek_video_yolu and os.path.exists(ek_video_yolu):
                cap2 = cv2.VideoCapture(ek_video_yolu)
                while True:
                    ret2, frame2 = cap2.read()
                    if not ret2 or frame2 is None:
                        break
                    if frame2.shape[1] != hedef_w or frame2.shape[0] != hedef_h:
                        interp = cv2.INTER_AREA if hedef_w < frame2.shape[1] else cv2.INTER_CUBIC
                        frame2 = cv2.resize(frame2, (hedef_w, hedef_h), interpolation=interp)
                    out.write(frame2)
                cap2.release()

        log_cb(f"TAMAMLANDI! Video kaydedildi: {os.path.basename(cikis_yolu)}")
        return True
    finally:
        try:
            out.release()
        except Exception:
            pass
