import re
import os
import cv2
import math
import numpy as np
from PIL import Image

DESTEKLENEN_RESIMLER = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')
DESTEKLENEN_VIDEOLAR = ('.mp4', '.avi', '.mov', '.mkv', '.webm')

def rgb_to_hex(rgb):
    r, g, b = rgb
    return f"#{r:02X}{g:02X}{b:02X}"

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

def resim_rengini_seffaf_yap_akilli(dosya_yolu, hedef_renk, kayit_klasoru, tolerans=30, mod="sel", log_cb=print):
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

            koseler = ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))
            for kose in koseler:
                kx, ky = kose
                if mask[ky + 1, kx + 1] == 0:
                    pb, pg, pr = calisma_bgr[ky, kx]
                    esik = 0 if tolerans == 0 else tolerans + 15
                    if abs(int(pb) - hb) <= esik and abs(int(pg) - hg) <= esik and abs(int(pr) - hr) <= esik:
                        cv2.floodFill(
                            calisma_bgr, mask, kose, dolgu_rengi,
                            (tolerans, tolerans, tolerans),
                            (tolerans, tolerans, tolerans)
                        )
            yeni_alpha[mask[1:-1, 1:-1] != 0] = 0
            alpha = yeni_alpha
        else:
            renk_mesafesi = np.sqrt(
                (bgr[:, :, 2].astype(int) - hr) ** 2 +
                (bgr[:, :, 1].astype(int) - hg) ** 2 +
                (bgr[:, :, 0].astype(int) - hb) ** 2
            )
            alpha[renk_mesafesi <= tolerans] = 0

        son_resim = cv2.merge([bgr[:, :, 0], bgr[:, :, 1], bgr[:, :, 2], alpha])
        dosya_adi, _ = os.path.splitext(os.path.basename(dosya_yolu))
        cv2_yaz_guvenli(os.path.join(kayit_klasoru, f"{dosya_adi}_seffaf.png"), son_resim)
        log_cb(f" — Şeffaflaştırıldı: {os.path.basename(dosya_yolu)}")
        return True
    except Exception as e:
        log_cb(f" — Hata ({os.path.basename(dosya_yolu)}): {e}")
        return False

def resim_arka_planini_otomatik_sil_opencv(dosya_yolu, kayit_klasoru, log_cb=print):
    try:
        img = cv2_oku_guvenli(dosya_yolu, cv2.IMREAD_UNCHANGED)
        if img is None:
            return False
        bgr = img[:, :, :3] if (len(img.shape) == 3 and img.shape[2] == 4) else img
        h, w = bgr.shape[:2]
        maske = np.zeros((h, w), np.uint8)
        bgdModel = np.zeros((1, 65), np.float64)
        fgdModel = np.zeros((1, 65), np.float64)
        emniyet = (5, 5, max(1, w - 10), max(1, h - 10))

        cv2.grabCut(bgr, maske, emniyet, bgdModel, fgdModel, 5, cv2.GC_INIT_WITH_RECT)
        otomatik_alpha = np.where((maske == 2) | (maske == 0), 0, 255).astype('uint8')
        otomatik_alpha = cv2.GaussianBlur(otomatik_alpha, (3, 3), 0)

        son_resim = cv2.merge([bgr[:, :, 0], bgr[:, :, 1], bgr[:, :, 2], otomatik_alpha])
        dosya_adi, _ = os.path.splitext(os.path.basename(dosya_yolu))
        cv2_yaz_guvenli(os.path.join(kayit_klasoru, f"{dosya_adi}_keskin_seffaf.png"), son_resim)
        log_cb(f" — Otomatik Silindi: {os.path.basename(dosya_yolu)}")
        return True
    except Exception as e:
        log_cb(f" — Hata ({os.path.basename(dosya_yolu)}): {e}")
        return False

def dosya_isimlerini_temizle(hedef_dizin, silinecek_metin, log_cb=print):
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
    dosyalar = [f for f in os.listdir(hedef_dizin) if f.lower().endswith(DESTEKLENEN_RESIMLER)]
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
            continue
        cv2_yaz_guvenli(os.path.join(cikis_klasoru, dosya), resim[ust:alt, sol:sag])
        log_cb(f" — Kırpıldı: {dosya}")

