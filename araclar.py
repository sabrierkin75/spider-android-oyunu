import os
import re
import math
import numpy as np
from PIL import Image as PILImage, ImageOps, ImageDraw, ImageFont
from kivy.utils import platform
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import PushMatrix, PopMatrix, Rotate, Color, Rectangle, Line
from kivy.graphics.texture import Texture
from kivy.uix.widget import Widget
from kivy.uix.popup import Popup
from kivy.uix.modalview import ModalView
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.stencilview import StencilView
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput
from kivy.uix.image import Image as KivyImage

from motor import rgb_to_hex
try:
    from main import AyarPopup
except ImportError:
    pass

BASLANGIC_DIZINI = "/storage/emulated/0/" if platform == "android" else os.getcwd()


def android_izinlerini_iste(log_cb=print):
    """Hem Pydroid 3'te hatasız çalışır hem de gerçek APK'da tüm dosya izinlerini ister."""
    if platform != "android":
        return
    try:
        from jnius import autoclass
        Build_VERSION = autoclass("android.os.Build$VERSION")
        sdk = Build_VERSION.SDK_INT

        try:
            from android.permissions import request_permissions, Permission
            if sdk >= 33:
                request_permissions([
                    "android.permission.READ_MEDIA_IMAGES",
                    "android.permission.READ_MEDIA_VIDEO"
                ])
            else:
                request_permissions([
                    Permission.READ_EXTERNAL_STORAGE,
                    Permission.WRITE_EXTERNAL_STORAGE
                ])
        except Exception:
            pass

        if sdk >= 30:
            Environment = autoclass("android.os.Environment")
            if not Environment.isExternalStorageManager():
                Intent = autoclass("android.content.Intent")
                Settings = autoclass("android.provider.Settings")
                Uri = autoclass("android.net.Uri")

                try:
                    PythonActivity = autoclass("org.kivy.android.PythonActivity")
                    activity = PythonActivity.mActivity
                except Exception:
                    return

                if activity:
                    paket_adi = activity.getPackageName()
                    uri = Uri.parse(f"package:{paket_adi}")
                    try:
                        intent = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, uri)
                        activity.startActivity(intent)
                    except Exception:
                        intent = Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION)
                        activity.startActivity(intent)
    except Exception as e:
        log_cb(f"İzin bilgisi: {e}")


def ekrani_acik_tut(aktif=True):
    """Uygulama açıkken telefon ekranının (arka ışığın) kapanmasını engeller."""
    if platform != "android":
        return
    try:
        from jnius import autoclass
        from android.runnable import run_on_ui_thread

        @run_on_ui_thread
        def _uygula():
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            WindowManager_LayoutParams = autoclass("android.view.WindowManager$LayoutParams")
            window = PythonActivity.mActivity.getWindow()
            if aktif:
                window.addFlags(WindowManager_LayoutParams.FLAG_KEEP_SCREEN_ON)
            else:
                window.clearFlags(WindowManager_LayoutParams.FLAG_KEEP_SCREEN_ON)

        _uygula()
    except Exception as e:
        print("Ekran açık tutma hatası:", e)


class DosyaSeciciPopup(Popup):
    """Klasör veya tek dosya seçebilen zebra satırlı dokunmatik seçici."""
    def __init__(self, secim_modu="klasor", filtre=None, on_secim=None, **kwargs):
        super().__init__(**kwargs)
        if secim_modu == "klasor_veya_dosya":
            self.title = "Klasör veya Tek Dosya Seçin"
        elif secim_modu == "klasor":
            self.title = "Klasör Seçin"
        else:
            self.title = "Dosya Seçin"

        self.size_hint = (0.96, 0.92)
        self.secim_modu = secim_modu
        self.on_secim = on_secim
        self.filtre = tuple(f.replace("*", "").lower() for f in filtre) if filtre else None
        self.mevcut_yol = BASLANGIC_DIZINI if os.path.exists(BASLANGIC_DIZINI) else os.getcwd()
        self.secili_dosya = None

        ana = BoxLayout(orientation="vertical", spacing=6, padding=6)

        self.yol_lbl = Label(
            text=self.mevcut_yol, size_hint_y=None, height="34dp",
            font_size="13sp", halign="left", valign="middle", bold=True, color=(0.4, 0.85, 1.0, 1)
        )
        self.yol_lbl.bind(width=lambda inst, val: setattr(inst, "text_size", (val - 10, None)))
        ana.add_widget(self.yol_lbl)

        self.scroll = ScrollView()
        self.liste_izgara = GridLayout(cols=1, spacing=3, size_hint_y=None)
        self.liste_izgara.bind(minimum_height=self.liste_izgara.setter("height"))
        self.scroll.add_widget(self.liste_izgara)
        ana.add_widget(self.scroll)

        alt = BoxLayout(size_hint_y=None, height="46dp", spacing=6)
        btn_iptal = Button(text="İptal", background_color=(0.7, 0.2, 0.2, 1))
        btn_metin = "KLASÖRÜ / DOSYAYI SEÇ" if secim_modu == "klasor_veya_dosya" else "SEÇİMİ ONAYLA"
        btn_sec = Button(text=btn_metin, background_color=(0.2, 0.65, 0.3, 1), bold=True)
        btn_iptal.bind(on_release=lambda *a: self.dismiss())
        btn_sec.bind(on_release=self._onayla)
        alt.add_widget(btn_iptal)
        alt.add_widget(btn_sec)
        ana.add_widget(alt)

        self.content = ana
        self._listeyi_yenile()

    def _listeyi_yenile(self):
        self.liste_izgara.clear_widgets()
        self.yol_lbl.text = f"Konum: {self.mevcut_yol}"
        self.secili_dosya = None

        satir_renkleri = [
            (0.18, 0.23, 0.30, 1),
            (0.24, 0.21, 0.31, 1),
            (0.17, 0.26, 0.25, 1),
            (0.27, 0.23, 0.19, 1),
        ]

        norm_mevcut = os.path.realpath(self.mevcut_yol)
        norm_baslangic = os.path.realpath(BASLANGIC_DIZINI)
        ust_yol = os.path.dirname(norm_mevcut)

        if ust_yol and ust_yol != norm_mevcut and norm_mevcut != norm_baslangic:
            btn_ust = Button(
                text="[ ... ]  Üst Klasöre Çık", size_hint_y=None, height="42dp",
                background_normal="", background_color=(0.32, 0.22, 0.22, 1),
                halign="left", valign="middle", bold=True
            )
            btn_ust.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 20, None)))
            btn_ust.bind(on_release=lambda *a: self._klasore_gir(ust_yol))
            self.liste_izgara.add_widget(btn_ust)

        try:
            icerik = os.listdir(self.mevcut_yol)
        except Exception:
            icerik = []

        klasorler = sorted([f for f in icerik if os.path.isdir(os.path.join(self.mevcut_yol, f)) and not f.startswith(".")], key=str.lower)
        dosyalar = []
        if self.secim_modu in ("dosya", "klasor_veya_dosya"):
            for f in sorted(icerik, key=str.lower):
                tam = os.path.join(self.mevcut_yol, f)
                if os.path.isfile(tam):
                    if not self.filtre or f.lower().endswith(self.filtre):
                        dosyalar.append(f)

        idx = 0
        for k in klasorler:
            tam_yol = os.path.join(self.mevcut_yol, k)
            renk = satir_renkleri[idx % len(satir_renkleri)]
            btn = Button(
                text=f"[+]  {k}/", size_hint_y=None, height="42dp",
                background_normal="", background_color=renk,
                color=(1.0, 0.92, 0.55, 1), halign="left", valign="middle"
            )
            btn.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 20, None)))
            btn.bind(on_release=lambda *a, p=tam_yol: self._klasore_gir(p))
            self.liste_izgara.add_widget(btn)
            idx += 1

        self.dosya_butonlari = []
        for d in dosyalar:
            tam_yol = os.path.join(self.mevcut_yol, d)
            renk = satir_renkleri[idx % len(satir_renkleri)]
            btn = Button(
                text=f"  •  {d}", size_hint_y=None, height="42dp",
                background_normal="", background_color=renk,
                color=(0.95, 0.95, 0.95, 1), halign="left", valign="middle"
            )
            btn.orig_color = renk
            btn.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 20, None)))
            btn.bind(on_release=lambda inst, p=tam_yol: self._dosya_isaretle(inst, p))
            self.liste_izgara.add_widget(btn)
            self.dosya_butonlari.append(btn)
            idx += 1

    def _klasore_gir(self, yeni_yol):
        self.mevcut_yol = yeni_yol
        self._listeyi_yenile()

    def _dosya_isaretle(self, secilen_btn, yol):
        if self.secili_dosya == yol:
            self.secili_dosya = None
            secilen_btn.background_color = secilen_btn.orig_color
            self.yol_lbl.text = f"Konum: {self.mevcut_yol}"
            return

        self.secili_dosya = yol
        self.yol_lbl.text = f"Tek Dosya: {os.path.basename(yol)}"
        for b in self.dosya_butonlari:
            b.background_color = (0.15, 0.55, 0.30, 1) if b == secilen_btn else b.orig_color

    def _onayla(self, *args):
        if self.secim_modu == "klasor":
            if self.on_secim:
                self.on_secim(self.mevcut_yol)
            self.dismiss()
        elif self.secim_modu == "klasor_veya_dosya":
            hedef = self.secili_dosya if (self.secili_dosya and os.path.isfile(self.secili_dosya)) else self.mevcut_yol
            if self.on_secim:
                self.on_secim(hedef)
            self.dismiss()
        else:
            if self.secili_dosya and os.path.isfile(self.secili_dosya):
                if self.on_secim:
                    self.on_secim(self.secili_dosya)
                self.dismiss()


class DokunmatikResimDamlalik(KivyImage):
    """Resim üzerinde parmakla dokunulan noktanın RGB değerini okuyan bileşen."""
    def __init__(self, pil_img, renk_callback, **kwargs):
        super().__init__(**kwargs)
        self.pil_img = ImageOps.exif_transpose(pil_img).convert("RGB")
        self.renk_callback = renk_callback
        self.allow_stretch = True
        self.keep_ratio = True

        w, h = self.pil_img.size
        tex = Texture.create(size=(w, h), colorfmt="rgb")
        tex.blit_buffer(self.pil_img.tobytes(), colorfmt="rgb", bufferfmt="ubyte")
        tex.flip_vertical()
        self.texture = tex

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self._piksel_oku(touch.pos)
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self.collide_point(*touch.pos):
            self._piksel_oku(touch.pos)
            return True
        return super().on_touch_move(touch)

    def _piksel_oku(self, pos):
        nw, nh = self.norm_image_size
        if nw <= 0 or nh <= 0:
            return
        img_x = self.center_x - nw / 2.0
        img_y = self.center_y - nh / 2.0
        rel_x = (pos[0] - img_x) / nw
        rel_y = (pos[1] - img_y) / nh
        if 0.0 <= rel_x <= 1.0 and 0.0 <= rel_y <= 1.0:
            pw, ph = self.pil_img.size
            px = min(pw - 1, max(0, int(rel_x * pw)))
            py = min(ph - 1, max(0, int((1.0 - rel_y) * ph)))
            rgb = self.pil_img.getpixel((px, py))
            self.renk_callback(rgb)