def toplu_dondur_ve_aynala(hedef_dizin, action, log_cb=print):
    dosyalar = [f for f in os.listdir(hedef_dizin) if f.lower().endswith(DESTEKLENEN_RESIMLER)]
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
    if len(img_np.shape) < 3:
        return None
    if img_np.shape[2] == 4:
        alpha = img_np[:, :, 3]
        bgr = img_np[:, :, :3]
    else:
        alpha = np.ones((img_np.shape[0], img_np.shape[1]), dtype=np.uint8) * 255
        bgr = img_np

    b, g, r = bgr[:, :, 0], bgr[:, :, 1], bgr[:, :, 2]
    gr, gg, gb = govde_rgb
    kr, kg, kb = kanat_rgb
    govde_m = (abs(r.astype(int) - gr) < 35) & (abs(g.astype(int) - gg) < 35) & (abs(b.astype(int) - gb) < 35)
    kanat_m = (abs(r.astype(int) - kr) < 35) & (abs(g.astype(int) - kg) < 35) & (abs(b.astype(int) - kb) < 35)
    uygun = np.where((alpha > 50) & (govde_m | kanat_m))
    if uygun[0].size > 0:
        return int(np.mean(uygun[1])), int(np.mean(uygun[0]))
    if img_np.shape[2] == 4:
        coords = np.argwhere(alpha > 10)
        if coords.size > 0:
            return int(np.mean(coords[:, 1])), int(np.mean(coords[:, 0]))
    return None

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
    dosyalar = [f for f in os.listdir(hedef_dizin) if f.lower().endswith(DESTEKLENEN_RESIMLER)]
    r, g, b = secilen_rgb
    secilen_bgr = [b, g, r]
    hex_adi = f"{r:02x}{g:02x}{b:02x}"
    for dosya in dosyalar:
        if f"_{hex_adi}" in dosya or "_m." in dosya:
            continue
        resim = cv2_oku_guvenli(os.path.join(hedef_dizin, dosya), cv2.IMREAD_UNCHANGED)
        if resim is None:
            continue
        if len(resim.shape) == 3 and resim.shape[2] == 4:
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
    dosyalar = [f for f in os.listdir(hedef_dizin) if f.lower().endswith(DESTEKLENEN_RESIMLER)]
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
    dosyalar = [f for f in os.listdir(hedef_dizin) if f.lower().endswith(DESTEKLENEN_RESIMLER)]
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

def videoyu_png_karelerine_ayir(video_yolu, cikis_klasoru, mod="tum", deger=1, log_cb=print):
    """APK içinde FFPyPlayer ile videoyu seçilen moda göre PNG karelerine ayırır."""
    os.makedirs(cikis_klasoru, exist_ok=True)
    player = None
    try:
        from ffpyplayer.player import MediaPlayer
        import time

        player = MediaPlayer(
            video_yolu,
            ff_opts={'paused': False, 'sync': 'video', 'an': True, 'out_fmt': 'rgb24'}
        )

        video_fps = 30.0
        baslangic_t = time.time()
        while time.time() - baslangic_t < 1.5:
            meta = player.get_metadata()
            if meta and meta.get('frame_rate'):
                num, den = meta['frame_rate']
                if den and den > 0 and num > 0:
                    video_fps = float(num) / float(den)
                    break
            time.sleep(0.05)

        if mod == "tum":
            atlama_adimi = 1
        elif mod == "fps":
            hedef_fps = max(0.1, float(deger))
            atlama_adimi = max(1, int(round(video_fps / hedef_fps)))
        elif mod == "saniye":
            saniye_araligi = max(0.1, float(deger))
            atlama_adimi = max(1, int(round(video_fps * saniye_araligi)))
        else:
            atlama_adimi = max(1, int(deger))

        log_cb(f"Video FPS: {video_fps:.1f} | Her {atlama_adimi} karede 1 PNG alınacak...")

        okunan = 0
        kaydedilen = 0
        while True:
            frame, val = player.get_frame()
            if val == 'eof':
                break
            if frame is None:
                time.sleep(0.005)
                continue
            img, t = frame
            if okunan % atlama_adimi == 0:
                w, h = img.get_size()
                veri = bytes(img.to_bytearray()[0])
                if len(veri) == w * h * 3:
                    np_img = np.frombuffer(veri, dtype=np.uint8).reshape((h, w, 3))
                    bgr_img = cv2.cvtColor(np_img, cv2.COLOR_RGB2BGR)
                    cv2_yaz_guvenli(os.path.join(cikis_klasoru, f"kare_{kaydedilen:04d}.png"), bgr_img)
                    kaydedilen += 1
                    if kaydedilen % 20 == 0:
                        log_cb(f"{kaydedilen} kare kaydedildi...")
            okunan += 1

        log_cb(f"TAMAMLANDI! Toplam {kaydedilen} PNG karesi çıkarıldı.")
    except Exception as e:
        log_cb(f"Video hatası: {e}")
    finally:
        if player is not None:
            player.close_player()

def coklu_bolgesel_animasyon_uret(resim_yolu, cikis_klasoru, bolge_ayarlari, kare_sayisi=8, log_cb=print):
    """Birden fazla bölgeyi kök sınırında yırtılma olmadan pürüzsüz bükerek animasyon üretir."""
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
        if bw <= 1 or bh <= 1:
            continue

        agirlik = np.zeros((h, w), dtype=np.float32)
        t_harita = np.zeros((h, w), dtype=np.float32)
        roi_y, roi_x = np.indices((bh, bw), dtype=np.float32)
        kok = ayar["kok_yonu"]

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
        agirlik = cv2.GaussianBlur(agirlik, (31, 31), 0)
        t_harita[by:by+bh, bx:bx+bw] = t

        hazir_bolgeler.append({
            "agirlik": agirlik,
            "t_harita": t_harita,
            "hareket_tipi": ayar["hareket_tipi"],
            "kok_yonu": kok,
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
            borderMode=cv2.BORDER_REPLICATE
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