class RenkSeciciPopup(Popup):
    """RGBA (Kırmızı, Yeşil, Mavi + Saydamlık/Alpha) destekli renk seçici."""
    def __init__(self, mevcut_rgba=(255, 255, 255, 255), on_renk_secildi=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Renk & Saydamlık (RGBA) Paleti"
        self.size_hint = (0.96, 0.94)
        self.on_renk_secildi = on_renk_secildi
        if len(mevcut_rgba) == 3:
            mevcut_rgba = (mevcut_rgba[0], mevcut_rgba[1], mevcut_rgba[2], 255)
        self.secilen_rgba = list(mevcut_rgba)

        self.ana = BoxLayout(orientation="vertical", spacing=6, padding=8)

        self.onizleme_btn = Button(
            text="", size_hint_y=None, height="46dp",
            background_normal="", bold=True
        )
        self.ana.add_widget(self.onizleme_btn)

        surgu_alani = GridLayout(cols=2, size_hint_y=None, height="145dp", spacing=4)
        self.sliders = {}
        kanallar = [
            ("Kırmızı (R):", 0, (1, 0.3, 0.3, 1)),
            ("Yeşil (G):", 1, (0.3, 1, 0.4, 1)),
            ("Mavi (B):", 2, (0.3, 0.6, 1, 1)),
            ("Opaklık (A):", 3, (0.85, 0.85, 0.85, 1))
        ]
        for ad, idx, renk in kanallar:
            lbl = Label(text=ad, size_hint_x=0.36, color=renk, bold=True)
            sld = Slider(min=0, max=255, value=self.secilen_rgba[idx], step=1)
            sld.bind(value=self._surguden_guncelle)
            self.sliders[idx] = sld
            surgu_alani.add_widget(lbl)
            surgu_alani.add_widget(sld)
        self.ana.add_widget(surgu_alani)

        orta_bar = BoxLayout(size_hint_y=None, height="42dp", spacing=6)
        self.kod_input = TextInput(hint_text="#FF0080 veya 255,0,128", multiline=False)
        btn_uygula = Button(text="Uygula", size_hint_x=0.28)
        btn_uygula.bind(on_release=self._koddan_uygula)
        btn_resim = Button(text="Resimden Seç", size_hint_x=0.42, background_color=(0.2, 0.45, 0.8, 1))
        btn_resim.bind(on_release=self._resim_ac)
        orta_bar.add_widget(self.kod_input)
        orta_bar.add_widget(btn_uygula)
        orta_bar.add_widget(btn_resim)
        self.ana.add_widget(orta_bar)

        self.resim_kutusu = BoxLayout()
        bilgi_lbl = Label(
            text="Başka bir resimden renk almak için 'Resimden Seç' butonuna dokunun.",
            halign="center", valign="middle"
        )
        bilgi_lbl.bind(width=lambda inst, val: setattr(inst, "text_size", (val - 20, None)))
        self.resim_kutusu.add_widget(bilgi_lbl)
        self.ana.add_widget(self.resim_kutusu)

        alt_bar = BoxLayout(size_hint_y=None, height="48dp", spacing=6)
        btn_iptal = Button(text="İptal", background_color=(0.7, 0.2, 0.2, 1))
        btn_onay = Button(text="BU RENGİ ONAYLA", background_color=(0.2, 0.65, 0.3, 1), bold=True)
        btn_iptal.bind(on_release=lambda *a: self.dismiss())
        btn_onay.bind(on_release=self._onayla)
        alt_bar.add_widget(btn_iptal)
        alt_bar.add_widget(btn_onay)
        self.ana.add_widget(alt_bar)

        self.content = self.ana
        self._rengi_ayarla(tuple(self.secilen_rgba), surgu_guncelle=False)

    def _surguden_guncelle(self, *args):
        rgba = (
            int(self.sliders[0].value),
            int(self.sliders[1].value),
            int(self.sliders[2].value),
            int(self.sliders[3].value)
        )
        self._rengi_ayarla(rgba, surgu_guncelle=False)

    def _rengi_ayarla(self, rgba, surgu_guncelle=True):
        if len(rgba) == 3:
            rgba = (rgba[0], rgba[1], rgba[2], int(self.sliders[3].value))
        self.secilen_rgba = list(rgba)
        r, g, b, a = rgba
        if surgu_guncelle:
            for i in range(4):
                self.sliders[i].value = rgba[i]
        hex_k = rgb_to_hex((r, g, b))
        parlak = (r * 299 + g * 587 + b * 114) / 1000 > 128
        self.onizleme_btn.background_color = (r / 255.0, g / 255.0, b / 255.0, max(0.15, a / 255.0))
        self.onizleme_btn.color = (0, 0, 0, 1) if parlak else (1, 1, 1, 1)
        yuzde = int((a / 255.0) * 100)
        self.onizleme_btn.text = f"RGBA: {r},{g},{b},{a} (%{yuzde}) | {hex_k}"

    def _koddan_uygula(self, *args):
        metin = self.kod_input.text.replace("#", "").strip()
        try:
            if len(metin) == 6 and "," not in metin:
                rgb = (int(metin[0:2], 16), int(metin[2:4], 16), int(metin[4:6], 16))
                self._rengi_ayarla(rgb)
            else:
                parcalar = list(map(int, metin.split(",")))
                if len(parcalar) in (3, 4) and all(0 <= c <= 255 for c in parcalar):
                    self._rengi_ayarla(tuple(parcalar))
        except Exception:
            pass

    def _resim_ac(self, *args):
        DosyaSeciciPopup(
            secim_modu="dosya",
            filtre=["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"],
            on_secim=self._resmi_yukle
        ).open()

    def _resmi_yukle(self, yol):
        try:
            pil_img = ImageOps.exif_transpose(PILImage.open(yol))
            pil_img.thumbnail((800, 800))
            self.resim_kutusu.clear_widgets()
            self.resim_kutusu.add_widget(DokunmatikResimDamlalik(pil_img, self._rengi_ayarla))
        except Exception as e:
            self.resim_kutusu.clear_widgets()
            self.resim_kutusu.add_widget(Label(text=f"Resim yüklenemedi: {e}"))

    def _onayla(self, *args):
        if self.on_renk_secildi:
            self.on_renk_secildi(tuple(self.secilen_rgba))
        self.dismiss()

class DokunmatikBolgeTuvali(KivyImage):
    """Hem dikdörtgen, hem serbest çizim hem de elle sabit kök çizgisi belirleyebilen tuval."""
    def __init__(self, pil_img, bilgi_cb=None, **kwargs):
        super().__init__(**kwargs)
        self.pil_img = ImageOps.exif_transpose(pil_img).convert("RGBA")
        self.bilgi_cb = bilgi_cb
        self.allow_stretch = True
        self.keep_ratio = True

        w, h = self.pil_img.size
        tex = Texture.create(size=(w, h), colorfmt="rgba")
        tex.blit_buffer(self.pil_img.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
        tex.flip_vertical()
        self.texture = tex

        self.secim_modu = "serbest"
        self.bolgeler = []
        self.aktif_kutu = None
        self.aktif_noktalar = []
        self.aktif_kok = []
        self.renkler = [
            (0.0, 0.9, 0.46),
            (0.0, 0.69, 1.0),
            (1.0, 0.92, 0.0),
            (1.0, 0.25, 0.51),
            (0.88, 0.25, 0.98),
        ]
        self.bind(pos=self._ciz, size=self._ciz)

    def _ekrandan_resme(self, pos):
        nw, nh = self.norm_image_size
        if nw <= 0 or nh <= 0:
            return None
        img_x = self.center_x - nw / 2.0
        img_y = self.center_y - nh / 2.0
        rel_x = max(0.0, min(1.0, (pos[0] - img_x) / nw))
        rel_y = max(0.0, min(1.0, (pos[1] - img_y) / nh))
        pw, ph = self.pil_img.size
        return (int(rel_x * pw), int((1.0 - rel_y) * ph))

    def _resimden_ekrana(self, rx, ry):
        nw, nh = self.norm_image_size
        pw, ph = self.pil_img.size
        img_x = self.center_x - nw / 2.0
        img_y = self.center_y - nh / 2.0
        return (img_x + (rx / float(pw)) * nw, img_y + (1.0 - (ry / float(ph))) * nh)

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            pt = self._ekrandan_resme(touch.pos)
            if pt:
                if self.secim_modu == "kutu":
                    self.aktif_kutu = [pt[0], pt[1], pt[0], pt[1]]
                    self.aktif_noktalar = []
                elif self.secim_modu == "serbest":
                    self.aktif_noktalar = [pt]
                    self.aktif_kutu = None
                elif self.secim_modu == "kok":
                    self.aktif_kok = [pt]
                self._ciz()
                return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self.collide_point(*touch.pos):
            pt = self._ekrandan_resme(touch.pos)
            if pt:
                if self.secim_modu == "kutu" and self.aktif_kutu is not None:
                    self.aktif_kutu[2], self.aktif_kutu[3] = pt[0], pt[1]
                    self._ciz()
                    return True
                elif self.secim_modu == "serbest" and self.aktif_noktalar:
                    if abs(pt[0] - self.aktif_noktalar[-1][0]) > 2 or abs(pt[1] - self.aktif_noktalar[-1][1]) > 2:
                        self.aktif_noktalar.append(pt)
                        self._ciz()
                    return True
                elif self.secim_modu == "kok" and self.aktif_kok:
                    if abs(pt[0] - self.aktif_kok[-1][0]) > 2 or abs(pt[1] - self.aktif_kok[-1][1]) > 2:
                        self.aktif_kok.append(pt)
                        self._ciz()
                    return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if self.aktif_kutu is not None or self.aktif_noktalar or self.aktif_kok:
            if self.secim_modu == "kok" and len(self.aktif_kok) >= 2:
                if not self.aktif_kutu and not self.aktif_noktalar and self.bolgeler:
                    self.bolgeler[-1]["kok_cizgi"] = list(self.aktif_kok)
                    self.aktif_kok = []
                    if self.bilgi_cb:
                        self.bilgi_cb(f"#{len(self.bolgeler)} Bölgeye elle sabit kenar atandı!")
                elif self.bilgi_cb:
                    self.bilgi_cb("Sabit kenar çizildi. Şimdi '+ BÖLGE EKLE'ye basın.")
            self._ciz()
            return True
        return super().on_touch_up(touch)

    def bolge_ekle(self):
        kok_verisi = list(self.aktif_kok) if len(self.aktif_kok) >= 2 else []
        if self.aktif_kutu:
            x1, y1, x2, y2 = self.aktif_kutu
            rx, ry = min(x1, x2), min(y1, y2)
            rw, rh = abs(x2 - x1), abs(y2 - y1)
            if rw < 5 or rh < 5:
                return False
            self.bolgeler.append({"tip": "kutu", "rect": (rx, ry, rw, rh), "noktalar": [], "kok_cizgi": kok_verisi})
            self.aktif_kutu = None
            self.aktif_kok = []
        elif len(self.aktif_noktalar) >= 3:
            xs = [p[0] for p in self.aktif_noktalar]
            ys = [p[1] for p in self.aktif_noktalar]
            rx, ry = min(xs), min(ys)
            rw, rh = max(xs) - rx, max(ys) - ry
            if rw < 5 or rh < 5:
                return False
            self.bolgeler.append({"tip": "serbest", "rect": (rx, ry, rw, rh), "noktalar": list(self.aktif_noktalar), "kok_cizgi": kok_verisi})
            self.aktif_noktalar = []
            self.aktif_kok = []
        else:
            return False

        self._ciz()
        durum = " (Elle Sabit Kenarlı)" if kok_verisi else ""
        if self.bilgi_cb:
            self.bilgi_cb(f"Kayıtlı Bölge: {len(self.bolgeler)} adet{durum}")
        return True

    def son_sil(self):
        if self.aktif_kok:
            self.aktif_kok = []
        elif self.aktif_kutu is not None or self.aktif_noktalar:
            self.aktif_kutu = None
            self.aktif_noktalar = []
        elif self.bolgeler:
            self.bolgeler.pop()
        self._ciz()
        if self.bilgi_cb:
            self.bilgi_cb(f"Kayıtlı Bölge: {len(self.bolgeler)} adet")

    def tum_bolgeleri_al(self):
        self.bolge_ekle()
        return list(self.bolgeler)

    def _ciz(self, *args):
        self.canvas.after.clear()
        with self.canvas.after:
            for idx, b in enumerate(self.bolgeler):
                r, g, b_col = self.renkler[idx % len(self.renkler)]
                if b["tip"] == "kutu":
                    rx, ry, rw, rh = b["rect"]
                    p1 = self._resimden_ekrana(rx, ry + rh)
                    p2 = self._resimden_ekrana(rx + rw, ry)
                    w_ekran, h_ekran = p2[0] - p1[0], p2[1] - p1[1]
                    Color(r, g, b_col, 0.25)
                    Rectangle(pos=p1, size=(w_ekran, h_ekran))
                    Color(r, g, b_col, 1.0)
                    Line(rectangle=(p1[0], p1[1], w_ekran, h_ekran), width=2)
                else:
                    pts = []
                    for px, py in b["noktalar"]:
                        sx, sy = self._resimden_ekrana(px, py)
                        pts.extend([sx, sy])
                    if len(pts) >= 6:
                        Color(r, g, b_col, 1.0)
                        Line(points=pts, close=True, width=2.2)

                if b.get("kok_cizgi"):
                    k_pts = []
                    for kx, ky in b["kok_cizgi"]:
                        sx, sy = self._resimden_ekrana(kx, ky)
                        k_pts.extend([sx, sy])
                    if len(k_pts) >= 4:
                        Color(1.0, 0.18, 0.18, 1.0)
                        Line(points=k_pts, width=3.5)

            if self.aktif_kutu:
                x1, y1, x2, y2 = self.aktif_kutu
                rx, ry = min(x1, x2), min(y1, y2)
                rw, rh = abs(x2 - x1), abs(y2 - y1)
                if rw > 2 and rh > 2:
                    p1 = self._resimden_ekrana(rx, ry + rh)
                    p2 = self._resimden_ekrana(rx + rw, ry)
                    Color(1, 1, 1, 0.25)
                    Rectangle(pos=p1, size=(p2[0] - p1[0], p2[1] - p1[1]))
                    Color(1, 1, 1, 1.0)
                    Line(rectangle=(p1[0], p1[1], p2[0] - p1[0], p2[1] - p1[1]), width=1.8)

            if len(self.aktif_noktalar) >= 2:
                pts = []
                for px, py in self.aktif_noktalar:
                    sx, sy = self._resimden_ekrana(px, py)
                    pts.extend([sx, sy])
                Color(1, 1, 1, 1.0)
                Line(points=pts, close=True, width=1.8)

            if len(self.aktif_kok) >= 2:
                k_pts = []
                for kx, ky in self.aktif_kok:
                    sx, sy = self._resimden_ekrana(kx, ky)
                    k_pts.extend([sx, sy])
                Color(1.0, 0.18, 0.18, 1.0)
                Line(points=k_pts, width=3.5)
class CokluBolgeSeciciPopup(Popup):
    """Resim üzerinde serbest çizim, kutu ve elle sabit kök çizgisi belirleten pencere."""
    def __init__(self, resim_yolu, on_tamam=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Hareketli Bölgeleri & Sabit Kökü Seçin"
        self.size_hint = (0.96, 0.94)
        self.on_tamam = on_tamam

        ana = BoxLayout(orientation="vertical", spacing=6, padding=6)
        self.bilgi_lbl = Label(
            text="Bölgeyi çizin, isterseniz 'Sabit Kök' seçip sabit kenarı çizin.",
            size_hint_y=None, height="32dp", font_size="12sp", halign="center"
        )
        self.bilgi_lbl.bind(width=lambda inst, val: setattr(inst, "text_size", (val - 10, None)))
        ana.add_widget(self.bilgi_lbl)

        pil_img = PILImage.open(resim_yolu)
        self.tuval = DokunmatikBolgeTuvali(pil_img, bilgi_cb=lambda m: setattr(self.bilgi_lbl, "text", m))
        ana.add_widget(self.tuval)

        orta = BoxLayout(size_hint_y=None, height="42dp", spacing=5)
        self.btn_mod = Button(text="Mod: Serbest Çizim", size_hint_x=0.40, background_color=(0.22, 0.45, 0.72, 1), font_size="11.5sp", bold=True)
        btn_ekle = Button(text="+ BÖLGE EKLE", size_hint_x=0.38, background_color=(0.9, 0.45, 0.1, 1), font_size="11.5sp", bold=True)
        btn_sil = Button(text="Sil", size_hint_x=0.22, background_color=(0.75, 0.2, 0.2, 1), font_size="12sp")

        self.btn_mod.bind(on_release=self._mod_degistir)
        btn_ekle.bind(on_release=lambda *a: self.tuval.bolge_ekle())
        btn_sil.bind(on_release=lambda *a: self.tuval.son_sil())

        orta.add_widget(self.btn_mod)
        orta.add_widget(btn_ekle)
        orta.add_widget(btn_sil)
        ana.add_widget(orta)

        alt = BoxLayout(size_hint_y=None, height="44dp", spacing=6)
        btn_iptal = Button(text="İptal", background_color=(0.6, 0.2, 0.2, 1))
        btn_ok = Button(text="SEÇİMİ TAMAMLA", background_color=(0.15, 0.65, 0.3, 1), bold=True)
        btn_iptal.bind(on_release=lambda *a: self.dismiss())
        btn_ok.bind(on_release=self._bitir)
        alt.add_widget(btn_iptal)
        alt.add_widget(btn_ok)
        ana.add_widget(alt)

        self.content = ana

    def _mod_degistir(self, *a):
        if self.tuval.secim_modu == "serbest":
            self.tuval.secim_modu = "kutu"
            self.btn_mod.text = "Mod: Kutu (Köşeli)"
            self.btn_mod.background_color = (0.35, 0.35, 0.55, 1)
        elif self.tuval.secim_modu == "kutu":
            self.tuval.secim_modu = "kok"
            self.btn_mod.text = "Mod: Sabit Kök Çiz"
            self.btn_mod.background_color = (0.82, 0.20, 0.22, 1)
        else:
            self.tuval.secim_modu = "serbest"
            self.btn_mod.text = "Mod: Serbest Çizim"
            self.btn_mod.background_color = (0.22, 0.45, 0.72, 1)

    def _bitir(self, *args):
        secilenler = self.tuval.tum_bolgeleri_al()
        if not secilenler:
            self.bilgi_lbl.text = "Lütfen en az 1 bölge çizin!"
            return
        self.dismiss()
        if self.on_tamam:
            try:
                self.on_tamam(secilenler)
            except Exception as e:
                print("Bölge ayar ekranı açılış hatası:", e)


class HizalamaTuvali(Widget):
    """Sanal ızgara, merkez artısı, hayalet katman ve döndürme/kaydırma destekli hizalama tuvali."""
    def __init__(self, bilgi_cb=None, **kwargs):
        super().__init__(**kwargs)
        self.bilgi_cb = bilgi_cb
        self.aktif_tex = None
        self.hayalet_tex = None
        self.resim_w = 100
        self.resim_h = 100
        self.dx = 0
        self.dy = 0
        self.aci = 0.0
        self.izgara_bolum = 8
        self.hayalet_opaklik = 0.35
        self._dokunma_baslangic = None
        self._baslangic_offset = (0, 0)
        self.bind(pos=self._ciz, size=self._ciz)

    def kare_yukle(self, aktif_pil, hayalet_pil=None):
        self.dx = 0
        self.dy = 0
        self.aci = 0.0
        aktif_rgba = ImageOps.exif_transpose(aktif_pil).convert("RGBA")
        self.resim_w, self.resim_h = aktif_rgba.size

        tex = Texture.create(size=(self.resim_w, self.resim_h), colorfmt="rgba")
        tex.blit_buffer(aktif_rgba.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
        tex.flip_vertical()
        self.aktif_tex = tex

        if hayalet_pil is not None:
            h_rgba = ImageOps.exif_transpose(hayalet_pil).convert("RGBA")
            htex = Texture.create(size=h_rgba.size, colorfmt="rgba")
            htex.blit_buffer(h_rgba.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
            htex.flip_vertical()
            self.hayalet_tex = htex
        else:
            self.hayalet_tex = None

        self._ciz()

    def _tuval_olcegi(self):
        if self.width <= 0 or self.height <= 0 or self.resim_w <= 0 or self.resim_h <= 0:
            return 1.0, 0, 0, 100, 100
        oran = min(self.width / float(self.resim_w), self.height / float(self.resim_h))
        gw = self.resim_w * oran
        gh = self.resim_h * oran
        gx = self.x + (self.width - gw) / 2.0
        gy = self.y + (self.height - gh) / 2.0
        return oran, gx, gy, gw, gh

    def ince_kaydir(self, adim_x, adim_y):
        self.dx += adim_x
        self.dy += adim_y
        self._ciz()

    def aci_degistir(self, delta_aci, mutlak=False):
        if mutlak:
            self.aci = round(float(delta_aci), 1)
        else:
            self.aci = round(max(-45.0, min(45.0, self.aci + delta_aci)), 1)
        self._ciz()

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self._dokunma_baslangic = touch.pos
            self._baslangic_offset = (self.dx, self.dy)
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self._dokunma_baslangic is not None:
            oran, _, _, _, _ = self._tuval_olcegi()
            fark_x = (touch.pos[0] - self._dokunma_baslangic[0]) / max(0.01, oran)
            fark_y = -(touch.pos[1] - self._dokunma_baslangic[1]) / max(0.01, oran)
            self.dx = int(round(self._baslangic_offset[0] + fark_x))
            self.dy = int(round(self._baslangic_offset[1] + fark_y))
            self._ciz()
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if self._dokunma_baslangic is not None:
            self._dokunma_baslangic = None
            return True
        return super().on_touch_up(touch)

    def _ciz(self, *args):
        self.canvas.clear()
        oran, gx, gy, gw, gh = self._tuval_olcegi()

        with self.canvas:
            Color(0.11, 0.11, 0.13, 1.0)
            Rectangle(pos=(gx, gy), size=(gw, gh))

            if self.hayalet_tex and self.hayalet_opaklik > 0.01:
                Color(0.4, 0.85, 1.0, self.hayalet_opaklik)
                Rectangle(pos=(gx, gy), size=(gw, gh), texture=self.hayalet_tex)

            if self.aktif_tex:
                ekran_dx = self.dx * oran
                ekran_dy = -self.dy * oran
                rx = gx + ekran_dx
                ry = gy + ekran_dy
                PushMatrix()
                Rotate(angle=self.aci, origin=(rx + gw / 2.0, ry + gh / 2.0), axis=(0, 0, 1))
                Color(1.0, 1.0, 1.0, 1.0)
                Rectangle(pos=(rx, ry), size=(gw, gh), texture=self.aktif_tex)
                PopMatrix()

            if self.izgara_bolum > 1:
                Color(1.0, 1.0, 1.0, 0.20)
                adim_x = gw / float(self.izgara_bolum)
                adim_y = gh / float(self.izgara_bolum)
                for i in range(1, self.izgara_bolum):
                    Line(points=[gx + i * adim_x, gy, gx + i * adim_x, gy + gh], width=1)
                    Line(points=[gx, gy + i * adim_y, gx + gw, gy + i * adim_y], width=1)

            cx = gx + gw / 2.0
            cy = gy + gh / 2.0
            Color(1.0, 0.25, 0.25, 0.85)
            Line(points=[cx, gy, cx, gy + gh], width=1.4)
            Line(points=[gx, cy, gx + gw, cy], width=1.4)
            Color(0.2, 0.9, 0.4, 0.9)
            Line(rectangle=(gx, gy, gw, gh), width=1.5)

        if self.bilgi_cb:
            self.bilgi_cb(self.dx, self.dy, self.aci)
class ManuelHizalamaPopup(Popup):
    """Klasördeki kareleri veya tek dosyayı sanal ızgara, döndürme, hayalet katman ve canlı önizleme ile hizalayan pencere."""
    def __init__(self, kaynak_klasor, log_cb=print, **kwargs):
        super().__init__(**kwargs)
        self.title = "Manuel Kare Hizalayıcı & Döndürücü"
        self.size_hint = (0.98, 0.96)
        self.log_cb = log_cb

        uzantilar = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')
        if os.path.isfile(kaynak_klasor):
            self.kaynak_klasor = os.path.dirname(kaynak_klasor)
            dosyalar = [os.path.basename(kaynak_klasor)]
        else:
            self.kaynak_klasor = kaynak_klasor
            try:
                ham_liste = os.listdir(kaynak_klasor)
            except Exception as e:
                ham_liste = []
                self.log_cb(f"Klasör okuma hatası: {e}")
            dosyalar = [f for f in ham_liste if f.lower().endswith(uzantilar)]
            dosyalar.sort(key=lambda m: [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', m)])

        import motor
        self.cikis_klasor = motor.guvenli_cikti_klasoru(self.kaynak_klasor, ek_etiket="hizali")
        self.dosyalar = dosyalar
        self.indeks = 0
        self.kaydedilen_yollar = []
        self._oynatma_ev = None
        self._oynatma_idx = 0
        self._yedek_durum = None
        self._onizleme_onbellek = {}

        ana = BoxLayout(orientation="vertical", spacing=4, padding=6)

        self.ust_lbl = Label(
            text="", size_hint_y=None, height="30dp", font_size="12.5sp", bold=True, halign="center"
        )
        self.ust_lbl.bind(width=lambda inst, val: setattr(inst, "text_size", (val - 10, None)))
        ana.add_widget(self.ust_lbl)

        ayar_bar = BoxLayout(size_hint_y=None, height="34dp", spacing=6)
        self.izgara_secenekleri = [4, 8, 12, 16, 0]
        self.izgara_idx = 1
        self.btn_izgara = Button(text="Izgara: 8x8", size_hint_x=0.38, font_size="12sp", background_color=(0.2, 0.35, 0.45, 1))
        self.btn_izgara.bind(on_release=self._izgara_degistir)

        hayalet_lbl = Label(text="Gölge:", size_hint_x=0.20, font_size="12sp")
        self.hayalet_sld = Slider(min=0.0, max=0.85, value=0.35, step=0.05, size_hint_x=0.42)
        self.hayalet_sld.bind(value=self._hayalet_opaklik_degistir)

        ayar_bar.add_widget(self.btn_izgara)
        ayar_bar.add_widget(hayalet_lbl)
        ayar_bar.add_widget(self.hayalet_sld)
        ana.add_widget(ayar_bar)

        self.tuval = HizalamaTuvali(bilgi_cb=self._koord_guncelle)
        ana.add_widget(self.tuval)

        aci_bar = BoxLayout(size_hint_y=None, height="38dp", spacing=4)
        btn_sol15 = Button(text="Sol 15°", size_hint_x=0.18, font_size="11.5sp", background_color=(0.35, 0.25, 0.45, 1))
        btn_sol1 = Button(text="-1°", size_hint_x=0.13, font_size="12sp", background_color=(0.28, 0.22, 0.38, 1))
        self.aci_sld = Slider(min=-25.0, max=25.0, value=0.0, step=0.5, size_hint_x=0.38)
        btn_sag1 = Button(text="+1°", size_hint_x=0.13, font_size="12sp", background_color=(0.28, 0.22, 0.38, 1))
        btn_sag15 = Button(text="Sağ 15°", size_hint_x=0.18, font_size="11.5sp", background_color=(0.35, 0.25, 0.45, 1))

        btn_sol15.bind(on_release=lambda *a: self._aci_adim(15.0))
        btn_sol1.bind(on_release=lambda *a: self._aci_adim(1.0))
        btn_sag1.bind(on_release=lambda *a: self._aci_adim(-1.0))
        btn_sag15.bind(on_release=lambda *a: self._aci_adim(-15.0))
        self.aci_sld.bind(value=self._aci_surguden)

        aci_bar.add_widget(btn_sol15)
        aci_bar.add_widget(btn_sol1)
        aci_bar.add_widget(self.aci_sld)
        aci_bar.add_widget(btn_sag1)
        aci_bar.add_widget(btn_sag15)
        ana.add_widget(aci_bar)

        yon_bar = BoxLayout(size_hint_y=None, height="38dp", spacing=4)
        for yazi, adx, ady in [
            ("Sol (-1)", -1, 0),
            ("Sağ (+1)", 1, 0),
            ("Yukarı (-1)", 0, -1),
            ("Aşağı (+1)", 0, 1),
            ("Sıfırla", 0, 0)
        ]:
            b = Button(text=yazi, font_size="11.5sp", background_color=(0.24, 0.30, 0.38, 1))
            if yazi == "Sıfırla":
                b.bind(on_release=lambda *a: self._sifirla())
            else:
                b.bind(on_release=lambda *a, x=adx, y=ady: self.tuval.ince_kaydir(x, y))
            yon_bar.add_widget(b)
        ana.add_widget(yon_bar)

        alt = BoxLayout(size_hint_y=None, height="44dp", spacing=4)
        btn_kapat = Button(text="Kapat", size_hint_x=0.22, font_size="12.5sp", background_color=(0.65, 0.2, 0.2, 1))
        self.btn_onizle = Button(text="Oynat", size_hint_x=0.24, font_size="12.5sp", background_color=(0.2, 0.45, 0.75, 1))
        btn_atla = Button(text="Atla", size_hint_x=0.20, font_size="12.5sp", background_color=(0.45, 0.45, 0.2, 1))
        btn_kaydet = Button(text="KAYDET & İLERİ", size_hint_x=0.34, font_size="12.5sp", background_color=(0.15, 0.65, 0.3, 1), bold=True)

        btn_kapat.bind(on_release=lambda *a: self._kapat())
        self.btn_onizle.bind(on_release=self._onizleme_toggle)
        btn_atla.bind(on_release=lambda *a: self._sonraki_kare(kaydet=False))
        btn_kaydet.bind(on_release=lambda *a: self._sonraki_kare(kaydet=True))

        alt.add_widget(btn_kapat)
        alt.add_widget(self.btn_onizle)
        alt.add_widget(btn_atla)
        alt.add_widget(btn_kaydet)
        ana.add_widget(alt)

        self.content = ana
        if self.dosyalar:
            self._mevcut_kareyi_goster()
        else:
            self.ust_lbl.text = "Klasörde uygun resim bulunamadı!"

    def _izgara_degistir(self, *args):
        self.izgara_idx = (self.izgara_idx + 1) % len(self.izgara_secenekleri)
        bolum = self.izgara_secenekleri[self.izgara_idx]
        self.tuval.izgara_bolum = bolum
        self.btn_izgara.text = f"Izgara: {bolum}x{bolum}" if bolum > 0 else "Izgara: Kapalı"
        self.tuval._ciz()

    def _hayalet_opaklik_degistir(self, inst, val):
        self.tuval.hayalet_opaklik = float(val)
        self.tuval._ciz()

    def _aci_adim(self, delta):
        yeni = max(-25.0, min(25.0, round(self.tuval.aci + delta, 1)))
        self.aci_sld.value = yeni

    def _aci_surguden(self, inst, val):
        self.tuval.aci_degistir(val, mutlak=True)

    def _sifirla(self):
        self._onizleme_durdur()
        self.tuval.dx = 0
        self.tuval.dy = 0
        self.aci_sld.value = 0.0
        self.tuval.aci_degistir(0.0, mutlak=True)

    def _koord_guncelle(self, dx, dy, aci):
        if self._oynatma_ev is not None:
            return
        if self.dosyalar and self.indeks < len(self.dosyalar):
            ad = self.dosyalar[self.indeks]
            yon_metni = f"{abs(aci):.1f}° Sol" if aci > 0.05 else (f"{abs(aci):.1f}° Sağ" if aci < -0.05 else "0°")
            self.ust_lbl.text = f"[{self.indeks + 1}/{len(self.dosyalar)}] {ad} | X={dx}, Y={dy} | Açı: {yon_metni}"

    def _mevcut_kareyi_goster(self):
        self._onizleme_durdur()
        if self.indeks >= len(self.dosyalar):
            self.log_cb(f"TAMAMLANDI! Hizalı kareler '{os.path.basename(self.cikis_klasor)}' klasörüne kaydedildi.")
            self.dismiss()
            return

        aktif_yol = os.path.join(self.kaynak_klasor, self.dosyalar[self.indeks])
        aktif_pil = PILImage.open(aktif_yol)
        son_yol = self.kaydedilen_yollar[-1] if self.kaydedilen_yollar else None
        hayalet_pil = PILImage.open(son_yol) if (son_yol and os.path.exists(son_yol)) else None

        self.tuval.kare_yukle(aktif_pil, hayalet_pil)

        if self._yedek_durum is not None:
            dx, dy, aci = self._yedek_durum
            self._yedek_durum = None
            self.tuval.dx = dx
            self.tuval.dy = dy
            self.aci_sld.value = aci
            self.tuval.aci_degistir(aci, mutlak=True)
        else:
            self.aci_sld.value = 0.0

    def _onizleme_toggle(self, *args):
        if self._oynatma_ev is not None:
            self._onizleme_durdur()
            self._mevcut_kareyi_goster()
            return

        if len(self.kaydedilen_yollar) < 2:
            self.ust_lbl.text = "Önizleme için en az 2 kare kaydetmiş olmalısınız!"
            return

        self._yedek_durum = (self.tuval.dx, self.tuval.dy, self.tuval.aci)
        self._oynatma_idx = 0
        self.btn_onizle.text = "Durdur"
        self.btn_onizle.background_color = (0.85, 0.45, 0.1, 1)
        self._oynatma_ev = Clock.schedule_interval(self._onizleme_kare_ciz, 0.14)

    def _onizleme_kare_ciz(self, dt):
        if not self.kaydedilen_yollar:
            self._onizleme_durdur()
            return
        idx = self._oynatma_idx % len(self.kaydedilen_yollar)
        yol = self.kaydedilen_yollar[idx]
        if yol not in self._onizleme_onbellek and os.path.exists(yol):
            pil_img = ImageOps.exif_transpose(PILImage.open(yol)).convert("RGBA")
            tex = Texture.create(size=pil_img.size, colorfmt="rgba")
            tex.blit_buffer(pil_img.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
            tex.flip_vertical()
            self._onizleme_onbellek[yol] = tex

        if yol in self._onizleme_onbellek:
            self.tuval.dx = 0
            self.tuval.dy = 0
            self.tuval.aci = 0.0
            self.tuval.hayalet_tex = None
            self.tuval.aktif_tex = self._onizleme_onbellek[yol]
            self.tuval._ciz()
            self.ust_lbl.text = f"ÖNİZLEME OYNATILIYOR: Kare {idx + 1}/{len(self.kaydedilen_yollar)}"
            self._oynatma_idx += 1

    def _onizleme_durdur(self):
        if self._oynatma_ev is not None:
            self._oynatma_ev.cancel()
            self._oynatma_ev = None
        self._onizleme_onbellek.clear()
        self.btn_onizle.text = "Oynat"
        self.btn_onizle.background_color = (0.2, 0.45, 0.75, 1)

    def _sonraki_kare(self, kaydet=True):
        self._onizleme_durdur()
        if not self.dosyalar or self.indeks >= len(self.dosyalar):
            self.dismiss()
            return

        dosya_adi = self.dosyalar[self.indeks]
        kaynak_yol = os.path.join(self.kaynak_klasor, dosya_adi)
        ad_kok, _ = os.path.splitext(dosya_adi)
        hedef_yol = os.path.join(self.cikis_klasor, f"{ad_kok}.png")

        if kaydet:
            import motor
            motor.tek_kare_kaydir_ve_kaydet(kaynak_yol, hedef_yol, self.tuval.dx, self.tuval.dy, self.tuval.aci)
            self.kaydedilen_yollar.append(hedef_yol)
            self.log_cb(f" — Hizalandı: {dosya_adi} (X={self.tuval.dx}, Y={self.tuval.dy}, Açı={self.tuval.aci}°)")

        self.indeks += 1
        self._mevcut_kareyi_goster()

    def _kapat(self):
        self._onizleme_durdur()
        self.dismiss()

class SilgiTuvali(Widget):
    """Şeffaf PNG üzerinde yakınlaştırma, kaydırma, silme ve orijinalden geri getirme (onarma) destekli tuval."""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.pil_img = None
        self.orijinal_pil = None
        self.orijinal_alpha = None
        self.gecmis = []
        self.tex = None
        self.dama_tex = None
        self.resim_w = 100
        self.resim_h = 100
        self.firca_yaricap = 18
        self.mod = "sil"
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self._son_nokta = None
        self._son_ekran_pos = None
        self._imlec_pos = None
        self._dama_olustur()
        self.bind(pos=self._ciz, size=self._ciz)

    def _dama_olustur(self):
        boyut = 32
        dama = PILImage.new("RGB", (boyut, boyut), (205, 205, 205))
        for y in range(boyut):
            for x in range(boyut):
                if (x // 16 + y // 16) % 2 == 1:
                    dama.putpixel((x, y), (145, 145, 145))
        tex = Texture.create(size=(boyut, boyut), colorfmt="rgb")
        tex.blit_buffer(dama.tobytes(), colorfmt="rgb", bufferfmt="ubyte")
        tex.wrap = 'repeat'
        self.dama_tex = tex

    def resim_yukle(self, pil_img):
        rgba = ImageOps.exif_transpose(pil_img).convert("RGBA")
        self.orijinal_pil = rgba.copy()
        self.orijinal_alpha = rgba.split()[3].copy()
        self.pil_img = rgba
        self.gecmis = []
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.resim_w, self.resim_h = self.pil_img.size
        self._doku_guncelle()

    def zoom_ayarla(self, yeni_zoom):
        self.zoom = max(1.0, min(6.0, float(yeni_zoom)))
        if self.zoom == 1.0:
            self.pan_x = 0.0
            self.pan_y = 0.0
        self._ciz()

    def _doku_guncelle(self):
        if self.pil_img is None:
            return
        tex = Texture.create(size=(self.resim_w, self.resim_h), colorfmt="rgba")
        tex.blit_buffer(self.pil_img.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
        tex.flip_vertical()
        self.tex = tex
        self._ciz()

    def _tuval_olcegi(self):
        if self.width <= 0 or self.height <= 0 or self.resim_w <= 0 or self.resim_h <= 0:
            return 1.0, 0, 0, 100, 100
        temel_oran = min(self.width / float(self.resim_w), self.height / float(self.resim_h))
        oran = temel_oran * self.zoom
        gw = self.resim_w * oran
        gh = self.resim_h * oran
        gx = self.x + (self.width - gw) / 2.0 + self.pan_x
        gy = self.y + (self.height - gh) / 2.0 + self.pan_y
        return oran, gx, gy, gw, gh

    def _ekrandan_resme(self, pos):
        oran, gx, gy, gw, gh = self._tuval_olcegi()
        if gw <= 0 or gh <= 0:
            return None
        rx = int((pos[0] - gx) / oran)
        ry = int((gh - (pos[1] - gy)) / oran)
        if 0 <= rx < self.resim_w and 0 <= ry < self.resim_h:
            return (rx, ry)
        return None

    def _firca_uygula(self, p1, p2):
        if self.pil_img is None:
            return
        from PIL import ImageDraw
        r, g, b, a = self.pil_img.split()
        cap = max(1, int(self.firca_yaricap))

        if self.mod == "sil":
            cizim = ImageDraw.Draw(a)
            cizim.line([p1, p2], fill=0, width=cap * 2)
            cizim.ellipse([p2[0] - cap, p2[1] - cap, p2[0] + cap, p2[1] + cap], fill=0)
            self.pil_img = PILImage.merge("RGBA", (r, g, b, a))
        elif self.mod == "onar" and self.orijinal_alpha is not None:
            firca_mask = PILImage.new("L", (self.resim_w, self.resim_h), 0)
            cizim = ImageDraw.Draw(firca_mask)
            cizim.line([p1, p2], fill=255, width=cap * 2)
            cizim.ellipse([p2[0] - cap, p2[1] - cap, p2[0] + cap, p2[1] + cap], fill=255)
            yeni_a = PILImage.composite(self.orijinal_alpha, a, firca_mask)
            self.pil_img = PILImage.merge("RGBA", (r, g, b, yeni_a))

        self._doku_guncelle()
    def geri_al(self):
        if self.gecmis:
            self.pil_img = self.gecmis.pop()
            self._doku_guncelle()

    def sifirla(self):
        if self.orijinal_pil is not None:
            self.gecmis.append(self.pil_img.copy())
            self.pil_img = self.orijinal_pil.copy()
            self.zoom = 1.0
            self.pan_x = 0.0
            self.pan_y = 0.0
            self._doku_guncelle()

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos) and self.pil_img is not None:
            if self.mod == "kaydir":
                self._son_ekran_pos = touch.pos
                return True

            self._imlec_pos = touch.pos
            pt = self._ekrandan_resme(touch.pos)
            if pt:
                if len(self.gecmis) >= 15:
                    self.gecmis.pop(0)
                self.gecmis.append(self.pil_img.copy())
                self._son_nokta = pt
                self._firca_uygula(pt, pt)
                return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self.mod == "kaydir" and self._son_ekran_pos is not None:
            self.pan_x += touch.pos[0] - self._son_ekran_pos[0]
            self.pan_y += touch.pos[1] - self._son_ekran_pos[1]
            self._son_ekran_pos = touch.pos
            self._ciz()
            return True

        if self._son_nokta is not None and self.collide_point(*touch.pos):
            self._imlec_pos = touch.pos
            pt = self._ekrandan_resme(touch.pos)
            if pt:
                self._firca_uygula(self._son_nokta, pt)
                self._son_nokta = pt
                return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if self._son_ekran_pos is not None:
            self._son_ekran_pos = None
            return True
        if self._son_nokta is not None:
            self._son_nokta = None
            self._imlec_pos = None
            self._ciz()
            return True
        return super().on_touch_up(touch)

    def _ciz(self, *args):
        self.canvas.clear()
        oran, gx, gy, gw, gh = self._tuval_olcegi()
        with self.canvas:
            if self.dama_tex:
                Color(1, 1, 1, 1)
                self.dama_tex.uvsize = (max(1, gw / 24.0), max(1, gh / 24.0))
                Rectangle(pos=(gx, gy), size=(gw, gh), texture=self.dama_tex)

            if self.tex:
                Color(1, 1, 1, 1)
                Rectangle(pos=(gx, gy), size=(gw, gh), texture=self.tex)

            Color(0.2, 0.85, 1.0, 0.9)
            Line(rectangle=(gx, gy, gw, gh), width=1.5)

            if self._imlec_pos and self.mod in ("sil", "onar"):
                if self.mod == "sil":
                    Color(1.0, 0.25, 0.25, 0.95)
                else:
                    Color(0.2, 0.95, 0.45, 0.95)
                Line(circle=(self._imlec_pos[0], self._imlec_pos[1], self.firca_yaricap * oran), width=1.8)

class SeffafSilgiPopup(Popup):
    """Yakınlaştırma, kaydırma, silme ve onarma modlarıyla şeffaf resim kalıntılarını temizleyen pencere."""
    def __init__(self, kaynak_klasor, log_cb=print, **kwargs):
        super().__init__(**kwargs)
        self.title = "Şeffaf Resim Kalıntı Silgisi & Onarıcı"
        self.size_hint = (0.98, 0.96)
        self.log_cb = log_cb

        uzantilar = ('.png', '.webp')
        if os.path.isfile(kaynak_klasor):
            self.kaynak_klasor = os.path.dirname(kaynak_klasor)
            dosyalar = [os.path.basename(kaynak_klasor)]
        else:
            self.kaynak_klasor = kaynak_klasor
            try:
                ham = os.listdir(kaynak_klasor)
            except Exception as e:
                ham = []
                self.log_cb(f"Klasör okuma hatası: {e}")
            dosyalar = [f for f in ham if f.lower().endswith(uzantilar)]
            dosyalar.sort(key=lambda m: [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', m)])

        self.dosyalar = dosyalar
        self.indeks = 0

        ana = BoxLayout(orientation="vertical", spacing=4, padding=6)

        self.ust_lbl = Label(
            text="", size_hint_y=None, height="28dp", font_size="12.5sp", bold=True, halign="center"
        )
        self.ust_lbl.bind(width=lambda inst, val: setattr(inst, "text_size", (val - 10, None)))
        ana.add_widget(self.ust_lbl)

        mod_bar = BoxLayout(size_hint_y=None, height="38dp", spacing=4)
        self.btn_sil = Button(text="Sil", size_hint_x=0.20, font_size="12sp", bold=True, background_color=(0.85, 0.25, 0.25, 1))
        self.btn_onar = Button(text="Onar", size_hint_x=0.20, font_size="12sp", bold=True, background_color=(0.25, 0.30, 0.35, 1))
        self.btn_kaydir = Button(text="Kaydır", size_hint_x=0.22, font_size="12sp", bold=True, background_color=(0.25, 0.30, 0.35, 1))
        btn_geri = Button(text="Geri Al", size_hint_x=0.19, font_size="11.5sp", background_color=(0.35, 0.35, 0.55, 1))
        btn_sifir = Button(text="Sıfırla", size_hint_x=0.19, font_size="11.5sp", background_color=(0.45, 0.28, 0.28, 1))

        self.btn_sil.bind(on_release=lambda *a: self._mod_sec("sil"))
        self.btn_onar.bind(on_release=lambda *a: self._mod_sec("onar"))
        self.btn_kaydir.bind(on_release=lambda *a: self._mod_sec("kaydir"))
        btn_geri.bind(on_release=lambda *a: self.tuval.geri_al())
        btn_sifir.bind(on_release=lambda *a: self._tumunu_sifirla())

        mod_bar.add_widget(self.btn_sil)
        mod_bar.add_widget(self.btn_onar)
        mod_bar.add_widget(self.btn_kaydir)
        mod_bar.add_widget(btn_geri)
        mod_bar.add_widget(btn_sifir)
        ana.add_widget(mod_bar)

        surgu_bar = BoxLayout(size_hint_y=None, height="36dp", spacing=4)
        self.firca_lbl = Label(text="Çap: 18", size_hint_x=0.18, font_size="11.5sp", bold=True)
        self.firca_sld = Slider(min=2, max=80, value=18, step=1, size_hint_x=0.32)
        self.firca_sld.bind(value=self._firca_degistir)

        self.zoom_lbl = Label(text="Zoom: 1.0x", size_hint_x=0.22, font_size="11.5sp", bold=True)
        self.zoom_sld = Slider(min=1.0, max=5.0, value=1.0, step=0.25, size_hint_x=0.28)
        self.zoom_sld.bind(value=self._zoom_degistir)

        surgu_bar.add_widget(self.firca_lbl)
        surgu_bar.add_widget(self.firca_sld)
        surgu_bar.add_widget(self.zoom_lbl)
        surgu_bar.add_widget(self.zoom_sld)
        ana.add_widget(surgu_bar)

        from kivy.uix.stencilview import StencilView
        cerceve = StencilView()
        self.tuval = SilgiTuvali()
        cerceve.bind(pos=self.tuval.setter("pos"), size=self.tuval.setter("size"))
        cerceve.add_widget(self.tuval)
        ana.add_widget(cerceve)

        alt = BoxLayout(size_hint_y=None, height="46dp", spacing=6)
        btn_kapat = Button(text="Kapat", size_hint_x=0.22, font_size="12.5sp", background_color=(0.65, 0.2, 0.2, 1))
        btn_atla = Button(text="Atla", size_hint_x=0.30, font_size="12.5sp", background_color=(0.45, 0.45, 0.2, 1))
        btn_kaydet = Button(text="KAYDET & İLERİ", size_hint_x=0.48, font_size="12.5sp", background_color=(0.15, 0.65, 0.3, 1), bold=True)

        btn_kapat.bind(on_release=lambda *a: self.dismiss())
        btn_atla.bind(on_release=lambda *a: self._sonraki(kaydet=False))
        btn_kaydet.bind(on_release=lambda *a: self._sonraki(kaydet=True))

        alt.add_widget(btn_kapat)
        alt.add_widget(btn_atla)
        alt.add_widget(btn_kaydet)
        ana.add_widget(alt)

        self.content = ana
        if self.dosyalar:
            self._kare_goster()
        else:
            self.ust_lbl.text = "Klasörde şeffaf PNG/WEBP bulunamadı!"
    def _mod_sec(self, yeni_mod):
        self.tuval.mod = yeni_mod
        pasif = (0.25, 0.30, 0.35, 1)
        self.btn_sil.background_color = (0.85, 0.25, 0.25, 1) if yeni_mod == "sil" else pasif
        self.btn_onar.background_color = (0.18, 0.70, 0.35, 1) if yeni_mod == "onar" else pasif
        self.btn_kaydir.background_color = (0.20, 0.55, 0.85, 1) if yeni_mod == "kaydir" else pasif

    def _firca_degistir(self, inst, val):
        cap = int(val)
        self.tuval.firca_yaricap = cap
        self.firca_lbl.text = f"Çap: {cap}"

    def _zoom_degistir(self, inst, val):
        z = round(float(val), 2)
        self.tuval.zoom_ayarla(z)
        self.zoom_lbl.text = f"Zoom: {z:.1f}x"

    def _tumunu_sifirla(self):
        self.zoom_sld.value = 1.0
        self.tuval.sifirla()

    def _kare_goster(self):
        if self.indeks >= len(self.dosyalar):
            self.log_cb("TAMAMLANDI! Tüm şeffaf resimler gözden geçirildi.")
            self.dismiss()
            return
        ad = self.dosyalar[self.indeks]
        yol = os.path.join(self.kaynak_klasor, ad)
        self.ust_lbl.text = f"[{self.indeks + 1}/{len(self.dosyalar)}] {ad}"
        self.zoom_sld.value = 1.0
        self._mod_sec("sil")
        try:
            pil_img = PILImage.open(yol)
            self.tuval.resim_yukle(pil_img)
        except Exception as e:
            self.log_cb(f"Resim açılamadı ({ad}): {e}")

    def _sonraki(self, kaydet=True):
        if not self.dosyalar or self.indeks >= len(self.dosyalar):
            self.dismiss()
            return

        ad = self.dosyalar[self.indeks]
        yol = os.path.join(self.kaynak_klasor, ad)

        if kaydet and self.tuval.pil_img is not None:
            try:
                ad_kok, _ = os.path.splitext(yol)
                hedef = f"{ad_kok}.png"
                self.tuval.pil_img.save(hedef, "PNG")
                self.log_cb(f" — Kalıntılar temizlendi: {os.path.basename(hedef)}")
            except Exception as e:
                self.log_cb(f" — Kayıt hatası ({ad}): {e}")
        else:
            self.log_cb(f" — Atlandı: {ad}")

        self.indeks += 1
        self._kare_goster()

class BoyamaTuvali(Widget):
    """Şeffaf PNG üzerinde çizim, simetri (ayna), metin ekleme ve yüzen kes/kopyala/yapıştır tuvali."""
    def __init__(self, renk_degisti_cb=None, durum_cb=None, sabitle_cb=None, **kwargs):
        super().__init__(**kwargs)
        self.renk_degisti_cb = renk_degisti_cb
        self.durum_cb = durum_cb
        self.sabitle_cb = sabitle_cb
        self.pil_img = None
        self.gecmis = []
        self.tex = None
        self.dama_tex = None
        self.resim_w = 100
        self.resim_h = 100

        self.mod = "firca"
        self.simetri_modu = "yok"
        self.aktif_renk = (255, 0, 0, 255)
        self.firca_yaricap = 12
        self.sekil_dolu = True
        self.kenar_sayisi = 5
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0

        self.cokgen_noktalar = []
        self.sekil_baslangic = None
        self.sekil_bitis = None
        self.secim_kutu = None
        self.pano_img = None

        self.yapistir_aktif = False
        self.yapistir_tex = None
        self.yapistir_pos = [0.0, 0.0]
        self.yapistir_aci = 0.0
        self.yapistir_olcek = 1.0
        self._yapistir_islem = None
        self._yapistir_bas_pt = None
        self._yapistir_bas_pos = None

        self._son_nokta = None
        self._son_ekran_pos = None
        self._imlec_pos = None
        self._dama_olustur()
        self.bind(pos=self._ciz, size=self._ciz)

    def _dama_olustur(self):
        boyut = 32
        dama = PILImage.new("RGB", (boyut, boyut), (205, 205, 205))
        for y in range(boyut):
            for x in range(boyut):
                if (x // 16 + y // 16) % 2 == 1:
                    dama.putpixel((x, y), (145, 145, 145))
        tex = Texture.create(size=(boyut, boyut), colorfmt="rgb")
        tex.blit_buffer(dama.tobytes(), colorfmt="rgb", bufferfmt="ubyte")
        tex.wrap = 'repeat'
        self.dama_tex = tex

    def resim_yukle(self, pil_img):
        rgba = ImageOps.exif_transpose(pil_img).convert("RGBA")
        self.pil_img = rgba
        self.gecmis = []
        self.cokgen_noktalar = []
        self.secim_kutu = None
        self.yapistir_aktif = False
        self.yapistir_tex = None
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.resim_w, self.resim_h = self.pil_img.size
        self._doku_guncelle()

    def zoom_ayarla(self, yeni_zoom):
        self.zoom = max(1.0, min(6.0, float(yeni_zoom)))
        if self.zoom == 1.0:
            self.pan_x = 0.0
            self.pan_y = 0.0
        self._ciz()

    def _doku_guncelle(self):
        if self.pil_img is None:
            return
        tex = Texture.create(size=(self.resim_w, self.resim_h), colorfmt="rgba")
        tex.blit_buffer(self.pil_img.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
        tex.flip_vertical()
        self.tex = tex
        self._ciz()

    def _tuval_olcegi(self):
        if self.width <= 0 or self.height <= 0 or self.resim_w <= 0 or self.resim_h <= 0:
            return 1.0, 0, 0, 100, 100
        temel_oran = min(self.width / float(self.resim_w), self.height / float(self.resim_h))
        oran = temel_oran * self.zoom
        gw = self.resim_w * oran
        gh = self.resim_h * oran
        gx = self.x + (self.width - gw) / 2.0 + self.pan_x
        gy = self.y + (self.height - gh) / 2.0 + self.pan_y
        return oran, gx, gy, gw, gh

    def _ekrandan_resme(self, pos):
        oran, gx, gy, gw, gh = self._tuval_olcegi()
        if gw <= 0 or gh <= 0:
            return None
        rx = int((pos[0] - gx) / oran)
        ry = int((gh - (pos[1] - gy)) / oran)
        if 0 <= rx < self.resim_w and 0 <= ry < self.resim_h:
            return (rx, ry)
        return None

    def _resimden_ekrana(self, rx, ry):
        oran, gx, gy, gw, gh = self._tuval_olcegi()
        return (gx + rx * oran, gy + gh - (ry * oran))

    def _ayna_noktasi(self, pt):
        if self.simetri_modu == "yatay":
            return (self.resim_w - 1 - pt[0], pt[1])
        elif self.simetri_modu == "dikey":
            return (pt[0], self.resim_h - 1 - pt[1])
        return None

    def _gecmise_ekle(self):
        if len(self.gecmis) >= 50:
            self.gecmis.pop(0)
        self.gecmis.append(self.pil_img.copy())

    def _renk_al(self, pt):
        if self.pil_img is None:
            return
        px = max(0, min(self.resim_w - 1, pt[0]))
        py = max(0, min(self.resim_h - 1, pt[1]))
        r, g, b, a = self.pil_img.getpixel((px, py))
        if a > 0:
            self.aktif_renk = (r, g, b, a)
            if self.renk_degisti_cb:
                self.renk_degisti_cb(self.aktif_renk)

    def _kova_doldur(self, pt):
        if self.pil_img is None:
            return
        px = max(0, min(self.resim_w - 1, pt[0]))
        py = max(0, min(self.resim_h - 1, pt[1]))
        self._gecmise_ekle()
        ImageDraw.floodfill(self.pil_img, (px, py), self.aktif_renk, thresh=25)
        if self.simetri_modu != "yok":
            ap = self._ayna_noktasi((px, py))
            apx = max(0, min(self.resim_w - 1, ap[0]))
            apy = max(0, min(self.resim_h - 1, ap[1]))
            ImageDraw.floodfill(self.pil_img, (apx, apy), self.aktif_renk, thresh=25)
        self._doku_guncelle()

    def _katmanli_ciz(self, cizim_fn):
        if self.aktif_renk[3] == 255:
            cizim = ImageDraw.Draw(self.pil_img)
            cizim_fn(cizim)
        else:
            gecici = PILImage.new("RGBA", (self.resim_w, self.resim_h), (0, 0, 0, 0))
            cizim = ImageDraw.Draw(gecici)
            cizim_fn(cizim)
            self.pil_img = PILImage.alpha_composite(self.pil_img, gecici)

    def _kalem_ciz(self, p1, p2):
        if self.pil_img is None:
            return
        kalinlik = max(1, min(6, int(self.firca_yaricap // 4) + 1))

        def _uygula(cizim):
            cizim.line([p1, p2], fill=self.aktif_renk, width=kalinlik)
            if self.simetri_modu != "yok":
                cizim.line([self._ayna_noktasi(p1), self._ayna_noktasi(p2)], fill=self.aktif_renk, width=kalinlik)

        self._katmanli_ciz(_uygula)
        self._doku_guncelle()

    def _firca_ciz(self, p1, p2, silgi=False):
        if self.pil_img is None:
            return
        cap = max(1, int(self.firca_yaricap))
        if silgi:
            cizim = ImageDraw.Draw(self.pil_img)
            renk = (0, 0, 0, 0)
            cizim.line([p1, p2], fill=renk, width=cap * 2)
            cizim.ellipse([p2[0] - cap, p2[1] - cap, p2[0] + cap, p2[1] + cap], fill=renk)
            if self.simetri_modu != "yok":
                ap1, ap2 = self._ayna_noktasi(p1), self._ayna_noktasi(p2)
                cizim.line([ap1, ap2], fill=renk, width=cap * 2)
                cizim.ellipse([ap2[0] - cap, ap2[1] - cap, ap2[0] + cap, ap2[1] + cap], fill=renk)
        else:
            def _uygula(cizim):
                cizim.line([p1, p2], fill=self.aktif_renk, width=cap * 2)
                cizim.ellipse([p2[0] - cap, p2[1] - cap, p2[0] + cap, p2[1] + cap], fill=self.aktif_renk)
                if self.simetri_modu != "yok":
                    ap1, ap2 = self._ayna_noktasi(p1), self._ayna_noktasi(p2)
                    cizim.line([ap1, ap2], fill=self.aktif_renk, width=cap * 2)
                    cizim.ellipse([ap2[0] - cap, ap2[1] - cap, ap2[0] + cap, ap2[1] + cap], fill=self.aktif_renk)
            self._katmanli_ciz(_uygula)
        self._doku_guncelle()

    def _yildiz_parcalari_uret(self, merkez, bitis, kenar):
        cx, cy = merkez
        bx, by = bitis
        r = math.hypot(bx - cx, by - cy)
        bas_aci = math.atan2(by - cy, bx - cx)
        n = abs(kenar)

        if n == 6:
            koseler = [
                (
                    int(round(cx + r * math.cos(bas_aci + (2.0 * math.pi * i / 6)))),
                    int(round(cy + r * math.sin(bas_aci + (2.0 * math.pi * i / 6))))
                )
                for i in range(6)
            ]
            return [[koseler[0], koseler[2], koseler[4]], [koseler[1], koseler[3], koseler[5]]]
        elif n == 8:
            koseler = [
                (
                    int(round(cx + r * math.cos(bas_aci + (2.0 * math.pi * i / 8)))),
                    int(round(cy + r * math.sin(bas_aci + (2.0 * math.pi * i / 8))))
                )
                for i in range(8)
            ]
            return [[koseler[0], koseler[2], koseler[4], koseler[6]], [koseler[1], koseler[3], koseler[5], koseler[7]]]
        else:
            ic_oran = 0.382 if n == 5 else 0.45
            noktalar = []
            for i in range(n * 2):
                yaricap = r if i % 2 == 0 else r * ic_oran
                aci = bas_aci + (math.pi * i / n)
                noktalar.append((
                    int(round(cx + yaricap * math.cos(aci))),
                    int(round(cy + yaricap * math.sin(aci)))
                ))
            return [noktalar]

    def _duzgun_cokgen_koseleri(self, merkez, bitis, kenar):
        cx, cy = merkez
        bx, by = bitis
        r = math.hypot(bx - cx, by - cy)
        bas_aci = math.atan2(by - cy, bx - cx)
        n = abs(kenar)
        return [
            (
                int(round(cx + r * math.cos(bas_aci + (2.0 * math.pi * i / n)))),
                int(round(cy + r * math.sin(bas_aci + (2.0 * math.pi * i / n))))
            )
            for i in range(n)
        ]

    def _ic_kontur_poligon_ciz(self, cizim, pts, kalinlik):
        if self.sekil_dolu or kalinlik <= 1:
            if self.sekil_dolu:
                cizim.polygon(pts, fill=self.aktif_renk, outline=self.aktif_renk)
            else:
                cizim.polygon(pts, outline=self.aktif_renk)
            return

        dis_maske = PILImage.new("L", (self.resim_w, self.resim_h), 0)
        ImageDraw.Draw(dis_maske).polygon(pts, fill=255)

        kenar_maske = PILImage.new("L", (self.resim_w, self.resim_h), 0)
        k_cizim = ImageDraw.Draw(kenar_maske)
        kapali = pts + [pts[0]]
        k_cizim.line(kapali, fill=255, width=kalinlik * 2, joint="curve")
        for px, py in pts:
            r_k = max(1, kalinlik - 1)
            k_cizim.ellipse([px - r_k, py - r_k, px + r_k, py + r_k], fill=255)

        from PIL import ImageChops
        cerceve_maske = ImageChops.multiply(dis_maske, kenar_maske)

        cerceve_maske = ImageChops.multiply(dis_maske, kenar_maske)

        renk_katmani = PILImage.new("RGBA", (self.resim_w, self.resim_h), self.aktif_renk)
        cizim._image.paste(renk_katmani, (0, 0), cerceve_maske)

    def _sekil_uygula(self):
        if self.pil_img is None or not self.sekil_baslangic or not self.sekil_bitis:
            return
        self._gecmise_ekle()
        kalinlik = max(1, min(18, int(self.firca_yaricap // 2) + 1))

        def _tek_sekil(cizim, bas, bit):
            if self.mod == "daire":
                cx, cy = bas
                bx, by = bit
                r = int(math.hypot(bx - cx, by - cy))
                if r >= 2:
                    if self.sekil_dolu:
                        cizim.ellipse([cx - r, cy - r, cx + r, cy + r], fill=self.aktif_renk, outline=self.aktif_renk)
                    else:
                        cizim.ellipse([cx - r, cy - r, cx + r, cy + r], outline=self.aktif_renk, width=kalinlik)
            elif self.mod == "duzgun":
                if math.hypot(bit[0] - bas[0], bit[1] - bas[1]) >= 2:
                    if self.kenar_sayisi < 0:
                        for parca_pts in self._yildiz_parcalari_uret(bas, bit, self.kenar_sayisi):
                            self._ic_kontur_poligon_ciz(cizim, parca_pts, kalinlik)
                    else:
                        pts = self._duzgun_cokgen_koseleri(bas, bit, self.kenar_sayisi)
                        self._ic_kontur_poligon_ciz(cizim, pts, kalinlik)

        def _uygula(cizim):
            _tek_sekil(cizim, self.sekil_baslangic, self.sekil_bitis)
            if self.simetri_modu != "yok":
                _tek_sekil(cizim, self._ayna_noktasi(self.sekil_baslangic), self._ayna_noktasi(self.sekil_bitis))

        self._katmanli_ciz(_uygula)
        self.sekil_baslangic = None
        self.sekil_bitis = None
        self._doku_guncelle()

    def cokgen_tamamla(self):
        if self.pil_img is None or len(self.cokgen_noktalar) < 3:
            if self.durum_cb:
                self.durum_cb("Çokgen için en az 3 köşe seçin!")
            return
        self._gecmise_ekle()
        kalinlik = max(1, min(18, int(self.firca_yaricap // 2) + 1))

        def _uygula(cizim):
            self._ic_kontur_poligon_ciz(cizim, self.cokgen_noktalar, kalinlik)
            if self.simetri_modu != "yok":
                ayna_pts = [self._ayna_noktasi(p) for p in self.cokgen_noktalar]
                self._ic_kontur_poligon_ciz(cizim, ayna_pts, kalinlik)

        self._katmanli_ciz(_uygula)
        self.cokgen_noktalar = []
        self._doku_guncelle()
        if self.durum_cb:
            self.durum_cb("Serbest çokgen çizildi.")

    def metin_bas(self, pt, metin, punto):
        if self.pil_img is None or not metin:
            return
        self._gecmise_ekle()
        try:
            font = ImageFont.load_default(size=punto)
        except TypeError:
            font = ImageFont.load_default()

        def _uygula(cizim):
            cizim.text(pt, metin, fill=self.aktif_renk, font=font, anchor="mm")

        self._katmanli_ciz(_uygula)
        self._doku_guncelle()
        if self.durum_cb:
            self.durum_cb(f"Metin eklendi: '{metin}'")

    def _metin_popup_ac(self, pt):
        pop = Popup(title="Tuvale Metin Ekle", size_hint=(0.82, 0.48))
        kutu = BoxLayout(orientation="vertical", padding=10, spacing=8)

        satir1 = BoxLayout(size_hint_y=None, height="38dp", spacing=6)
        satir1.add_widget(Label(text="Yazı:", size_hint_x=0.30))
        inp_metin = TextInput(hint_text="Metni buraya yazın...", multiline=False, size_hint_x=0.70)
        satir1.add_widget(inp_metin)

        satir2 = BoxLayout(size_hint_y=None, height="38dp", spacing=6)
        satir2.add_widget(Label(text="Boyut (px):", size_hint_x=0.30))
        inp_boyut = TextInput(text="28", multiline=False, input_filter="int", size_hint_x=0.70)
        satir2.add_widget(inp_boyut)

        alt = BoxLayout(size_hint_y=None, height="42dp", spacing=8)
        btn_iptal = Button(text="İptal", background_color=(0.65, 0.2, 0.2, 1))
        btn_ekle = Button(text="Tuvale Bas", bold=True, background_color=(0.15, 0.65, 0.3, 1))

        def _ekle_tikla(*a):
            yazi = inp_metin.text.strip()
            try:
                punto = max(8, min(200, int(inp_boyut.text or 28)))
            except ValueError:
                punto = 28
            pop.dismiss()
            if yazi:
                self.metin_bas(pt, yazi, punto)

        btn_iptal.bind(on_release=lambda *a: pop.dismiss())
        btn_ekle.bind(on_release=_ekle_tikla)
        alt.add_widget(btn_iptal)
        alt.add_widget(btn_ekle)

        kutu.add_widget(satir1)
        kutu.add_widget(satir2)
        kutu.add_widget(alt)
        pop.content = kutu
        pop.open()

    def secim_kopyala(self, kes=False):
        if self.pil_img is None or not self.secim_kutu:
            if self.durum_cb:
                self.durum_cb("Önce 'Seç' moduyla bir alan sürükleyin!")
            return False
        x1, y1, x2, y2 = self.secim_kutu
        rx1, rx2 = max(0, min(x1, x2)), min(self.resim_w, max(x1, x2))
        ry1, ry2 = max(0, min(y1, y2)), min(self.resim_h, max(y1, y2))
        if rx2 - rx1 < 2 or ry2 - ry1 < 2:
            return False
        self.pano_img = self.pil_img.crop((rx1, ry1, rx2, ry2))
        if kes:
            self._gecmise_ekle()
            ImageDraw.Draw(self.pil_img).rectangle([rx1, ry1, rx2 - 1, ry2 - 1], fill=(0, 0, 0, 0))
            self._doku_guncelle()
        self.secim_kutu = None
        self._ciz()
        if self.durum_cb:
            self.durum_cb("Kopyalandı! 'Yapıştır'a basıp hedef noktaya dokunun.")
        return True

    def yapistir_modu_ac(self):
        if self.pano_img is None:
            if self.durum_cb:
                self.durum_cb("Pano boş! Önce bir alan seçip Kes veya Kopyala yapın.")
            return False

        if self.yapistir_aktif:
            self.yapistirmayi_sabitle()
            return True

        pw, ph = self.pano_img.size
        tex = Texture.create(size=(pw, ph), colorfmt="rgba")
        tex.blit_buffer(self.pano_img.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
        tex.flip_vertical()

        self.yapistir_tex = tex
        self.yapistir_pos = [self.resim_w / 2.0, self.resim_h / 2.0]
        self.yapistir_aci = 0.0
        self.yapistir_olcek = 1.0
        self.yapistir_aktif = True
        self._ciz()
        if self.durum_cb:
            self.durum_cb("Sürükle: Taşı | Yeşil Nokta: Döndür | Tekrar 'Yapıştır': Sabitle")
        return True

    def yapistirmayi_sabitle(self):
        if not self.yapistir_aktif or self.pil_img is None or self.pano_img is None:
            return
        self._gecmise_ekle()
        pw, ph = self.pano_img.size
        yeni_w = max(2, int(round(pw * self.yapistir_olcek)))
        yeni_h = max(2, int(round(ph * self.yapistir_olcek)))

        bicubic = getattr(PILImage, "Resampling", PILImage).BICUBIC

        parca = self.pano_img.resize((yeni_w, yeni_h), bicubic)
        if abs(self.yapistir_aci) > 0.1:
            parca = parca.rotate(self.yapistir_aci, resample=bicubic, expand=True)

        rw, rh = parca.size
        hx = int(round(self.yapistir_pos[0] - rw / 2.0))
        hy = int(round(self.yapistir_pos[1] - rh / 2.0))

        katman = PILImage.new("RGBA", (self.resim_w, self.resim_h), (0, 0, 0, 0))
        katman.paste(parca, (hx, hy), parca)
        self.pil_img = PILImage.alpha_composite(self.pil_img, katman)

        self.yapistir_aktif = False
        self.yapistir_tex = None
        self._doku_guncelle()
        if self.durum_cb:
            self.durum_cb("Parça tuvale sabitlendi!")
        if self.sabitle_cb:
            self.sabitle_cb()
    def yapistir_aynala(self, yatay=True):
        if not self.yapistir_aktif or self.pano_img is None:
            return False
        if yatay:
            self.pano_img = ImageOps.mirror(self.pano_img)
        else:
            self.pano_img = ImageOps.flip(self.pano_img)

        pw, ph = self.pano_img.size
        tex = Texture.create(size=(pw, ph), colorfmt="rgba")
        tex.blit_buffer(self.pano_img.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
        tex.flip_vertical()
        self.yapistir_tex = tex
        self._ciz()
        if self.durum_cb:
            yon_adi = "Yatay" if yatay else "Dikey"
            self.durum_cb(f"Yapıştırılan parça {yon_adi} aynalandı!")
        return True

    def yapistir_kaydir(self, dx, dy):
        if not self.yapistir_aktif:
            return False
        self.yapistir_pos[0] += dx
        self.yapistir_pos[1] += dy
        self._ciz()
        if self.durum_cb:
            self.durum_cb(f"Parça Konumu: X={int(round(self.yapistir_pos[0]))}, Y={int(round(self.yapistir_pos[1]))}")
        return True

    def _yapistir_tutamac_ekran_pos(self):
        oran, _, _, _, _ = self._tuval_olcegi()
        scx, scy = self._resimden_ekrana(*self.yapistir_pos)
        pw, ph = self.pano_img.size
        hw = (pw * self.yapistir_olcek * oran) / 2.0
        hh = (ph * self.yapistir_olcek * oran) / 2.0
        rad = math.radians(self.yapistir_aci)
        tx = scx + hw * math.cos(rad) - hh * math.sin(rad)
        ty = scy + hw * math.sin(rad) + hh * math.cos(rad)
        return tx, ty, scx, scy

    def geri_al(self):
        if self.yapistir_aktif:
            self.yapistir_aktif = False
            self.yapistir_tex = None
            self._ciz()
            if self.durum_cb:
                self.durum_cb("Yapıştırma iptal edildi.")
            return
        if self.cokgen_noktalar:
            self.cokgen_noktalar.pop()
            self._ciz()
            return
        if self.gecmis:
            self.pil_img = self.gecmis.pop()
            self._doku_guncelle()

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos) and self.pil_img is not None:
            if self.mod == "kaydir":
                self._son_ekran_pos = touch.pos
                return True

            if self.yapistir_aktif and self.pano_img is not None:
                tx, ty, scx, scy = self._yapistir_tutamac_ekran_pos()
                if math.hypot(touch.x - tx, touch.y - ty) <= 28:
                    self._yapistir_islem = "dondur"
                    return True

                pt = self._ekrandan_resme(touch.pos)
                if pt:
                    pw, ph = self.pano_img.size
                    dx = pt[0] - self.yapistir_pos[0]
                    dy = pt[1] - self.yapistir_pos[1]
                    rad = math.radians(self.yapistir_aci)
                    lx = dx * math.cos(rad) - dy * math.sin(rad)
                    ly = dx * math.sin(rad) + dy * math.cos(rad)
                    lim_x = (pw * self.yapistir_olcek) / 2.0 + 15
                    lim_y = (ph * self.yapistir_olcek) / 2.0 + 15
                    if abs(lx) <= lim_x and abs(ly) <= lim_y:
                        self._yapistir_islem = "tasi"
                        self._yapistir_bas_pt = pt
                        self._yapistir_bas_pos = list(self.yapistir_pos)
                        return True

                self.yapistirmayi_sabitle()
                return True

            pt = self._ekrandan_resme(touch.pos)
            if not pt:
                return True

            if self.mod == "damlalik":
                self._renk_al(pt)
                return True
            elif self.mod == "kova":
                self._kova_doldur(pt)
                return True
            elif self.mod == "yazi":
                self._metin_popup_ac(pt)
                return True
            elif self.mod == "cokgen":
                self.cokgen_noktalar.append(pt)
                if self.durum_cb:
                    self.durum_cb(f"Çokgen Köşe: {len(self.cokgen_noktalar)} (Çokgeni Bitir'e basın)")
                self._ciz()
                return True
            elif self.mod in ("daire", "duzgun"):
                self.sekil_baslangic = pt
                self.sekil_bitis = pt
                self._ciz()
                return True
            elif self.mod == "sec":
                self.secim_kutu = [pt[0], pt[1], pt[0], pt[1]]
                self._ciz()
                return True
            elif self.mod == "kalem":
                self._imlec_pos = touch.pos
                self._gecmise_ekle()
                self._son_nokta = pt
                self._kalem_ciz(pt, pt)
                return True
            elif self.mod in ("firca", "silgi"):
                self._imlec_pos = touch.pos
                self._gecmise_ekle()
                self._son_nokta = pt
                self._firca_ciz(pt, pt, silgi=(self.mod == "silgi"))
                return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self.mod == "kaydir" and self._son_ekran_pos is not None:
            self.pan_x += touch.pos[0] - self._son_ekran_pos[0]
            self.pan_y += touch.pos[1] - self._son_ekran_pos[1]
            self._son_ekran_pos = touch.pos
            self._ciz()
            return True

        if self.yapistir_aktif and self._yapistir_islem is not None:
            if self._yapistir_islem == "tasi":
                pt = self._ekrandan_resme(touch.pos)
                if pt and self._yapistir_bas_pt:
                    self.yapistir_pos[0] = self._yapistir_bas_pos[0] + (pt[0] - self._yapistir_bas_pt[0])
                    self.yapistir_pos[1] = self._yapistir_bas_pos[1] + (pt[1] - self._yapistir_bas_pt[1])
                    self._ciz()
            elif self._yapistir_islem == "dondur":
                oran, _, _, _, _ = self._tuval_olcegi()
                scx, scy = self._resimden_ekrana(*self.yapistir_pos)
                pw, ph = self.pano_img.size
                temel_r = math.hypot((pw * oran) / 2.0, (ph * oran) / 2.0)
                kose_aci = math.atan2(ph, pw)
                parmak_aci = math.atan2(touch.y - scy, touch.x - scx)
                parmak_mesafe = math.hypot(touch.x - scx, touch.y - scy)

                self.yapistir_aci = math.degrees(parmak_aci - kose_aci)
                if temel_r > 5:
                    self.yapistir_olcek = max(0.2, min(4.0, parmak_mesafe / temel_r))
                self._ciz()
                if self.durum_cb:
                    self.durum_cb(f"Açı: {int(self.yapistir_aci) % 360}° | Ölçek: {self.yapistir_olcek:.1f}x")
            return True

        if self.collide_point(*touch.pos) and self.pil_img is not None:
            pt = self._ekrandan_resme(touch.pos)
            if not pt:
                return True
            if self.mod == "damlalik":
                self._renk_al(pt)
                return True
            elif self.mod in ("daire", "duzgun") and self.sekil_baslangic is not None:
                self.sekil_bitis = pt
                self._ciz()
                return True
            elif self.mod == "sec" and self.secim_kutu is not None:
                self.secim_kutu[2], self.secim_kutu[3] = pt[0], pt[1]
                self._ciz()
                return True
            elif self.mod == "kalem" and self._son_nokta is not None:
                self._imlec_pos = touch.pos
                self._kalem_ciz(self._son_nokta, pt)
                self._son_nokta = pt
                return True
            elif self.mod in ("firca", "silgi") and self._son_nokta is not None:
                self._imlec_pos = touch.pos
                self._firca_ciz(self._son_nokta, pt, silgi=(self.mod == "silgi"))
                self._son_nokta = pt
                return True
        return super().on_touch_move(touch)
    def on_touch_up(self, touch):
        if self._yapistir_islem is not None:
            self._yapistir_islem = None
            return True
        if self._son_ekran_pos is not None:
            self._son_ekran_pos = None
            return True
        if self.mod in ("daire", "duzgun") and self.sekil_baslangic is not None:
            self._sekil_uygula()
            return True
        if self.mod == "sec" and self.secim_kutu is not None:
            if self.durum_cb:
                self.durum_cb("Alan seçildi: Kes veya Kopyala'ya basın.")
            self._ciz()
            return True
        if self._son_nokta is not None:
            self._son_nokta = None
            self._imlec_pos = None
            self._ciz()
            return True
        return super().on_touch_up(touch)

    def _ciz(self, *args):
        self.canvas.clear()
        oran, gx, gy, gw, gh = self._tuval_olcegi()
        with self.canvas:
            if self.dama_tex:
                Color(1, 1, 1, 1)
                self.dama_tex.uvsize = (max(1, gw / 24.0), max(1, gh / 24.0))
                Rectangle(pos=(gx, gy), size=(gw, gh), texture=self.dama_tex)
            if self.tex:
                Color(1, 1, 1, 1)
                Rectangle(pos=(gx, gy), size=(gw, gh), texture=self.tex)

            Color(0.2, 0.85, 1.0, 0.9)
            Line(rectangle=(gx, gy, gw, gh), width=1.5)

            if self.simetri_modu == "yatay":
                Color(0.2, 0.95, 0.55, 0.8)
                Line(points=[gx + gw / 2.0, gy, gx + gw / 2.0, gy + gh], width=1.4, dash_length=6, dash_offset=4)
            elif self.simetri_modu == "dikey":
                Color(0.2, 0.95, 0.55, 0.8)
                Line(points=[gx, gy + gh / 2.0, gx + gw, gy + gh / 2.0], width=1.4, dash_length=6, dash_offset=4)

            r, g, b, _ = self.aktif_renk
            if self.cokgen_noktalar:
                ekran_pts = []
                for rx, ry in self.cokgen_noktalar:
                    sx, sy = self._resimden_ekrana(rx, ry)
                    ekran_pts.extend([sx, sy])
                    Color(1.0, 0.9, 0.1, 1.0)
                    Line(circle=(sx, sy, 5), width=1.8)
                if len(ekran_pts) >= 4:
                    Color(r / 255.0, g / 255.0, b / 255.0, 0.95)
                    Line(points=ekran_pts, close=len(ekran_pts) >= 6, width=2.0)

            if self.sekil_baslangic and self.sekil_bitis:
                Color(r / 255.0, g / 255.0, b / 255.0, 0.95)
                if self.mod == "daire":
                    scx, scy = self._resimden_ekrana(*self.sekil_baslangic)
                    sbx, sby = self._resimden_ekrana(*self.sekil_bitis)
                    Line(circle=(scx, scy, math.hypot(sbx - scx, sby - scy)), width=2.0)
                elif self.mod == "duzgun":
                    if self.kenar_sayisi < 0:
                        for parca_pts in self._yildiz_parcalari_uret(self.sekil_baslangic, self.sekil_bitis, self.kenar_sayisi):
                            e_pts = []
                            for px, py in parca_pts:
                                sx, sy = self._resimden_ekrana(px, py)
                                e_pts.extend([sx, sy])
                            if len(e_pts) >= 6:
                                Line(points=e_pts, close=True, width=2.0)
                    else:
                        pts = self._duzgun_cokgen_koseleri(self.sekil_baslangic, self.sekil_bitis, self.kenar_sayisi)
                        e_pts = []
                        for px, py in pts:
                            sx, sy = self._resimden_ekrana(px, py)
                            e_pts.extend([sx, sy])
                        if len(e_pts) >= 6:
                            Line(points=e_pts, close=True, width=2.0)

            if self.secim_kutu:
                x1, y1, x2, y2 = self.secim_kutu
                p1 = self._resimden_ekrana(min(x1, x2), max(y1, y2))
                p2 = self._resimden_ekrana(max(x1, x2), min(y1, y2))
                Color(1.0, 0.85, 0.1, 0.22)
                Rectangle(pos=p1, size=(p2[0] - p1[0], p2[1] - p1[1]))
                Color(1.0, 0.85, 0.1, 1.0)
                Line(rectangle=(p1[0], p1[1], p2[0] - p1[0], p2[1] - p1[1]), width=1.8)

            if self.yapistir_aktif and self.yapistir_tex and self.pano_img:
                pw, ph = self.pano_img.size
                ew = pw * self.yapistir_olcek * oran
                eh = ph * self.yapistir_olcek * oran
                scx, scy = self._resimden_ekrana(*self.yapistir_pos)

                PushMatrix()
                Rotate(angle=self.yapistir_aci, origin=(scx, scy), axis=(0, 0, 1))
                Color(1, 1, 1, 0.92)
                Rectangle(pos=(scx - ew / 2.0, scy - eh / 2.0), size=(ew, eh), texture=self.yapistir_tex)
                Color(1.0, 0.85, 0.1, 1.0)
                Line(rectangle=(scx - ew / 2.0, scy - eh / 2.0, ew, eh), width=1.6, dash_length=6, dash_offset=3)
                PopMatrix()

                tx, ty, _, _ = self._yapistir_tutamac_ekran_pos()
                Color(0.15, 0.90, 0.40, 1.0)
                Line(circle=(tx, ty, 11), width=2.4)
                Color(1.0, 1.0, 1.0, 1.0)
                Line(circle=(tx, ty, 4), width=1.5)

            if self._imlec_pos and self.mod in ("firca", "silgi", "kalem"):
                if self.mod == "silgi":
                    Color(1.0, 0.3, 0.3, 0.95)
                else:
                    Color(r / 255.0, g / 255.0, b / 255.0, 0.95)
                yaricap = (self.firca_yaricap * oran) if self.mod in ("firca", "silgi") else max(3, (self.firca_yaricap // 4 + 1) * oran)
                Line(circle=(self._imlec_pos[0], self._imlec_pos[1], yaricap), width=1.8)

class SeffafBoyamaPopup(ModalView):
    """Seçenek 16: Gerçek tam ekran (ModalView) Şeffaf Çizim Stüdyosu — dikey ve yatayda sıfır boşluk."""
    def __init__(self, kaynak_klasor, log_cb=print, yeni_tuval_baslat=False, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (1.0, 1.0)
        self.auto_dismiss = False
        self.background = ""
        self.background_color = (0.08, 0.10, 0.14, 1.0)
        self.overlay_color = (0.05, 0.07, 0.10, 1.0)
        self.log_cb = log_cb

        if os.path.isfile(kaynak_klasor):
            self.kaynak_klasor = os.path.dirname(kaynak_klasor)
            self.dosyalar = [os.path.basename(kaynak_klasor)]
        else:
            self.kaynak_klasor = kaynak_klasor
            self._dosya_listesini_yenile()

        self.indeks = 0
        self._son_yatay_durum = None

        self.kok_kutu = BoxLayout(orientation="vertical", spacing=3, padding=4)
        with self.kok_kutu.canvas.before:
            Color(0.08, 0.10, 0.14, 1.0)
            self._kok_bg = Rectangle(pos=self.kok_kutu.pos, size=self.kok_kutu.size)
        self.kok_kutu.bind(
            pos=lambda inst, val: setattr(self._kok_bg, "pos", val),
            size=lambda inst, val: setattr(self._kok_bg, "size", val)
        )

        self._bilesenleri_olustur()
        self.add_widget(self.kok_kutu)

        Window.bind(size=self._ekran_boyutu_degisti)

        if yeni_tuval_baslat:
            self.tuval.resim_yukle(PILImage.new("RGBA", (512, 512), (0, 0, 0, 0)))
            self._mod_sec("firca")
            self._yerlesimi_guncelle(zorla=True)
            Clock.schedule_once(lambda dt: self._yeni_tuval_popup(), 0.1)
        elif self.dosyalar:
            self._mod_sec("firca")
            self._yerlesimi_guncelle(zorla=True)
            self._kare_goster()
        else:
            self.tuval.resim_yukle(PILImage.new("RGBA", (512, 512), (0, 0, 0, 0)))
            self.ust_lbl.text = " Yeni Tuval 512x512"
            self._mod_sec("firca")
            self._yerlesimi_guncelle(zorla=True)

    def on_dismiss(self):
        Window.unbind(size=self._ekran_boyutu_degisti)
        super().on_dismiss()

    def _dosya_listesini_yenile(self):
        uzantilar = ('.png', '.webp', '.jpg', '.jpeg')
        try:
            ham = os.listdir(self.kaynak_klasor)
        except Exception as e:
            ham = []
            self.log_cb(f"Klasör okuma hatası: {e}")
        dosyalar = [f for f in ham if f.lower().endswith(uzantilar)]
        dosyalar.sort(key=lambda m: [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', m)])
        self.dosyalar = dosyalar

    def _bilesenleri_olustur(self):
        self.ust_lbl = Label(text=" Yeni Tuval 512x512", font_size="11sp", bold=True, halign="left", valign="middle")
        self.ust_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 6, None)))

        self.btn_menu_dosya = Button(text="Dosya v", font_size="11sp", bold=True, background_color=(0.22, 0.42, 0.65, 1))
        self.btn_menu_cizim = Button(text="Çizim v", font_size="11sp", bold=True, background_color=(0.80, 0.42, 0.15, 1))
        self.btn_menu_sekil = Button(text="Şekiller v", font_size="11sp", bold=True, background_color=(0.45, 0.35, 0.72, 1))
        self.btn_menu_duzen = Button(text="Düzen v", font_size="11sp", bold=True, background_color=(0.20, 0.55, 0.45, 1))

        self.btn_menu_dosya.bind(on_release=self._menu_dosya_ac)
        self.btn_menu_cizim.bind(on_release=self._menu_cizim_ac)
        self.btn_menu_sekil.bind(on_release=self._menu_sekil_ac)
        self.btn_menu_duzen.bind(on_release=self._menu_duzen_ac)

        self.renk_onizleme = Button(
            text="Palet", font_size="10sp", bold=True,
            background_normal="", background_color=(1, 0, 0, 1)
        )
        self.btn_geri = Button(text="Geri Al", font_size="10sp", bold=True, background_color=(0.55, 0.25, 0.30, 1))
        self.renk_onizleme.bind(on_release=self._palet_ac)
        self.btn_geri.bind(on_release=lambda *a: self.tuval.geri_al())

        self.btn_ayna = Button(text="Ayna: Yok", font_size="10sp", background_color=(0.25, 0.45, 0.60, 1))
        self.btn_dolu = Button(text="İçi: Dolu", font_size="10sp", background_color=(0.25, 0.55, 0.45, 1))
        self.btn_kenar = Button(text="5 Gen", font_size="10sp", background_color=(0.35, 0.45, 0.65, 1))
        self.btn_cg_ok = Button(text="Çokgeni Bitir", font_size="10sp", bold=True, background_color=(0.55, 0.35, 0.70, 1))

        self.btn_kes = Button(text="Kes", font_size="10sp", background_color=(0.65, 0.35, 0.25, 1))
        self.btn_kopya = Button(text="Kopyala", font_size="10sp", background_color=(0.30, 0.50, 0.70, 1))
        self.btn_yapistir = Button(text="Yapıştır", font_size="10sp", bold=True, background_color=(0.25, 0.65, 0.35, 1))
        self.btn_parca_ayna = Button(text="Parça Ayna", font_size="10sp", background_color=(0.35, 0.45, 0.65, 1))
        self.btn_yp_sol = Button(text="<1px", font_size="9.5sp", bold=True, background_color=(0.24, 0.34, 0.46, 1))
        self.btn_yp_sag = Button(text="1px>", font_size="9.5sp", bold=True, background_color=(0.24, 0.34, 0.46, 1))
        self.btn_yp_yukari = Button(text="^1px", font_size="9.5sp", bold=True, background_color=(0.24, 0.34, 0.46, 1))
        self.btn_yp_asagi = Button(text="v1px", font_size="9.5sp", bold=True, background_color=(0.24, 0.34, 0.46, 1))

        self.btn_yp_sol.bind(on_release=lambda *a: self.tuval.yapistir_kaydir(-1, 0))
        self.btn_yp_sag.bind(on_release=lambda *a: self.tuval.yapistir_kaydir(1, 0))
        self.btn_yp_yukari.bind(on_release=lambda *a: self.tuval.yapistir_kaydir(0, -1))
        self.btn_yp_asagi.bind(on_release=lambda *a: self.tuval.yapistir_kaydir(0, 1))

        self.btn_ayna.bind(on_release=self._ayna_degistir)
        self.btn_dolu.bind(on_release=self._dolu_degistir)
        self.btn_kenar.bind(on_release=self._kenar_degistir)
        self.btn_cg_ok.bind(on_release=lambda *a: self.tuval.cokgen_tamamla())
        self.btn_kes.bind(on_release=lambda *a: self.tuval.secim_kopyala(kes=True))
        self.btn_kopya.bind(on_release=lambda *a: self.tuval.secim_kopyala(kes=False))
        self.btn_yapistir.bind(on_release=self._yapistir_tetikle)
        self.btn_parca_ayna.bind(on_release=self._ayna_degistir)

        self.firca_lbl = Label(text="Boyut: 12", font_size="10sp", bold=True)
        self.firca_sld = Slider(min=1, max=60, value=12, step=1)
        self.firca_sld.bind(value=self._firca_degistir)

        self.zoom_lbl = Label(text="Zoom: 1.0x", font_size="10sp", bold=True)
        self.zoom_sld = Slider(min=1.0, max=5.0, value=1.0, step=0.25)
        self.zoom_sld.bind(value=self._zoom_degistir)

        self.baglamsal_bar = BoxLayout(spacing=3)

        self.cerceve = StencilView()
        self.tuval = BoyamaTuvali(
            renk_degisti_cb=self._renk_guncelle,
            durum_cb=lambda m: setattr(self.ust_lbl, "text", m),
            sabitle_cb=self._baglamsal_secenekleri_guncelle
        )
        self.cerceve.bind(pos=self.tuval.setter("pos"), size=self.tuval.setter("size"))
        self.cerceve.add_widget(self.tuval)

        self._onceki_arac_modu = "firca"
        self.btn_zoom_eksi = Button(text="Zoom -", font_size="10sp", bold=True, background_color=(0.24, 0.30, 0.38, 1))
        self.btn_zoom_sifirla = Button(text="1.0x", font_size="10sp", bold=True, background_color=(0.28, 0.35, 0.45, 1))
        self.btn_zoom_arti = Button(text="Zoom +", font_size="10sp", bold=True, background_color=(0.24, 0.30, 0.38, 1))
        self.btn_alt_kaydir = Button(text="Kaydır", font_size="10sp", bold=True, background_color=(0.30, 0.36, 0.46, 1))
        self.btn_alt_kaydet = Button(text="KAYDET", font_size="10sp", bold=True, background_color=(0.15, 0.65, 0.30, 1))
        self.btn_alt_kapat = Button(text="Kapat", font_size="10sp", bold=True, background_color=(0.65, 0.22, 0.22, 1))

        self.btn_zoom_eksi.bind(on_release=lambda *a: self._zoom_adim(-0.25))
        self.btn_zoom_sifirla.bind(on_release=lambda *a: self._zoom_sifirla())
        self.btn_zoom_arti.bind(on_release=lambda *a: self._zoom_adim(0.25))
        self.btn_alt_kaydir.bind(on_release=self._kaydir_toggle)
        self.btn_alt_kaydet.bind(on_release=self._kaydet)
        self.btn_alt_kapat.bind(on_release=lambda *a: self.dismiss())

    def _acilir_menu_goster(self, baslik, ogeler, x_hiza=None):
        from kivy.metrics import dp
        # Varsa önceki açık menüyü kapat
        if getattr(self, "_aktif_acilir_menu", None) is not None:
            try:
                self._aktif_acilir_menu.dismiss()
            except Exception:
                pass

        yatay_mi = Window.width > Window.height

        satir_dp = 26 if yatay_mi else 34
        bosluk_dp = 3 if yatay_mi else 4
        baslik_dp = 22 if yatay_mi else 26
        toplam_px = dp(baslik_dp + len(ogeler) * (satir_dp + bosluk_dp) + 14)
        yukseklik_oran = min(0.94, toplam_px / max(1.0, float(Window.height)))

        pop = Popup(
            title="",
            separator_height=0,
            padding=0,
            size_hint=(0.28 if yatay_mi else 0.48, yukseklik_oran),
            pos_hint={"x": 0.14, "top": 0.98} if yatay_mi else {"x": x_hiza if x_hiza is not None else 0.01, "top": 0.95},
            auto_dismiss=True,
            background="",
            background_color=(0.08, 0.14, 0.24, 0.96),
            overlay_color=(0, 0, 0, 0.10)
        )
        self._aktif_acilir_menu = pop
        pop.bind(on_dismiss=lambda *a: setattr(self, "_aktif_acilir_menu", None))

        dis_kutu = BoxLayout(orientation="vertical", padding=dp(4), spacing=dp(bosluk_dp))

        baslik_lbl = Label(
            text=baslik,
            font_size="10.5sp",
            bold=True,
            color=(0.35, 0.85, 1.0, 1.0),
            size_hint_y=None,
            height=dp(baslik_dp),
            halign="center",
            valign="middle"
        )
        baslik_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 8, None)))
        dis_kutu.add_widget(baslik_lbl)

        # Öğeler ekrandan taşarsa kaydırılabilsin (ScrollView)
        scroll = ScrollView(do_scroll_x=False)
        kutu = GridLayout(cols=1, spacing=dp(bosluk_dp), size_hint_y=None)
        kutu.bind(minimum_height=kutu.setter("height"))

        for oge in ogeler:
            yazi, fn, renk = oge[0], oge[1], oge[2]
            kapat = oge[3] if len(oge) > 3 else True

            buton_renk = (renk[0], renk[1], renk[2], 0.94)
            btn = Button(
                text=yazi, font_size="10sp" if yatay_mi else "10.5sp", bold=True,
                size_hint_y=None, height=dp(satir_dp),
                background_color=buton_renk
            )

            def _tikla(inst, f=fn, k=kapat):
                if k:
                    pop.dismiss()
                f()
                if not k:
                    baslik_lbl.text = self.ust_lbl.text

            btn.bind(on_release=_tikla)
            kutu.add_widget(btn)

        scroll.add_widget(kutu)
        dis_kutu.add_widget(scroll)
        pop.content = dis_kutu
        pop.open()

    def _menu_dosya_ac(self, *args):
        baslik = self.ust_lbl.text if self.dosyalar else "Dosya"
        self._acilir_menu_goster(baslik, [
            ("+ Yeni Tuval", self._yeni_tuval_popup, (0.18, 0.55, 0.75, 1), True),
            ("Dosya Aç", self._dosya_sec_ac, (0.20, 0.52, 0.68, 1), True),
            ("Klasör Aç", self._klasor_sec_ac, (0.25, 0.45, 0.70, 1), True),
            ("< Önceki", lambda: self._gezin(-1), (0.35, 0.35, 0.45, 1), False),
            ("Sonraki >", lambda: self._gezin(1), (0.35, 0.35, 0.45, 1), False),
            ("KAYDET", self._kaydet, (0.15, 0.65, 0.30, 1), True),
            ("Farklı Kaydet", self._farkli_kaydet_popup, (0.20, 0.50, 0.65, 1), True),
            ("Stüdyodan Çık", lambda: self.dismiss(), (0.65, 0.22, 0.22, 1), True),
        ], x_hiza=0.01)

    def _menu_cizim_ac(self, *args):
        self._acilir_menu_goster("Çizim Araçları", [
            ("Fırça", lambda: self._mod_sec("firca"), (0.85, 0.45, 0.15, 1)),
            ("Kalem", lambda: self._mod_sec("kalem"), (0.15, 0.65, 0.70, 1)),
            ("Silgi", lambda: self._mod_sec("silgi"), (0.80, 0.25, 0.30, 1)),
            ("Boya Kovası", lambda: self._mod_sec("kova"), (0.25, 0.50, 0.85, 1)),
            ("Renk Al (Damlalık)", lambda: self._mod_sec("damlalik"), (0.20, 0.65, 0.45, 1)),
            ("Yazı Ekle", lambda: self._mod_sec("yazi"), (0.70, 0.35, 0.65, 1)),
        ], x_hiza=0.22)

    def _menu_sekil_ac(self, *args):
        self._acilir_menu_goster("Şekiller", [
            ("Daire / Çember", lambda: self._mod_sec("daire"), (0.20, 0.60, 0.75, 1)),
            ("Çokgen & Yıldız", lambda: self._mod_sec("duzgun"), (0.45, 0.45, 0.80, 1)),
            ("Serbest Çokgen", lambda: self._mod_sec("cokgen"), (0.65, 0.35, 0.75, 1)),
        ], x_hiza=0.45)

    def _menu_duzen_ac(self, *args):
        self._acilir_menu_goster("Düzen", [
            ("Alan Seç (Kes/Kopyala)", lambda: self._mod_sec("sec"), (0.80, 0.60, 0.15, 1)),
            ("Tuvali Kaydır", lambda: self._mod_sec("kaydir"), (0.40, 0.45, 0.55, 1)),
            ("Simetri (Ayna)", self._ayna_degistir, (0.18, 0.60, 0.45, 1)),
        ], x_hiza=0.53)

    def _baglamsal_secenekleri_guncelle(self):
        yatay_mi = Window.width > Window.height
        self.baglamsal_bar.clear_widgets()
        mod = self.tuval.mod

        # Yatay modda dosya adı etiketini sağ panelin en üstüne yerleştir
        if yatay_mi:
            if self.ust_lbl.parent:
                self.ust_lbl.parent.remove_widget(self.ust_lbl)
            self.ust_lbl.size_hint = (1, None)
            self.ust_lbl.height = "36dp"
            self.ust_lbl.font_size = "9.5sp"
            self.ust_lbl.halign = "center"
            self.baglamsal_bar.add_widget(self.ust_lbl)

        self.firca_lbl.text = f"{'Kalınlık' if mod in ('daire', 'duzgun', 'cokgen') else 'Boyut'}: {self.tuval.firca_yaricap}"

        ogeler = []
        if mod in ("duzgun", "daire"):
            if mod == "duzgun":
                ogeler.append((self.btn_kenar, 0.22))
            ogeler.append((self.btn_dolu, 0.22))
            ogeler.append((self.firca_lbl, 0.24))
            ogeler.append((self.firca_sld, 0.32))
        elif mod == "cokgen":
            ogeler.append((self.btn_cg_ok, 0.28))
            ogeler.append((self.btn_dolu, 0.20))
            ogeler.append((self.firca_lbl, 0.22))
            ogeler.append((self.firca_sld, 0.30))
        elif self.tuval.yapistir_aktif:
            ogeler.append((self.btn_yp_sol, 0.13))
            ogeler.append((self.btn_yp_sag, 0.13))
            ogeler.append((self.btn_yp_yukari, 0.13))
            ogeler.append((self.btn_yp_asagi, 0.13))
            ogeler.append((self.btn_parca_ayna, 0.22))
            ogeler.append((self.btn_yapistir, 0.26))
        elif mod == "sec":
            ogeler.append((self.btn_kes, 0.32))
            ogeler.append((self.btn_kopya, 0.34))
            ogeler.append((self.btn_yapistir, 0.34))
        elif mod in ("kaydir", "damlalik", "yazi"):
            if yatay_mi:
                ogeler.append((self.btn_zoom_sifirla, 0.30))
            else:
                ogeler.append((self.zoom_lbl, 0.30))
            ogeler.append((self.zoom_sld, 0.45))
            ogeler.append((self.btn_ayna, 0.25))
        else:
            ogeler.append((self.firca_lbl, 0.20))
            ogeler.append((self.firca_sld, 0.28))
            if yatay_mi:
                ogeler.append((self.btn_zoom_sifirla, 0.18))
            else:
                ogeler.append((self.zoom_lbl, 0.18))
            ogeler.append((self.zoom_sld, 0.20))
            ogeler.append((self.btn_ayna, 0.14))

        for w, oran in ogeler:
            if w.parent:
                w.parent.remove_widget(w)
            if yatay_mi:
                w.size_hint = (1, None)
                w.height = "30dp"
            else:
                w.size_hint = (oran, 1)
            self.baglamsal_bar.add_widget(w)

    def _ekran_boyutu_degisti(self, *args):
        if getattr(self, "_aktif_acilir_menu", None) is not None:
            try:
                self._aktif_acilir_menu.dismiss()
            except Exception:
                pass
            self._aktif_acilir_menu = None
        self._yerlesimi_guncelle(zorla=False)

    def _yerlesimi_guncelle(self, zorla=False):
        yatay_mi = Window.width > Window.height
        if not zorla and yatay_mi == self._son_yatay_durum:
            return
        self._son_yatay_durum = yatay_mi

        for w in (
            self.ust_lbl, self.btn_menu_dosya, self.btn_menu_cizim,
            self.btn_menu_sekil, self.btn_menu_duzen,
            self.renk_onizleme, self.btn_geri, self.baglamsal_bar, self.cerceve,
            self.btn_zoom_eksi, self.btn_zoom_sifirla, self.btn_zoom_arti,
            self.btn_alt_kaydir, self.btn_alt_kaydet, self.btn_alt_kapat
        ):
            if w.parent:
                w.parent.remove_widget(w)
            w.size_hint = (1, 1)

        self.kok_kutu.clear_widgets()

        if yatay_mi:
            self.kok_kutu.orientation = "horizontal"
            self.kok_kutu.spacing = 3
            self.kok_kutu.padding = 2

            sol_panel = BoxLayout(orientation="vertical", size_hint_x=None, width="92dp", spacing=2)
            for b in (
                self.btn_menu_dosya, self.btn_menu_cizim,
                self.btn_menu_sekil, self.btn_menu_duzen,
                self.renk_onizleme, self.btn_geri,
                self.btn_alt_kaydir, self.btn_alt_kaydet
            ):
                b.font_size = "10sp"
                sol_panel.add_widget(b)
            self.kok_kutu.add_widget(sol_panel)

            # Ortada doğrudan tuval (üstteki dosya adı satırı kaldırıldı)
            self.kok_kutu.add_widget(self.cerceve)

            # Sağ panel (Dosya adı en üstte + araç ayarları altında)
            self.baglamsal_bar.orientation = "vertical"
            self.baglamsal_bar.size_hint_x = None
            self.baglamsal_bar.width = "112dp"
            self.kok_kutu.add_widget(self.baglamsal_bar)
        else:
            self.kok_kutu.orientation = "vertical"
            self.kok_kutu.spacing = 3
            self.kok_kutu.padding = 4

            menu_bar = BoxLayout(size_hint_y=None, height="36dp", spacing=3)
            for b in (self.btn_menu_dosya, self.btn_menu_cizim, self.btn_menu_sekil, self.btn_menu_duzen):
                b.font_size = "10.5sp"
                menu_bar.add_widget(b)
            self.kok_kutu.add_widget(menu_bar)

            durum_bar = BoxLayout(size_hint_y=None, height="30dp", spacing=4)
            self.ust_lbl.size_hint_x = 0.54
            self.ust_lbl.font_size = "10.5sp"
            self.ust_lbl.halign = "left"
            self.renk_onizleme.size_hint_x = 0.25
            self.btn_geri.size_hint_x = 0.21
            durum_bar.add_widget(self.ust_lbl)
            durum_bar.add_widget(self.renk_onizleme)
            durum_bar.add_widget(self.btn_geri)
            self.kok_kutu.add_widget(durum_bar)

            self.baglamsal_bar.orientation = "horizontal"
            self.baglamsal_bar.size_hint_y = None
            self.baglamsal_bar.height = "34dp"
            self.kok_kutu.add_widget(self.baglamsal_bar)

            self.kok_kutu.add_widget(self.cerceve)

            alt_bar = BoxLayout(size_hint_y=None, height="38dp", spacing=3)
            self.btn_alt_kapat.size_hint_x = 0.14
            self.btn_zoom_eksi.size_hint_x = 0.14
            self.btn_zoom_sifirla.size_hint_x = 0.14
            self.btn_zoom_arti.size_hint_x = 0.14
            self.btn_alt_kaydir.size_hint_x = 0.19
            self.btn_alt_kaydet.size_hint_x = 0.25
            alt_bar.add_widget(self.btn_alt_kapat)
            alt_bar.add_widget(self.btn_zoom_eksi)
            alt_bar.add_widget(self.btn_zoom_sifirla)
            alt_bar.add_widget(self.btn_zoom_arti)
            alt_bar.add_widget(self.btn_alt_kaydir)
            alt_bar.add_widget(self.btn_alt_kaydet)
            self.kok_kutu.add_widget(alt_bar)

        self._baglamsal_secenekleri_guncelle()
        Clock.schedule_once(lambda dt: self.tuval._ciz(), 0.05)

    def _klasor_sec_ac(self, *args):
        DosyaSeciciPopup(secim_modu="klasor", on_secim=self._klasor_yukle).open()

    def _klasor_yukle(self, yol):
        self.kaynak_klasor = yol
        self._dosya_listesini_yenile()
        self.indeks = 0
        if self.dosyalar:
            self._kare_goster()
        else:
            self.ust_lbl.text = "Klasörde uygun resim yok."

    def _dosya_sec_ac(self, *args):
        DosyaSeciciPopup(
            secim_modu="dosya",
            filtre=["*.png", "*.webp", "*.jpg", "*.jpeg"],
            on_secim=self._tek_dosya_yukle
        ).open()

    def _tek_dosya_yukle(self, yol):
        klasor = os.path.dirname(yol)
        secilen_ad = os.path.basename(yol)
        self.kaynak_klasor = klasor
        self._dosya_listesini_yenile()
        if secilen_ad not in self.dosyalar:
            self.dosyalar = [secilen_ad]
        self.indeks = self.dosyalar.index(secilen_ad)
        self._kare_goster()

    def _kare_goster(self):
        if not self.dosyalar:
            return
        ad = self.dosyalar[self.indeks]
        yol = os.path.join(self.kaynak_klasor, ad)
        self.ust_lbl.text = f"[{self.indeks + 1}/{len(self.dosyalar)}] {ad}"
        self.zoom_sld.value = 1.0
        try:
            self.tuval.resim_yukle(PILImage.open(yol))
        except Exception as e:
            self.ust_lbl.text = f"Hata: {e}"

    def _gezin(self, adim):
        if not self.dosyalar:
            return
        self.indeks = (self.indeks + adim) % len(self.dosyalar)
        self._kare_goster()

    def _kaydet(self, *args):
        if self.tuval.pil_img is None:
            return
        if self.tuval.yapistir_aktif:
            self.tuval.yapistirmayi_sabitle()
        if not self.dosyalar:
            self._farkli_kaydet_popup()
            return
        ad = self.dosyalar[self.indeks]
        ad_kok, _ = os.path.splitext(ad)
        hedef = os.path.join(self.kaynak_klasor, f"{ad_kok}.png")
        try:
            self.tuval.pil_img.save(hedef, "PNG")
            self.ust_lbl.text = f"Kaydedildi: {ad_kok}.png"
            self.log_cb(f" — Düzenlendi ve kaydedildi: {ad_kok}.png")
        except Exception as e:
            self.ust_lbl.text = f"Kayıt hatası: {e}"

    def _farkli_kaydet_popup(self, *args):
        if self.tuval.pil_img is None:
            return
        if self.tuval.yapistir_aktif:
            self.tuval.yapistirmayi_sabitle()
        pop = Popup(title="PNG Olarak Kaydet", size_hint=(0.75, 0.45))
        kutu = BoxLayout(orientation="vertical", padding=10, spacing=8)

        satir = BoxLayout(size_hint_y=None, height="38dp", spacing=6)
        satir.add_widget(Label(text="Dosya Adı:", size_hint_x=0.35))
        varsayilan = os.path.splitext(self.dosyalar[self.indeks])[0] + "_yeni" if self.dosyalar else "cizim_1"
        inp_ad = TextInput(text=varsayilan, multiline=False, size_hint_x=0.65)
        satir.add_widget(inp_ad)

        alt = BoxLayout(size_hint_y=None, height="42dp", spacing=8)
        btn_iptal = Button(text="İptal", background_color=(0.65, 0.2, 0.2, 1))
        btn_ok = Button(text="Kaydet", bold=True, background_color=(0.15, 0.65, 0.3, 1))

        def _kayit_yap(*a):
            ad = inp_ad.text.strip() or "cizim"
            if not ad.lower().endswith(".png"):
                ad += ".png"
            hedef = os.path.join(self.kaynak_klasor, ad)
            try:
                self.tuval.pil_img.save(hedef, "PNG")
                self.ust_lbl.text = f"Kaydedildi: {ad}"
                self.log_cb(f" — Kaydedildi: {ad}")
                self._dosya_listesini_yenile()
                if ad in self.dosyalar:
                    self.indeks = self.dosyalar.index(ad)
            except Exception as e:
                self.ust_lbl.text = f"Hata: {e}"
            pop.dismiss()

        btn_iptal.bind(on_release=lambda *a: pop.dismiss())
        btn_ok.bind(on_release=_kayit_yap)
        alt.add_widget(btn_iptal)
        alt.add_widget(btn_ok)

        kutu.add_widget(satir)
        kutu.add_widget(alt)
        pop.content = kutu
        pop.open()

    def _yeni_tuval_popup(self, *args):
        pop = Popup(title="Yeni Boş Şeffaf Tuval", size_hint=(0.78, 0.55))
        icerik = BoxLayout(orientation="vertical", padding=10, spacing=8)

        satir_w = BoxLayout(size_hint_y=None, height="38dp", spacing=6)
        satir_w.add_widget(Label(text="Genişlik (px):", size_hint_x=0.45))
        inp_w = TextInput(text="512", multiline=False, input_filter="int", size_hint_x=0.55)
        satir_w.add_widget(inp_w)

        satir_h = BoxLayout(size_hint_y=None, height="38dp", spacing=6)
        satir_h.add_widget(Label(text="Yükseklik (px):", size_hint_x=0.45))
        inp_h = TextInput(text="512", multiline=False, input_filter="int", size_hint_x=0.55)
        satir_h.add_widget(inp_h)

        btn_bar = BoxLayout(size_hint_y=None, height="42dp", spacing=8)
        btn_iptal = Button(text="İptal", background_color=(0.65, 0.2, 0.2, 1))
        btn_olustur = Button(text="Oluştur", bold=True, background_color=(0.15, 0.65, 0.3, 1))

        def _olustur(*a):
            try:
                w = max(16, min(2048, int(inp_w.text or 512)))
                h = max(16, min(2048, int(inp_h.text or 512)))
            except ValueError:
                w, h = 512, 512
            self.dosyalar = []
            self.tuval.resim_yukle(PILImage.new("RGBA", (w, h), (0, 0, 0, 0)))
            self.ust_lbl.text = f"Yeni Tuval ({w}x{h})"
            self._mod_sec("firca")
            pop.dismiss()

        btn_iptal.bind(on_release=lambda *a: pop.dismiss())
        btn_olustur.bind(on_release=_olustur)
        btn_bar.add_widget(btn_iptal)
        btn_bar.add_widget(btn_olustur)

        icerik.add_widget(satir_w)
        icerik.add_widget(satir_h)
        icerik.add_widget(btn_bar)
        pop.content = icerik
        pop.open()

    def _ayna_degistir(self, *args):
        if self.tuval.yapistir_aktif:
            if not getattr(self, "_parca_son_ayna_yatay", False):
                self.tuval.yapistir_aynala(yatay=True)
                self._parca_son_ayna_yatay = True
            else:
                self.tuval.yapistir_aynala(yatay=False)
                self._parca_son_ayna_yatay = False
            return

        modlar = [("yok", "Ayna: Yok"), ("yatay", "Ayna: Yatay"), ("dikey", "Ayna: Dikey")]
        mevcut = [m[0] for m in modlar].index(self.tuval.simetri_modu)
        yeni_kod, yeni_yazi = modlar[(mevcut + 1) % len(modlar)]
        self.tuval.simetri_modu = yeni_kod
        self.btn_ayna.text = yeni_yazi
        self.btn_ayna.background_color = (0.18, 0.65, 0.45, 1) if yeni_kod != "yok" else (0.25, 0.45, 0.60, 1)
        self.tuval._ciz()

    def _dolu_degistir(self, *args):
        self.tuval.sekil_dolu = not self.tuval.sekil_dolu
        self.btn_dolu.text = "İçi: Dolu" if self.tuval.sekil_dolu else "İçi: Boş"
        self.btn_dolu.background_color = (0.25, 0.55, 0.45, 1) if self.tuval.sekil_dolu else (0.35, 0.35, 0.45, 1)

    def _kenar_degistir(self, *args):
        pop = Popup(title="Çokgen & Yıldız Seç", size_hint=(0.82, 0.72))
        ana = BoxLayout(orientation="vertical", padding=8, spacing=6)

        izgara = GridLayout(cols=2, spacing=5)
        secenekler = [
            ("Üçgen (3)", 3),
            ("Kare / Dörtgen (4)", 4),
            ("Beşgen (5)", 5),
            ("Altıgen (6)", 6),
            ("Yedigen (7)", 7),
            ("Sekizgen (8)", 8),
            ("Onikigen (12)", 12),
            ("5 Köşeli Yıldız", -5),
            ("6 Köşeli Yıldız", -6),
            ("8 Köşeli Yıldız", -8),
        ]

        def _sec(deger):
            self.tuval.kenar_sayisi = deger
            self.btn_kenar.text = f"{abs(deger)} Yıldız" if deger < 0 else f"{deger} Gen"
            self._mod_sec("duzgun")
            pop.dismiss()

        for ad, val in secenekler:
            renk = (0.48, 0.32, 0.62, 1) if val < 0 else (0.25, 0.42, 0.65, 1)
            b = Button(text=ad, font_size="11sp", bold=True, background_color=renk)
            b.bind(on_release=lambda *a, v=val: _sec(v))
            izgara.add_widget(b)

        ana.add_widget(izgara)

        ozel_satir = BoxLayout(size_hint_y=None, height="38dp", spacing=5)
        inp_ozel = TextInput(hint_text="Özel kenar (3-36)", multiline=False, input_filter="int", size_hint_x=0.62)
        btn_ozel = Button(text="Uygula", size_hint_x=0.38, bold=True, background_color=(0.18, 0.60, 0.35, 1))

        def _ozel_uygula(*a):
            try:
                k = max(3, min(36, int(inp_ozel.text)))
                _sec(k)
            except ValueError:
                pass

        btn_ozel.bind(on_release=_ozel_uygula)
        ozel_satir.add_widget(inp_ozel)
        ozel_satir.add_widget(btn_ozel)
        ana.add_widget(ozel_satir)

        pop.content = ana
        pop.open()

    def _palet_ac(self, *args):
        RenkSeciciPopup(
            mevcut_rgba=self.tuval.aktif_renk,
            on_renk_secildi=self._paletten_renk_geldi
        ).open()

    def _paletten_renk_geldi(self, rgba):
        if len(rgba) == 3:
            rgba = (rgba[0], rgba[1], rgba[2], 255)
        self.tuval.aktif_renk = rgba
        self._renk_guncelle(rgba)

    def _renk_guncelle(self, rgba):
        if len(rgba) == 3:
            rgba = (rgba[0], rgba[1], rgba[2], 255)
        r, g, b, a = rgba
        self.renk_onizleme.background_color = (r / 255.0, g / 255.0, b / 255.0, max(0.2, a / 255.0))
        parlak = (r * 299 + g * 587 + b * 114) / 1000 > 128
        self.renk_onizleme.color = (0, 0, 0, 1) if parlak else (1, 1, 1, 1)
        self.renk_onizleme.text = f"Palet %{int(a / 2.55)}"

    def _yapistir_tetikle(self, *args):
        self.tuval.yapistir_modu_ac()
        self._baglamsal_secenekleri_guncelle()

    def _mod_sec(self, yeni_mod):
        if self.tuval.yapistir_aktif:
            self.tuval.yapistirmayi_sabitle()

        self.tuval.mod = yeni_mod
        if yeni_mod != "cokgen":
            self.tuval.cokgen_noktalar = []
        if yeni_mod != "sec":
            self.tuval.secim_kutu = None
        self.tuval._ciz()

        etiket_harita = {
            "firca": ("Fırça v", "cizim"),
            "kalem": ("Kalem v", "cizim"),
            "silgi": ("Silgi v", "cizim"),
            "kova": ("Kova v", "cizim"),
            "damlalik": ("Damlalık v", "cizim"),
            "yazi": ("Yazı v", "cizim"),
            "daire": ("Daire v", "sekil"),
            "duzgun": ("Çokgen v", "sekil"),
            "cokgen": ("Serbest v", "sekil"),
            "sec": ("Seç v", "duzen"),
            "kaydir": ("Kaydır v", "duzen"),
        }
        self.btn_menu_cizim.text = "Çizim v"
        self.btn_menu_sekil.text = "Şekiller v"
        self.btn_menu_duzen.text = "Düzen v"

        if yeni_mod in etiket_harita:
            yazi, grup = etiket_harita[yeni_mod]
            if grup == "cizim":
                self.btn_menu_cizim.text = yazi
            elif grup == "sekil":
                self.btn_menu_sekil.text = yazi
            elif grup == "duzen":
                self.btn_menu_duzen.text = yazi

        if yeni_mod == "kaydir":
            self.btn_alt_kaydir.background_color = (0.85, 0.48, 0.12, 1)
            self.btn_alt_kaydir.text = "Kaydır: Açık"
        else:
            self._onceki_arac_modu = yeni_mod
            self.btn_alt_kaydir.background_color = (0.30, 0.36, 0.46, 1)
            self.btn_alt_kaydir.text = "Kaydır"

        self._baglamsal_secenekleri_guncelle()

    def _kaydir_toggle(self, *args):
        if self.tuval.mod == "kaydir":
            self._mod_sec(self._onceki_arac_modu or "firca")
        else:
            self._mod_sec("kaydir")

    def _firca_degistir(self, inst, val):
        cap = int(val)
        self.tuval.firca_yaricap = cap
        etiket = "Kalın" if self.tuval.mod in ("daire", "duzgun", "cokgen") else "Boy"
        self.firca_lbl.text = f"{etiket}: {cap}"

    def _zoom_degistir(self, inst, val):
        z = round(float(val), 2)
        self.tuval.zoom_ayarla(z)
        self.zoom_lbl.text = f"Zoom: {z:.1f}x"
        self.btn_zoom_sifirla.text = f"Z:{z:.1f}x" if Window.width > Window.height else f"{z:.1f}x"

    def _zoom_adim(self, fark):
        yeni = max(1.0, min(5.0, round(self.tuval.zoom + fark, 2)))
        self.zoom_sld.value = yeni
        self._zoom_degistir(None, yeni)

    def _zoom_sifirla(self):
        self.tuval.pan_x = 0.0
        self.tuval.pan_y = 0.0
        self.zoom_sld.value = 1.0
        self._zoom_degistir(None, 1.0)

class AkilliIsaretlemePopup(Popup):
    """
    Parmağın 100px yukarısında çubuk+ok işaretçisi, üst köşede canlı 4x zoom büyüteç penceresi
    ve Geri Al desteği ile milimetrik Yeşil (Kalsın) / Kırmızı (Silinsin) işaretleme yapar.
    """
    def __init__(self, kaynak_klasor, cikti_klasoru=None, log_cb=print, **kwargs):
        super().__init__(**kwargs)
        self.title = "Hassas Ok İşaretleyici & Akıllı Kesim"
        self.size_hint = (0.98, 0.96)
        self.log_cb = log_cb

        uzantilar = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')
        if os.path.isfile(kaynak_klasor):
            self.kaynak_klasor = os.path.dirname(kaynak_klasor)
            dosyalar = [os.path.basename(kaynak_klasor)]
        else:
            self.kaynak_klasor = kaynak_klasor
            try:
                ham = os.listdir(kaynak_klasor)
            except Exception as e:
                ham = []
                self.log_cb(f"Klasör okuma hatası: {e}")
            dosyalar = [f for f in ham if f.lower().endswith(uzantilar)]
            dosyalar.sort(key=lambda m: [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', m)])

        self.cikti_klasoru = cikti_klasoru or os.path.join(self.kaynak_klasor, "Akilli_Seffaf_Sonuclar")
        os.makedirs(self.cikti_klasoru, exist_ok=True)
        self.dosyalar = dosyalar
        self.indeks = 0
        self.mod = "koru"
        self.firca_cap = 4
        self.parmak_ofset_y = 100
        self.orijinal_bgra = None
        self.sonuc_bgra = None
        self.koru_maske = None
        self.sil_maske = None
        self.onizleme_modu = False
        self.gecmis = []

        from kivy.uix.floatlayout import FloatLayout

        ana = BoxLayout(orientation="vertical", spacing=4, padding=6)
        self.ust_lbl = Label(text="", size_hint_y=None, height="24dp", font_size="12sp", bold=True)
        ana.add_widget(self.ust_lbl)

        self.tuval_alani = FloatLayout(size_hint_y=1)
        with self.tuval_alani.canvas.before:
            Color(0.14, 0.16, 0.20, 1)
            self.bg_rect = Rectangle(pos=self.tuval_alani.pos, size=self.tuval_alani.size)
        self.tuval_alani.bind(
            pos=lambda inst, val: setattr(self.bg_rect, "pos", val),
            size=lambda inst, val: setattr(self.bg_rect, "size", val)
        )

        self.img_widget = KivyImage(allow_stretch=True, keep_ratio=True, size_hint=(1, 1), pos_hint={"x": 0, "y": 0})
        self.img_widget.bind(
            on_touch_down=self._dokunma_basladi,
            on_touch_move=self._dokunma_suruklendi,
            on_touch_up=self._dokunma_bitti
        )
        self.tuval_alani.add_widget(self.img_widget)

        with self.img_widget.canvas.after:
            self.imlec_renk = Color(0.2, 1.0, 0.4, 0.0)
            self.hedef_nokta = Line(circle=(0, 0, 3), width=1.6)
            self.cubuk_govde = Line(points=[0, 0, 0, 0], width=2.2)
            self.ok_sol_kanat = Line(points=[0, 0, 0, 0], width=2.2)
            self.ok_sag_kanat = Line(points=[0, 0, 0, 0], width=2.2)
            self.parmak_halka = Line(circle=(0, 0, 10), width=1.2)
            self.dis_halka_renk = Color(1.0, 1.0, 1.0, 0.0)
            self.hedef_dis_halka = Line(circle=(0, 0, 14), width=1.1)

        self.buyutec_kutusu = BoxLayout(
            size_hint=(None, None), size=("140dp", "140dp"),
            pos_hint={"right": 0.98, "top": 0.98}, opacity=0.0
        )
        with self.buyutec_kutusu.canvas.before:
            Color(0.10, 0.12, 0.16, 1)
            self.buyutec_bg = Rectangle(pos=self.buyutec_kutusu.pos, size=self.buyutec_kutusu.size)
        with self.buyutec_kutusu.canvas.after:
            self.buyutec_cerceve_renk = Color(0.2, 0.95, 0.45, 1)
            self.buyutec_cerceve = Line(rectangle=(0, 0, 140, 140), width=2.2)

        self.buyutec_img = KivyImage(allow_stretch=True, keep_ratio=True)
        self.buyutec_kutusu.add_widget(self.buyutec_img)
        self.buyutec_kutusu.bind(pos=self._buyutec_cerceve_guncelle, size=self._buyutec_cerceve_guncelle)
        self.tuval_alani.add_widget(self.buyutec_kutusu)
        ana.add_widget(self.tuval_alani)

        bar1 = BoxLayout(size_hint_y=None, height="38dp", spacing=3)
        self.btn_koru = Button(text="+ Kalsın", background_color=(0.15, 0.70, 0.30, 1), bold=True, font_size="11sp")
        self.btn_sil = Button(text="- Silinsin", background_color=(0.30, 0.32, 0.38, 1), bold=True, font_size="11sp")
        self.btn_manuel = Button(text="İnce Silgi", background_color=(0.30, 0.32, 0.38, 1), font_size="11sp")
        btn_geri = Button(text="Geri Al", background_color=(0.45, 0.35, 0.60, 1), font_size="11sp", size_hint_x=0.80)
        btn_temiz = Button(text="Temizle", background_color=(0.45, 0.30, 0.30, 1), font_size="11sp", size_hint_x=0.80)

        self.btn_koru.bind(on_release=lambda *a: self._mod_degistir("koru"))
        self.btn_sil.bind(on_release=lambda *a: self._mod_degistir("sil"))
        self.btn_manuel.bind(on_release=lambda *a: self._mod_degistir("ince_silgi"))
        btn_geri.bind(on_release=self._geri_al)
        btn_temiz.bind(on_release=self._isaretleri_temizle)

        bar1.add_widget(self.btn_koru)
        bar1.add_widget(self.btn_sil)
        bar1.add_widget(self.btn_manuel)
        bar1.add_widget(btn_geri)
        bar1.add_widget(btn_temiz)
        ana.add_widget(bar1)

        bar2 = BoxLayout(size_hint_y=None, height="40dp", spacing=4)
        btn_kucult = Button(text="-", size_hint_x=0.11, bold=True, background_color=(0.25, 0.40, 0.55, 1))
        self.lbl_cap = Label(text=f"{self.firca_cap}px", size_hint_x=0.16, font_size="11.5sp", bold=True)
        btn_buyut = Button(text="+", size_hint_x=0.11, bold=True, background_color=(0.25, 0.40, 0.55, 1))
        btn_hesapla = Button(text="AKILLI KESİM YAP", size_hint_x=0.62, bold=True, font_size="12sp", background_color=(0.88, 0.48, 0.10, 1))

        btn_kucult.bind(on_release=lambda *a: self._cap_ayarla(-2))
        btn_buyut.bind(on_release=lambda *a: self._cap_ayarla(2))
        btn_hesapla.bind(on_release=self._akilli_kesim_calistir)

        bar2.add_widget(btn_kucult)
        bar2.add_widget(self.lbl_cap)
        bar2.add_widget(btn_buyut)
        bar2.add_widget(btn_hesapla)
        ana.add_widget(bar2)

        alt = BoxLayout(size_hint_y=None, height="42dp", spacing=6)
        btn_kapat = Button(text="Kapat", size_hint_x=0.22, background_color=(0.65, 0.22, 0.22, 1))
        btn_atla = Button(text="Atla >", size_hint_x=0.28, background_color=(0.40, 0.40, 0.25, 1))
        btn_kaydet = Button(text="KAYDET & SONRAKİ", size_hint_x=0.50, bold=True, background_color=(0.15, 0.65, 0.32, 1))

        btn_kapat.bind(on_release=lambda *a: self.dismiss())
        btn_atla.bind(on_release=lambda *a: self._sonraki_kare(kaydet=False))
        btn_kaydet.bind(on_release=lambda *a: self._sonraki_kare(kaydet=True))

        alt.add_widget(btn_kapat)
        alt.add_widget(btn_atla)
        alt.add_widget(btn_kaydet)
        ana.add_widget(alt)

        self.content = ana
        if self.dosyalar:
            self._kare_yukle()
        else:
            self.ust_lbl.text = "Klasörde resim bulunamadı!"

    def _buyutec_cerceve_guncelle(self, inst, val):
        self.buyutec_bg.pos = inst.pos
        self.buyutec_bg.size = inst.size
        self.buyutec_cerceve.rectangle = (inst.x, inst.y, inst.width, inst.height)

    def _imlec_ciz(self, parmak_x, parmak_y, gorunur=True):
        if not gorunur:
            self.imlec_renk.a = 0.0
            self.dis_halka_renk.a = 0.0
            return None

        hx = parmak_x
        hy = parmak_y + self.parmak_ofset_y

        if self.mod == "koru":
            self.imlec_renk.rgba = (0.15, 1.0, 0.35, 0.95)
            self.buyutec_cerceve_renk.rgba = (0.15, 1.0, 0.35, 1.0)
        elif self.mod == "sil":
            self.imlec_renk.rgba = (1.0, 0.25, 0.25, 0.95)
            self.buyutec_cerceve_renk.rgba = (1.0, 0.25, 0.25, 1.0)
        else:
            self.imlec_renk.rgba = (0.25, 0.75, 1.0, 0.95)
            self.buyutec_cerceve_renk.rgba = (0.25, 0.75, 1.0, 1.0)

        self.parmak_halka.circle = (parmak_x, parmak_y, 9)
        cubuk_bas_y = parmak_y + 11
        cubuk_bit_y = hy - 3
        self.cubuk_govde.points = [hx, cubuk_bas_y, hx, cubuk_bit_y]
        self.ok_sol_kanat.points = [hx - 7, cubuk_bit_y - 10, hx, cubuk_bit_y]
        self.ok_sag_kanat.points = [hx + 7, cubuk_bit_y - 10, hx, cubuk_bit_y]

        yaricap = max(2, self.firca_cap // 2)
        self.hedef_nokta.circle = (hx, hy, yaricap)
        self.dis_halka_renk.rgba = (1.0, 1.0, 1.0, 0.42)
        self.hedef_dis_halka.circle = (hx, hy, yaricap + 10)

        return (hx, hy)

    def _mod_degistir(self, yeni_mod):
        self.mod = yeni_mod
        pasif = (0.30, 0.32, 0.38, 1)
        self.btn_koru.background_color = (0.15, 0.70, 0.30, 1) if yeni_mod == "koru" else pasif
        self.btn_sil.background_color = (0.80, 0.22, 0.22, 1) if yeni_mod == "sil" else pasif
        self.btn_manuel.background_color = (0.20, 0.55, 0.85, 1) if yeni_mod == "ince_silgi" else pasif
        if yeni_mod in ("koru", "sil") and self.onizleme_modu:
            self.onizleme_modu = False
            self._ekrani_guncelle()

    def _cap_ayarla(self, fark):
        self.firca_cap = max(1, min(40, self.firca_cap + fark))
        self.lbl_cap.text = f"{self.firca_cap}px"
    def _geri_al(self, *a):
        if not self.gecmis:
            return
        eski_koru, eski_sil, eski_sonuc, eski_onizleme = self.gecmis.pop()
        self.koru_maske = eski_koru
        self.sil_maske = eski_sil
        self.sonuc_bgra = eski_sonuc
        self.onizleme_modu = eski_onizleme
        self._ekrani_guncelle()

    def _isaretleri_temizle(self, *a):
        if self.orijinal_bgra is not None:
            self.gecmis.clear()
            h, w = self.orijinal_bgra.shape[:2]
            self.koru_maske = np.zeros((h, w), dtype=np.uint8)
            self.sil_maske = np.zeros((h, w), dtype=np.uint8)
            self.sonuc_bgra = None
            self.onizleme_modu = False
            self._ekrani_guncelle()

    def _kare_yukle(self):
        if self.indeks >= len(self.dosyalar):
            self.log_cb(f"TAMAMLANDI! Sonuçlar '{os.path.basename(self.cikti_klasoru)}' klasörüne kaydedildi.")
            self.dismiss()
            return

        import motor
        ad = self.dosyalar[self.indeks]
        yol = os.path.join(self.kaynak_klasor, ad)
        self.ust_lbl.text = f"[{self.indeks + 1}/{len(self.dosyalar)}] {ad} - Ok ucuyla işaretleyin"

        ham = motor.cv2_oku_guvenli(yol, motor.cv2.IMREAD_UNCHANGED)
        if ham is None:
            self.indeks += 1
            self._kare_yukle()
            return

        if ham.ndim == 2:
            ham = motor.cv2.cvtColor(ham, motor.cv2.COLOR_GRAY2BGRA)
        elif ham.shape[2] == 3:
            ham = motor.cv2.cvtColor(ham, motor.cv2.COLOR_BGR2BGRA)

        self.orijinal_bgra = ham
        self.sonuc_bgra = None
        self.onizleme_modu = False
        self.gecmis.clear()
        h, w = ham.shape[:2]

        self.koru_maske = np.zeros((h, w), dtype=np.uint8)
        self.sil_maske = np.zeros((h, w), dtype=np.uint8)

        self._ekrani_guncelle()

    def _kompozit_goruntu_uret(self):
        """Ekranda ve büyüteçte gösterilecek güncel BGR görüntüsünü üretir."""
        h, w = self.orijinal_bgra.shape[:2]
        if self.onizleme_modu and self.sonuc_bgra is not None:
            yy, xx = np.indices((h, w))
            desen = ((xx // 10) + (yy // 10)) % 2
            dama = np.where(desen[:, :, None] == 0, 210, 155).astype(np.uint8)
            dama_bgr = np.repeat(dama, 3, axis=2)

            alfa = self.sonuc_bgra[:, :, 3:4].astype(np.float32) / 255.0
            bgr = self.sonuc_bgra[:, :, :3].astype(np.float32)
            return (bgr * alfa + dama_bgr.astype(np.float32) * (1.0 - alfa)).astype(np.uint8)

        goster_bgr = self.orijinal_bgra[:, :, :3].copy()
        if self.koru_maske is not None and np.any(self.koru_maske > 0):
            yesil = np.zeros_like(goster_bgr)
            yesil[:] = (40, 240, 75)
            m = self.koru_maske > 0
            goster_bgr[m] = (goster_bgr[m] * 0.40 + yesil[m] * 0.60).astype(np.uint8)

        if self.sil_maske is not None and np.any(self.sil_maske > 0):
            kirmizi = np.zeros_like(goster_bgr)
            kirmizi[:] = (40, 40, 245)
            m = self.sil_maske > 0
            goster_bgr[m] = (goster_bgr[m] * 0.40 + kirmizi[m] * 0.60).astype(np.uint8)

        return goster_bgr

    def _ekrani_guncelle(self):
        if self.orijinal_bgra is None:
            return None
        import motor
        h, w = self.orijinal_bgra.shape[:2]
        goster_bgr = self._kompozit_goruntu_uret()

        rgb = motor.cv2.cvtColor(goster_bgr, motor.cv2.COLOR_BGR2RGB)
        rgb = motor.cv2.flip(rgb, 0)
        tex = Texture.create(size=(w, h), colorfmt="rgb")
        tex.blit_buffer(rgb.tobytes(), colorfmt="rgb", bufferfmt="ubyte")
        self.img_widget.texture = tex
        return goster_bgr

    def _buyutec_guncelle(self, goster_bgr, px, py, r_piksel, hedef_ekran_x):
        import motor
        if hedef_ekran_x > self.tuval_alani.center_x:
            self.buyutec_kutusu.pos_hint = {"x": 0.02, "top": 0.98}
        else:
            self.buyutec_kutusu.pos_hint = {"right": 0.98, "top": 0.98}

        self.buyutec_kutusu.opacity = 1.0
        ih, iw = goster_bgr.shape[:2]
        zoom_yaricap = max(22, r_piksel * 5)
        boyut = zoom_yaricap * 2

        tuval_zoom = np.full((boyut, boyut, 3), (30, 34, 42), dtype=np.uint8)
        x1, y1 = px - zoom_yaricap, py - zoom_yaricap
        x2, y2 = px + zoom_yaricap, py + zoom_yaricap

        sx1, sy1 = max(0, x1), max(0, y1)
        sx2, sy2 = min(iw, x2), min(ih, y2)

        if sx2 > sx1 and sy2 > sy1:
            dx1, dy1 = sx1 - x1, sy1 - y1
            dx2, dy2 = dx1 + (sx2 - sx1), dy1 + (sy2 - sy1)
            tuval_zoom[dy1:dy2, dx1:dx2] = goster_bgr[sy1:sy2, sx1:sx2]

        renk_bgr = (60, 245, 90) if self.mod == "koru" else ((60, 60, 245) if self.mod == "sil" else (245, 190, 60))
        motor.cv2.circle(tuval_zoom, (zoom_yaricap, zoom_yaricap), max(1, r_piksel), renk_bgr, 1)
        motor.cv2.circle(tuval_zoom, (zoom_yaricap, zoom_yaricap), max(5, r_piksel + 7), (220, 220, 220), 1)
        motor.cv2.line(tuval_zoom, (zoom_yaricap - 4, zoom_yaricap), (zoom_yaricap + 4, zoom_yaricap), (255, 255, 255), 1)
        motor.cv2.line(tuval_zoom, (zoom_yaricap, zoom_yaricap - 4), (zoom_yaricap, zoom_yaricap + 4), (255, 255, 255), 1)

        rgb = motor.cv2.cvtColor(tuval_zoom, motor.cv2.COLOR_BGR2RGB)
        rgb = motor.cv2.flip(rgb, 0)
        tex = Texture.create(size=(boyut, boyut), colorfmt="rgb")
        tex.blit_buffer(rgb.tobytes(), colorfmt="rgb", bufferfmt="ubyte")
        self.buyutec_img.texture = tex

    def _dokunma_basladi(self, inst, touch):
        if inst.collide_point(*touch.pos) and self.orijinal_bgra is not None:
            if len(self.gecmis) >= 20:
                self.gecmis.pop(0)
            self.gecmis.append((
                self.koru_maske.copy(),
                self.sil_maske.copy(),
                self.sonuc_bgra.copy() if self.sonuc_bgra is not None else None,
                self.onizleme_modu
            ))
            hedef = self._imlec_ciz(touch.x, touch.y, gorunur=True)
            if hedef:
                self._nokta_isle(hedef)
            return True
        return False

    def _dokunma_suruklendi(self, inst, touch):
        if inst.collide_point(*touch.pos) and self.orijinal_bgra is not None:
            hedef = self._imlec_ciz(touch.x, touch.y, gorunur=True)
            if hedef:
                self._nokta_isle(hedef)
            return True
        return False

    def _dokunma_bitti(self, inst, touch):
        self._imlec_ciz(0, 0, gorunur=False)
        self.buyutec_kutusu.opacity = 0.0
        return False
    def _nokta_isle(self, hedef_pos):
        import motor
        ih, iw = self.orijinal_bgra.shape[:2]
        nw, nh = self.img_widget.norm_image_size
        if nw <= 0 or nh <= 0:
            return

        sol = self.img_widget.center_x - (nw / 2.0)
        alt = self.img_widget.center_y - (nh / 2.0)
        rx = (hedef_pos[0] - sol) / nw
        ry = 1.0 - ((hedef_pos[1] - alt) / nh)

        if not (0.0 <= rx <= 1.0 and 0.0 <= ry <= 1.0):
            return

        px = int(rx * iw)
        py = int(ry * ih)
        r = max(1, int(self.firca_cap * (iw / nw)))

        if self.mod == "koru":
            self.onizleme_modu = False
            motor.cv2.circle(self.koru_maske, (px, py), r, 255, -1)
            motor.cv2.circle(self.sil_maske, (px, py), r, 0, -1)
        elif self.mod == "sil":
            self.onizleme_modu = False
            motor.cv2.circle(self.sil_maske, (px, py), r, 255, -1)
            motor.cv2.circle(self.koru_maske, (px, py), r, 0, -1)
        elif self.mod == "ince_silgi":
            if self.sonuc_bgra is None:
                self._akilli_kesim_calistir()
            alfa_kopya = np.ascontiguousarray(self.sonuc_bgra[:, :, 3])
            motor.cv2.circle(alfa_kopya, (px, py), r, 0, -1)
            self.sonuc_bgra[:, :, 3] = alfa_kopya
            self.onizleme_modu = True

        goster_bgr = self._ekrani_guncelle()
        if goster_bgr is not None:
            self._buyutec_guncelle(goster_bgr, px, py, r, hedef_pos[0])

    def _akilli_kesim_calistir(self, *a):
        if self.orijinal_bgra is None:
            return
        import motor
        self.ust_lbl.text = "Akıllı kesim hesaplanıyor..."
        self.sonuc_bgra = motor.akilli_isaretli_kesim(
            self.orijinal_bgra, self.koru_maske, self.sil_maske, tiras_px=0
        )
        self.onizleme_modu = True
        ad = self.dosyalar[self.indeks]
        self.ust_lbl.text = f"[{self.indeks + 1}/{len(self.dosyalar)}] {ad} (Sonuç Önizleme)"
        self._ekrani_guncelle()

    def _sonraki_kare(self, kaydet=True):
        if not self.dosyalar or self.indeks >= len(self.dosyalar):
            self.dismiss()
            return

        if kaydet:
            import motor
            if self.sonuc_bgra is None:
                self._akilli_kesim_calistir()
            ad = self.dosyalar[self.indeks]
            ad_kok, _ = os.path.splitext(ad)
            hedef = os.path.join(self.cikti_klasoru, f"{ad_kok}_seffaf.png")
            motor.cv2_yaz_guvenli(hedef, self.sonuc_bgra)
            self.log_cb(f" — Akıllı kesim kaydedildi: {os.path.basename(hedef)}")

        self.indeks += 1
        self._kare_yukle()

class VideoDuzenlePopup(Popup):
    """Android ve masaüstü uyumlu canlı ayar önizlemeli ve oynatıcılı video kesme, kırpma, boyutlandırma, FPS değiştirme, döndürme ve ekleme penceresi."""
    def __init__(self, video_yolu, log_cb=print, arka_plan_cb=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Video Düzenleme Stüdyosu"
        self.size_hint = (0.98, 0.96)
        self.video_yolu = video_yolu
        self.log_cb = log_cb
        self.arka_plan_cb = arka_plan_cb
        self.ek_video_yolu = None
        self.ek_video_sure = 0.0
        self.dondur_kod = "0"
        self.dondur_secenekleri = [
            ("0", "Döndür: Yok"),
            ("1", "Döndür: 90° Sola"),
            ("2", "Döndür: 90° Sağa"),
            ("3", "Döndür: 180°"),
            ("4", "Yatay Ayna"),
            ("5", "Dikey Ayna"),
        ]
        self.dondur_idx = 0
        self._oynatma_ev = None
        self._son_kare_ham = None

        import motor
        ilk_kare, self.fps, self.sure_sn, self.orig_w, self.orig_h = motor.video_kare_ve_bilgi_getir(video_yolu, 0.0)
        if self.sure_sn <= 0:
            self.sure_sn = 1.0
        self._son_kare_ham = ilk_kare

        ana = BoxLayout(orientation="vertical", spacing=4, padding=6)

        self.bilgi_lbl = Label(
            text=f"{os.path.basename(video_yolu)} | {self.orig_w}x{self.orig_h} | {self.sure_sn} sn",
            size_hint_y=None, height="24dp", font_size="11sp", bold=True, color=(0.4, 0.85, 1.0, 1)
        )
        ana.add_widget(self.bilgi_lbl)

        onizleme_kutu = BoxLayout(size_hint_y=1)
        with onizleme_kutu.canvas.before:
            Color(0.08, 0.09, 0.12, 1)
            self.bg_rect = Rectangle(pos=onizleme_kutu.pos, size=onizleme_kutu.size)
        onizleme_kutu.bind(
            pos=lambda inst, val: setattr(self.bg_rect, "pos", val),
            size=lambda inst, val: setattr(self.bg_rect, "size", val)
        )

        self.onizleme_img = KivyImage(allow_stretch=True, keep_ratio=True)
        onizleme_kutu.add_widget(self.onizleme_img)
        ana.add_widget(onizleme_kutu)

        zaman_bar = BoxLayout(size_hint_y=None, height="32dp", spacing=4)
        self.btn_oynat = Button(text="Oynat", size_hint_x=0.22, font_size="11sp", bold=True, background_color=(0.20, 0.50, 0.80, 1))
        self.btn_oynat.bind(on_release=self._oynat_durdur_toggle)
        self.zaman_lbl = Label(text="0.0 sn", size_hint_x=0.22, font_size="11sp", bold=True)
        self.zaman_sld = Slider(min=0.0, max=max(0.1, self.sure_sn), value=0.0, step=0.1, size_hint_x=0.56)
        self.zaman_sld.bind(value=self._onizleme_zaman_degisti)
        zaman_bar.add_widget(self.btn_oynat)
        zaman_bar.add_widget(self.zaman_lbl)
        zaman_bar.add_widget(self.zaman_sld)
        ana.add_widget(zaman_bar)

        kes_bar = BoxLayout(size_hint_y=None, height="32dp", spacing=4)
        kes_bar.add_widget(Label(text="Başla (sn):", size_hint_x=0.22, font_size="11sp"))
        self.inp_bas = TextInput(text="0.0", multiline=False, input_filter="float", size_hint_x=0.28)
        kes_bar.add_widget(Label(text="Bitir (sn):", size_hint_x=0.22, font_size="11sp"))
        self.inp_bit = TextInput(text=str(self.sure_sn), multiline=False, input_filter="float", size_hint_x=0.28)
        self.inp_bas.bind(text=lambda *a: self._zaman_siniri_guncelle(baslangic_degisti=True))
        self.inp_bit.bind(text=lambda *a: self._zaman_siniri_guncelle(baslangic_degisti=False))
        kes_bar.add_widget(self.inp_bas)
        kes_bar.add_widget(self.inp_bit)
        ana.add_widget(kes_bar)

        kirp_bar = BoxLayout(size_hint_y=None, height="30dp", spacing=3)
        kirp_bar.add_widget(Label(text="Kırp:", size_hint_x=0.14, font_size="11sp", bold=True))
        self.inp_ust = TextInput(hint_text="Üst", text="0", multiline=False, input_filter="int", size_hint_x=0.21)
        self.inp_alt = TextInput(hint_text="Alt", text="0", multiline=False, input_filter="int", size_hint_x=0.21)
        self.inp_sol = TextInput(hint_text="Sol", text="0", multiline=False, input_filter="int", size_hint_x=0.22)
        self.inp_sag = TextInput(hint_text="Sağ", text="0", multiline=False, input_filter="int", size_hint_x=0.22)

        for ti in (self.inp_ust, self.inp_alt, self.inp_sol, self.inp_sag):
            ti.bind(text=lambda *a: self._ayar_degisti())
            kirp_bar.add_widget(ti)
        ana.add_widget(kirp_bar)

        boyut_bar = BoxLayout(size_hint_y=None, height="30dp", spacing=3)
        boyut_bar.add_widget(Label(text="Boyut:", size_hint_x=0.14, font_size="10.5sp", bold=True))
        self.inp_genislik = TextInput(hint_text=f"G({self.orig_w})", text="", multiline=False, input_filter="int", size_hint_x=0.20)
        self.inp_yukseklik = TextInput(hint_text=f"Y({self.orig_h})", text="", multiline=False, input_filter="int", size_hint_x=0.20)
        self.inp_genislik.bind(text=lambda *a: self._ayar_degisti())
        self.inp_yukseklik.bind(text=lambda *a: self._ayar_degisti())

        btn_720 = Button(text="720p", size_hint_x=0.12, font_size="10sp", background_color=(0.24, 0.42, 0.58, 1))
        btn_1080 = Button(text="1080p", size_hint_x=0.13, font_size="10sp", background_color=(0.24, 0.42, 0.58, 1))
        btn_kare = Button(text="1:1", size_hint_x=0.10, font_size="10sp", background_color=(0.32, 0.38, 0.55, 1))
        btn_oto = Button(text="Oto", size_hint_x=0.11, font_size="10sp", background_color=(0.40, 0.35, 0.35, 1))

        def _hazir_boyut_ayarla(mod):
            if mod == "oto":
                self.inp_genislik.text = ""
                self.inp_yukseklik.text = ""
            elif mod == "kare":
                kenar = min(self.orig_w, self.orig_h, 1080)
                self.inp_genislik.text = str(kenar)
                self.inp_yukseklik.text = str(kenar)
            elif mod in (720, 1080):
                if self.orig_h > self.orig_w:
                    self.inp_genislik.text = str(mod)
                    self.inp_yukseklik.text = ""
                else:
                    self.inp_genislik.text = ""
                    self.inp_yukseklik.text = str(mod)
            self._ayar_degisti()

        btn_720.bind(on_release=lambda *a: _hazir_boyut_ayarla(720))
        btn_1080.bind(on_release=lambda *a: _hazir_boyut_ayarla(1080))
        btn_kare.bind(on_release=lambda *a: _hazir_boyut_ayarla("kare"))
        btn_oto.bind(on_release=lambda *a: _hazir_boyut_ayarla("oto"))

        boyut_bar.add_widget(self.inp_genislik)
        boyut_bar.add_widget(self.inp_yukseklik)
        boyut_bar.add_widget(btn_720)
        boyut_bar.add_widget(btn_1080)
        boyut_bar.add_widget(btn_kare)
        boyut_bar.add_widget(btn_oto)
        ana.add_widget(boyut_bar)

        arac_bar = BoxLayout(size_hint_y=None, height="34dp", spacing=3)
        self.btn_dondur = Button(text="Döndür: Yok", size_hint_x=0.35, font_size="10.5sp", background_color=(0.35, 0.28, 0.55, 1))
        self.inp_fps = TextInput(hint_text=f"FPS({int(round(self.fps))})", text="", multiline=False, input_filter="float", size_hint_x=0.22)
        self.btn_ekle = Button(text="+ Video Ekle", size_hint_x=0.43, font_size="10.5sp", background_color=(0.20, 0.48, 0.72, 1))

        self.btn_dondur.bind(on_release=self._dondur_degistir)
        self.inp_fps.bind(text=lambda *a: self._ayar_degisti())
        self.btn_ekle.bind(on_release=self._ek_video_sec)

        arac_bar.add_widget(self.btn_dondur)
        arac_bar.add_widget(self.inp_fps)
        arac_bar.add_widget(self.btn_ekle)
        ana.add_widget(arac_bar)

        alt = BoxLayout(size_hint_y=None, height="38dp", spacing=6)
        btn_iptal = Button(text="İptal", size_hint_x=0.32, background_color=(0.65, 0.22, 0.22, 1))
        btn_kaydet = Button(text="VİDEOYU KAYDET", size_hint_x=0.68, bold=True, background_color=(0.15, 0.65, 0.32, 1))

        btn_iptal.bind(on_release=lambda *a: self.dismiss())
        btn_kaydet.bind(on_release=self._kaydet_baslat)

        alt.add_widget(btn_iptal)
        alt.add_widget(btn_kaydet)
        ana.add_widget(alt)

        self.content = ana
        if ilk_kare is not None:
            self._kareyi_ekrana_bas(ilk_kare)
        else:
            self.bilgi_lbl.text = "HATA: Video karesi okunamadı!"

    def on_dismiss(self):
        self._oynatmayi_durdur()
        super().on_dismiss()

    def _oynatmayi_durdur(self):
        if self._oynatma_ev is not None:
            self._oynatma_ev.cancel()
            self._oynatma_ev = None
        self.btn_oynat.text = "Oynat"
        self.btn_oynat.background_color = (0.20, 0.50, 0.80, 1)

    def _oynat_durdur_toggle(self, *a):
        if self._oynatma_ev is not None:
            self._oynatmayi_durdur()
            return

        bas, bit = self._aktif_zaman_araligi()
        if self.zaman_sld.value < bas or self.zaman_sld.value >= bit:
            self.zaman_sld.value = bas

        self.btn_oynat.text = "Durdur"
        self.btn_oynat.background_color = (0.85, 0.45, 0.12, 1)
        self._oynatma_ev = Clock.schedule_interval(self._oynatma_adimi, 0.12)

    def _oynatma_adimi(self, dt):
        bas, bit = self._aktif_zaman_araligi()
        try:
            hedef_fps = float(self.inp_fps.text) if self.inp_fps.text.strip() else self.fps
            hedef_fps = max(1.0, min(60.0, hedef_fps))
        except ValueError:
            hedef_fps = self.fps

        adim = max(0.08, 1.0 / min(12.0, hedef_fps))
        yeni_zaman = round(self.zaman_sld.value + adim, 2)
        if yeni_zaman > bit:
            yeni_zaman = bas
        self.zaman_sld.value = yeni_zaman

    def _aktif_zaman_araligi(self):
        try:
            bas = max(0.0, min(self.sure_sn, float(self.inp_bas.text or 0.0)))
        except ValueError:
            bas = 0.0
        try:
            bit = max(bas + 0.1, min(self.sure_sn, float(self.inp_bit.text or self.sure_sn)))
        except ValueError:
            bit = self.sure_sn
        return bas, bit

    def _zaman_siniri_guncelle(self, baslangic_degisti=True):
        bas, bit = self._aktif_zaman_araligi()
        self.zaman_sld.min = bas
        self.zaman_sld.max = max(bas + 0.1, bit + self.ek_video_sure)
        if baslangic_degisti:
            self.zaman_sld.value = bas
        elif self.zaman_sld.value > self.zaman_sld.max:
            self.zaman_sld.value = bit
        self._ayar_degisti()

    def _ayar_degisti(self):
        if self._son_kare_ham is not None:
            bas, bit = self._aktif_zaman_araligi()
            ek_mi = bool(self.ek_video_yolu and self.zaman_sld.value > bit)
            self._kareyi_ekrana_bas(self._son_kare_ham, ek_video_mi=ek_mi)

    def _onizleme_zaman_degisti(self, inst, val):
        self.zaman_lbl.text = f"{val:.1f} sn"
        self._onizleme_guncelle()

    def _dondur_degistir(self, *a):
        self.dondur_idx = (self.dondur_idx + 1) % len(self.dondur_secenekleri)
        self.dondur_kod, yazi = self.dondur_secenekleri[self.dondur_idx]
        self.btn_dondur.text = yazi
        self._ayar_degisti()

    def _ek_video_sec(self, *a):
        self._oynatmayi_durdur()
        DosyaSeciciPopup(
            secim_modu="dosya",
            filtre=["*.mp4", "*.avi", "*.mov", "*.mkv", "*.webm"],
            on_secim=self._ek_video_secildi
        ).open()

    def _ek_video_secildi(self, yol):
        import motor
        self.ek_video_yolu = yol
        _, _, ek_sure, _, _ = motor.video_kare_ve_bilgi_getir(yol, 0.0)
        self.ek_video_sure = max(0.0, ek_sure)
        self.btn_ekle.text = f"+ {os.path.basename(yol)}"
        self.btn_ekle.background_color = (0.18, 0.62, 0.42, 1)
        self._zaman_siniri_guncelle(baslangic_degisti=False)

    def _onizleme_guncelle(self):
        import motor
        bas, bit = self._aktif_zaman_araligi()
        anlik_sn = self.zaman_sld.value

        if self.ek_video_yolu and anlik_sn > bit:
            ek_zaman = max(0.0, anlik_sn - bit)
            frame, _, _, _, _ = motor.video_kare_ve_bilgi_getir(self.ek_video_yolu, ek_zaman)
            if frame is not None:
                self._son_kare_ham = frame
                self._kareyi_ekrana_bas(frame, ek_video_mi=True)
            return

        frame, _, _, _, _ = motor.video_kare_ve_bilgi_getir(self.video_yolu, anlik_sn)
        if frame is not None:
            self._son_kare_ham = frame
            self._kareyi_ekrana_bas(frame, ek_video_mi=False)

    def _kareyi_ekrana_bas(self, frame, ek_video_mi=False):
        import motor
        if not ek_video_mi:
            h, w = frame.shape[:2]
            try:
                u = max(0, min(h - 2, int(self.inp_ust.text or 0)))
                a = max(u + 2, h - max(0, int(self.inp_alt.text or 0)))
                s = max(0, min(w - 2, int(self.inp_sol.text or 0)))
                sg = max(s + 2, w - max(0, int(self.inp_sag.text or 0)))
                frame = frame[u:a, s:sg]
            except ValueError:
                pass

            if self.dondur_kod == "1":
                frame = motor.cv2.rotate(frame, motor.cv2.ROTATE_90_COUNTERCLOCKWISE)
            elif self.dondur_kod == "2":
                frame = motor.cv2.rotate(frame, motor.cv2.ROTATE_90_CLOCKWISE)
            elif self.dondur_kod == "3":
                frame = motor.cv2.rotate(frame, motor.cv2.ROTATE_180)
            elif self.dondur_kod == "4":
                frame = motor.cv2.flip(frame, 1)
            elif self.dondur_kod == "5":
                frame = motor.cv2.flip(frame, 0)

        ham_h, ham_w = frame.shape[:2]
        try:
            yw = int(self.inp_genislik.text) if self.inp_genislik.text.strip() else 0
            yh = int(self.inp_yukseklik.text) if self.inp_yukseklik.text.strip() else 0
        except ValueError:
            yw, yh = 0, 0

        if yw > 0 and yh > 0:
            hedef_w, hedef_h = yw, yh
        elif yw > 0:
            hedef_w = yw
            hedef_h = max(2, int(round(ham_h * (yw / float(ham_w)))))
        elif yh > 0:
            hedef_h = yh
            hedef_w = max(2, int(round(ham_w * (yh / float(ham_h)))))
        else:
            hedef_w, hedef_h = ham_w, ham_h

        hedef_w = hedef_w if hedef_w % 2 == 0 else max(2, hedef_w - 1)
        hedef_h = hedef_h if hedef_h % 2 == 0 else max(2, hedef_h - 1)

        if frame.shape[1] != hedef_w or frame.shape[0] != hedef_h:
            interp = motor.cv2.INTER_AREA if hedef_w < frame.shape[1] else motor.cv2.INTER_CUBIC
            frame = motor.cv2.resize(frame, (hedef_w, hedef_h), interpolation=interp)

        bas, bit = self._aktif_zaman_araligi()
        toplam_sure = round((bit - bas) + self.ek_video_sure, 1)
        fps_bilgi = self.inp_fps.text.strip() or f"{int(round(self.fps))}"
        etiket_ek = " [Ek Video]" if ek_video_mi else ""
        self.bilgi_lbl.text = f"Çıktı: {hedef_w}x{hedef_h} | {fps_bilgi} FPS | Süre: {toplam_sure} sn{etiket_ek}"

        rgb = motor.cv2.cvtColor(frame, motor.cv2.COLOR_BGR2RGB)
        rgb = motor.cv2.flip(rgb, 0)
        ih, iw = rgb.shape[:2]
        tex = Texture.create(size=(iw, ih), colorfmt="rgb")
        tex.blit_buffer(rgb.tobytes(), colorfmt="rgb", bufferfmt="ubyte")
        self.onizleme_img.texture = tex

    def _kaydet_baslat(self, *a):
        self._oynatmayi_durdur()
        import threading
        import motor
        try:
            bas = float(self.inp_bas.text or 0.0)
            bit = float(self.inp_bit.text or self.sure_sn)
            u = int(self.inp_ust.text or 0)
            alt = int(self.inp_alt.text or 0)
            sol = int(self.inp_sol.text or 0)
            sag = int(self.inp_sag.text or 0)
            hedef_w = int(self.inp_genislik.text) if self.inp_genislik.text.strip() else 0
            hedef_h = int(self.inp_yukseklik.text) if self.inp_yukseklik.text.strip() else 0
            hedef_fps = float(self.inp_fps.text) if self.inp_fps.text.strip() else 0.0
        except ValueError:
            self.bilgi_lbl.text = "HATA: Geçersiz sayısal değer!"
            return

        ad, _ = os.path.splitext(os.path.basename(self.video_yolu))
        cikis_yolu = os.path.join(os.path.dirname(self.video_yolu), f"{ad}_duzenlenmis.mp4")
        self.dismiss()

        def _islem():
            motor.video_duzenle_islem(
                self.video_yolu, cikis_yolu,
                baslangic_sn=bas, bitis_sn=bit,
                kirp_ust=u, kirp_alt=alt, kirp_sol=sol, kirp_sag=sag,
                dondur_secenek=self.dondur_kod,
                ek_video_yolu=self.ek_video_yolu,
                yeni_genislik=hedef_w,
                yeni_yukseklik=hedef_h,
                yeni_fps=hedef_fps,
                log_cb=self.log_cb
            )

        if self.arka_plan_cb:
            self.arka_plan_cb(_islem)
        else:
            threading.Thread(target=_islem, daemon=True).start()
