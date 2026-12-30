import os
import re
import math
from PIL import Image as PILImage, ImageOps, ImageDraw, ImageFont
from kivy.app import App
from kivy.utils import platform
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle, Line, PushMatrix, PopMatrix, Rotate
from kivy.graphics.texture import Texture
from kivy.uix.widget import Widget
from kivy.uix.popup import Popup
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.stencilview import StencilView
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput
from kivy.uix.image import Image as KivyImage

BASLANGIC_DIZINI = "/storage/emulated/0/" if platform == "android" else os.getcwd()


def rgb_to_hex(rgb):
    r, g, b = rgb[:3]
    return f"#{r:02X}{g:02X}{b:02X}"


def android_izinlerini_iste():
    if platform != "android":
        return
    try:
        from jnius import autoclass
        Build_VERSION = autoclass("android.os.Build$VERSION")
        sdk = Build_VERSION.SDK_INT
        try:
            from android.permissions import request_permissions, Permission
            if sdk >= 33:
                request_permissions(["android.permission.READ_MEDIA_IMAGES"])
            else:
                request_permissions([Permission.READ_EXTERNAL_STORAGE, Permission.WRITE_EXTERNAL_STORAGE])
        except Exception:
            pass

        if sdk >= 30:
            Environment = autoclass("android.os.Environment")
            if not Environment.isExternalStorageManager():
                Intent = autoclass("android.content.Intent")
                Settings = autoclass("android.provider.Settings")
                Uri = autoclass("android.net.Uri")
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                activity = PythonActivity.mActivity
                if activity:
                    uri = Uri.parse(f"package:{activity.getPackageName()}")
                    try:
                        activity.startActivity(Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, uri))
                    except Exception:
                        activity.startActivity(Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION))
    except Exception:
        pass


class DosyaSeciciPopup(Popup):
    def __init__(self, secim_modu="klasor", filtre=None, on_secim=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Klasör Seçin" if secim_modu == "klasor" else "Resim Seçin"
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
        btn_sec = Button(text="SEÇİMİ ONAYLA", background_color=(0.2, 0.65, 0.3, 1), bold=True)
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

        norm_mevcut = os.path.normpath(self.mevcut_yol)
        norm_baslangic = os.path.normpath(BASLANGIC_DIZINI)
        ust_yol = os.path.dirname(norm_mevcut)

        if norm_mevcut != norm_baslangic and ust_yol and ust_yol != norm_mevcut and len(norm_mevcut) > len(norm_baslangic):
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
        if self.secim_modu == "dosya":
            for f in sorted(icerik, key=str.lower):
                tam = os.path.join(self.mevcut_yol, f)
                if os.path.isfile(tam) and (not self.filtre or f.lower().endswith(self.filtre)):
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
        self.secili_dosya = yol
        for b in self.dosya_butonlari:
            b.background_color = (0.15, 0.55, 0.30, 1) if b == secilen_btn else b.orig_color

    def _onayla(self, *args):
        if self.secim_modu == "klasor":
            if self.on_secim:
                self.on_secim(self.mevcut_yol)
            self.dismiss()
        elif self.secili_dosya and os.path.isfile(self.secili_dosya):
            if self.on_secim:
                self.on_secim(self.secili_dosya)
            self.dismiss()


class DokunmatikResimDamlalik(KivyImage):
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
    def __init__(self, mevcut_rgba=(255, 0, 0, 255), on_renk_secildi=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Renk & Saydamlık (RGBA) Paleti"
        self.size_hint = (0.96, 0.94)
        self.on_renk_secildi = on_renk_secildi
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


class BoyamaTuvali(Widget):
    """Şeffaf PNG üzerinde çizim, simetri (ayna), metin ekleme ve kes/kopyala/yapıştır tuvali."""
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

        # Yüzen yapıştırma katmanı değişkenleri
        self.yapistir_aktif = False
        self.yapistir_tex = None
        self.yapistir_pos = [0.0, 0.0]  # Resim koordinatında merkez (cx, cy)
        self.yapistir_aci = 0.0          # Derece cinsinden açı
        self.yapistir_olcek = 1.0        # Ölçek çarpanı
        self._yapistir_islem = None      # "tasi" veya "dondur"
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
        r, g, b, a = self.pil_img.getpixel(pt)
        if a > 0:
            self.aktif_renk = (r, g, b, a)
            if self.renk_degisti_cb:
                self.renk_degisti_cb(self.aktif_renk)

    def _katmanli_ciz(self, cizim_fn):
        """Yarı saydam (Alpha < 255) çizimlerde renk birikmesini ve kararmayı önler."""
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

    def _kova_doldur(self, pt):
        if self.pil_img is None:
            return
        self._gecmise_ekle()
        ImageDraw.floodfill(self.pil_img, pt, self.aktif_renk, thresh=25)
        if self.simetri_modu != "yok":
            ImageDraw.floodfill(self.pil_img, self._ayna_noktasi(pt), self.aktif_renk, thresh=25)
        self._doku_guncelle()

    def _yildiz_parcalari_uret(self, merkez, bitis, kenar):
        """5 köşeli yıldızı tam kapalı 10 köşeli yıldız; 6 ve 8 köşeliyi ise kesişen üçgen/kare olarak üretir."""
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
            # Davut Yıldızı: İki eşkenar üçgen
            return [[koseler[0], koseler[2], koseler[4]], [koseler[1], koseler[3], koseler[5]]]

        elif n == 8:
            koseler = [
                (
                    int(round(cx + r * math.cos(bas_aci + (2.0 * math.pi * i / 8)))),
                    int(round(cy + r * math.sin(bas_aci + (2.0 * math.pi * i / 8))))
                )
                for i in range(8)
            ]
            # Türk / Selçuklu Yıldızı: İki kare
            return [[koseler[0], koseler[2], koseler[4], koseler[6]], [koseler[1], koseler[3], koseler[5], koseler[7]]]

        else:
            # 5 köşeli yıldız (ve diğerleri): Altın oran iç yarıçaplı tek kapalı dış çevre (hem dolu hem boş tam çalışır)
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
        """Çokgenin dış sınırını koruyarak kenar kalınlığını içe doğru pürüzsüz çizer."""
        if self.sekil_dolu or kalinlik <= 1:
            if self.sekil_dolu:
                cizim.polygon(pts, fill=self.aktif_renk, outline=self.aktif_renk)
            else:
                cizim.polygon(pts, outline=self.aktif_renk)
            return

        # 1. Dış sınırı keskin maske olarak oluştur
        dis_maske = PILImage.new("L", (self.resim_w, self.resim_h), 0)
        ImageDraw.Draw(dis_maske).polygon(pts, fill=255)

        # 2. Kenar çizgilerini kalınlığın 2 katı genişlikte çizip dış maskeyle kırp (kare bozulmasını önler)
        kenar_maske = PILImage.new("L", (self.resim_w, self.resim_h), 0)
        k_cizim = ImageDraw.Draw(kenar_maske)
        kapali = pts + [pts[0]]
        k_cizim.line(kapali, fill=255, width=kalinlik * 2, joint="curve")
        for px, py in pts:
            r_k = max(1, kalinlik - 1)
            k_cizim.ellipse([px - r_k, py - r_k, px + r_k, py + r_k], fill=255)

        from PIL import ImageChops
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
                        # Yıldız: Her alt poligonu (üçgen, kare veya pentagram) ayrı çiz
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

        # Zaten aktif bir yüzen parça varsa tuvale basıp sabitle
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
        """Yüzen yapıştırma parçasını belirtilen piksel miktarı kadar hassas kaydırır."""
        if not self.yapistir_aktif:
            return False
        self.yapistir_pos[0] += dx
        self.yapistir_pos[1] += dy
        self._ciz()
        if self.durum_cb:
            self.durum_cb(f"Parça Konumu: X={int(round(self.yapistir_pos[0]))}, Y={int(round(self.yapistir_pos[1]))}")
        return True

    def _yapistir_tutamac_ekran_pos(self):
        """Döndürme/ölçekleme tutamacının (sağ üst köşe) ekran koordinatını hesaplar."""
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
                # 1. Yeşil döndürme tutamacı yakalandı mı? (28px dokunma toleransı)
                if math.hypot(touch.x - tx, touch.y - ty) <= 28:
                    self._yapistir_islem = "dondur"
                    return True

                # 2. Parça gövdesine mi dokunuldu?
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

                # 3. Parça dışına dokunulduysa tuvale sabitle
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
                    self.durum_cb(f"Çokgen Köşe: {len(self.cokgen_noktalar)} (Ç.Bitir'e basın)")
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

                # Sağ üst köşe yeşil döndürme/ölçekleme tutamacı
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


class SeffafCizimApp(App):
    def build(self):
        self.title = "Şeffaf Çizim Stüdyosu"
        Window.bind(on_keyboard=self._geri_tusu_yakala)
        Window.bind(size=self._ekran_boyutu_degisti)
        Clock.schedule_once(lambda dt: android_izinlerini_iste(), 0.4)

        self.kaynak_klasor = BASLANGIC_DIZINI
        self.dosyalar = []
        self.indeks = 0
        self._son_yatay_durum = None

        self.kok_kutu = BoxLayout(orientation="vertical", spacing=3, padding=4)
        self._bilesenleri_olustur()

        self.tuval.resim_yukle(PILImage.new("RGBA", (512, 512), (0, 0, 0, 0)))
        self._mod_sec("firca")
        self._yerlesimi_guncelle(zorla=True)
        return self.kok_kutu

    def _bilesenleri_olustur(self):
        self.ust_lbl = Label(text=" Yeni Tuval 512x512", font_size="12sp", bold=True, halign="left", valign="middle")
        self.ust_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 6, None)))

        # 4 Ana Kategori Açılır Menü Butonu
        self.btn_menu_dosya = Button(text="Dosya", font_size="12sp", bold=True, background_color=(0.22, 0.42, 0.65, 1))
        self.btn_menu_cizim = Button(text="Çizim", font_size="12sp", bold=True, background_color=(0.80, 0.42, 0.15, 1))
        self.btn_menu_sekil = Button(text="Şekiller", font_size="12sp", bold=True, background_color=(0.45, 0.35, 0.72, 1))
        self.btn_menu_duzen = Button(text="Düzen", font_size="12sp", bold=True, background_color=(0.20, 0.55, 0.45, 1))

        self.btn_menu_dosya.bind(on_release=self._menu_dosya_ac)
        self.btn_menu_cizim.bind(on_release=self._menu_cizim_ac)
        self.btn_menu_sekil.bind(on_release=self._menu_sekil_ac)
        self.btn_menu_duzen.bind(on_release=self._menu_duzen_ac)

        # Sabit Hızlı Erişim: Palet ve Geri Al
        self.renk_onizleme = Button(
            text="Palet", font_size="10sp", bold=True,
            background_normal="", background_color=(1, 0, 0, 1)
        )
        self.btn_geri = Button(text="Geri Al", font_size="10sp", bold=True, background_color=(0.55, 0.25, 0.30, 1))
        self.renk_onizleme.bind(on_release=self._palet_ac)
        self.btn_geri.bind(on_release=lambda *a: self.tuval.geri_al())

        # Bağlamsal Alt Seçenek Bileşenleri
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
        # === SABİT ALT ÇUBUK BİLEŞENLERİ (Her modda görünür) ===
        self._onceki_arac_modu = "firca"
        self.btn_zoom_eksi = Button(text="Zoom -", font_size="10.5sp", bold=True, background_color=(0.24, 0.30, 0.38, 1))
        self.btn_zoom_sifirla = Button(text="1.0x", font_size="10.5sp", bold=True, background_color=(0.28, 0.35, 0.45, 1))
        self.btn_zoom_arti = Button(text="Zoom +", font_size="10.5sp", bold=True, background_color=(0.24, 0.30, 0.38, 1))
        self.btn_alt_kaydir = Button(text="Kaydır", font_size="10.5sp", bold=True, background_color=(0.30, 0.36, 0.46, 1))
        self.btn_alt_kaydet = Button(text="KAYDET", font_size="10.5sp", bold=True, background_color=(0.15, 0.65, 0.30, 1))

        self.btn_zoom_eksi.bind(on_release=lambda *a: self._zoom_adim(-0.25))
        self.btn_zoom_sifirla.bind(on_release=lambda *a: self._zoom_sifirla())
        self.btn_zoom_arti.bind(on_release=lambda *a: self._zoom_adim(0.25))
        self.btn_alt_kaydir.bind(on_release=self._kaydir_toggle)
        self.btn_alt_kaydet.bind(on_release=self._kaydet)

    def _acilir_menu_goster(self, baslik, ogeler, x_hiza=None):
        from kivy.metrics import dp
        yatay_mi = Window.width > Window.height

        satir_dp = 38 if yatay_mi else 36
        bosluk_dp = 5
        ust_baslik_dp = 36
        toplam_px = dp(ust_baslik_dp + len(ogeler) * (satir_dp + bosluk_dp) + 12)
        yukseklik_oran = min(0.92, toplam_px / max(1.0, float(Window.height)))

        pop = Popup(
            title=baslik,
            size_hint=(0.27 if yatay_mi else 0.46, yukseklik_oran),
            pos_hint={"x": 0.14, "top": 0.98} if yatay_mi else {"x": x_hiza if x_hiza is not None else 0.01, "top": 0.945},
            auto_dismiss=True,
            background="",
            background_color=(0.08, 0.14, 0.24, 0.86),
            separator_color=(0.25, 0.65, 0.95, 0.9),
            overlay_color=(0, 0, 0, 0.08),
            title_size="11sp"
        )

        kutu = BoxLayout(orientation="vertical", padding=dp(5), spacing=dp(bosluk_dp))
        for oge in ogeler:
            yazi, fn, renk = oge[0], oge[1], oge[2]
            kapat = oge[3] if len(oge) > 3 else True

            buton_renk = (renk[0], renk[1], renk[2], 0.90)
            btn = Button(
                text=yazi,
                font_size="11sp",
                bold=True,
                size_hint_y=None,
                height=dp(satir_dp),
                background_color=buton_renk
            )

            def _tikla(inst, f=fn, k=kapat):
                if k:
                    pop.dismiss()
                f()
                if not k:
                    pop.title = self.ust_lbl.text

            btn.bind(on_release=_tikla)
            kutu.add_widget(btn)
        pop.content = kutu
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
                w.height = "32dp"
            else:
                w.size_hint = (oran, 1)
            self.baglamsal_bar.add_widget(w)

    def _ekran_boyutu_degisti(self, *args):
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
            self.btn_alt_kaydir, self.btn_alt_kaydet
        ):
            if w.parent:
                w.parent.remove_widget(w)
            w.size_hint = (1, 1)

        self.kok_kutu.clear_widgets()

        if yatay_mi:
            self.kok_kutu.orientation = "horizontal"
            self.kok_kutu.spacing = 3
            self.kok_kutu.padding = 3

            sol_panel = BoxLayout(orientation="vertical", size_hint_x=None, width="96dp", spacing=3)
            for b in (
                self.btn_menu_dosya, self.btn_menu_cizim,
                self.btn_menu_sekil, self.btn_menu_duzen,
                self.renk_onizleme, self.btn_geri,
                self.btn_alt_kaydir, self.btn_alt_kaydet
            ):
                b.font_size = "10sp"
                sol_panel.add_widget(b)
            self.kok_kutu.add_widget(sol_panel)

            orta_kutu = BoxLayout(orientation="vertical", spacing=2)
            self.ust_lbl.size_hint_y = None
            self.ust_lbl.height = "20dp"
            self.ust_lbl.font_size = "10sp"
            orta_kutu.add_widget(self.ust_lbl)
            orta_kutu.add_widget(self.cerceve)
            self.kok_kutu.add_widget(orta_kutu)

            self.baglamsal_bar.orientation = "vertical"
            self.baglamsal_bar.size_hint_x = None
            self.baglamsal_bar.width = "112dp"
            self.kok_kutu.add_widget(self.baglamsal_bar)
        else:
            self.kok_kutu.orientation = "vertical"
            self.kok_kutu.spacing = 3
            self.kok_kutu.padding = 4

            # 1. Üst Menü Çubuğu
            menu_bar = BoxLayout(size_hint_y=None, height="36dp", spacing=3)
            for b in (self.btn_menu_dosya, self.btn_menu_cizim, self.btn_menu_sekil, self.btn_menu_duzen):
                b.font_size = "10.5sp"
                menu_bar.add_widget(b)
            self.kok_kutu.add_widget(menu_bar)

            # 2. Durum & Palet & Geri Al Çubuğu
            durum_bar = BoxLayout(size_hint_y=None, height="30dp", spacing=4)
            self.ust_lbl.size_hint_x = 0.54
            self.ust_lbl.font_size = "10.5sp"
            self.renk_onizleme.size_hint_x = 0.25
            self.btn_geri.size_hint_x = 0.21
            durum_bar.add_widget(self.ust_lbl)
            durum_bar.add_widget(self.renk_onizleme)
            durum_bar.add_widget(self.btn_geri)
            self.kok_kutu.add_widget(durum_bar)

            # 3. Bağlamsal Seçenek Çubuğu
            self.baglamsal_bar.orientation = "horizontal"
            self.baglamsal_bar.size_hint_y = None
            self.baglamsal_bar.height = "34dp"
            self.kok_kutu.add_widget(self.baglamsal_bar)

            # 4. Orta Tuval Alanı
            self.kok_kutu.add_widget(self.cerceve)

            # 5. Sabit Alt Kontrol Çubuğu (Zoom -, 1.0x, Zoom +, Kaydır, Kaydet)
            alt_bar = BoxLayout(size_hint_y=None, height="38dp", spacing=3)
            self.btn_zoom_eksi.size_hint_x = 0.17
            self.btn_zoom_sifirla.size_hint_x = 0.16
            self.btn_zoom_arti.size_hint_x = 0.17
            self.btn_alt_kaydir.size_hint_x = 0.22
            self.btn_alt_kaydet.size_hint_x = 0.28
            alt_bar.add_widget(self.btn_zoom_eksi)
            alt_bar.add_widget(self.btn_zoom_sifirla)
            alt_bar.add_widget(self.btn_zoom_arti)
            alt_bar.add_widget(self.btn_alt_kaydir)
            alt_bar.add_widget(self.btn_alt_kaydet)
            self.kok_kutu.add_widget(alt_bar)

        self._baglamsal_secenekleri_guncelle()
        Clock.schedule_once(lambda dt: self.tuval._ciz(), 0.05)

    def _geri_tusu_yakala(self, window, key, *args):
        if key == 27:
            for widget in Window.children:
                if isinstance(widget, Popup):
                    widget.dismiss()
                    return True
        return False

    def _klasor_sec_ac(self, *args):
        DosyaSeciciPopup(secim_modu="klasor", on_secim=self._klasor_yukle).open()

    def _klasor_yukle(self, yol):
        self.kaynak_klasor = yol
        uzantilar = ('.png', '.webp', '.jpg', '.jpeg')
        try:
            ham = os.listdir(yol)
        except Exception:
            ham = []
        dosyalar = [f for f in ham if f.lower().endswith(uzantilar)]
        dosyalar.sort(key=lambda m: [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', m)])
        self.dosyalar = dosyalar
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

        uzantilar = ('.png', '.webp', '.jpg', '.jpeg')
        try:
            ham = os.listdir(klasor)
        except Exception:
            ham = [secilen_ad]

        dosyalar = [f for f in ham if f.lower().endswith(uzantilar)]
        dosyalar.sort(key=lambda m: [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', m)])

        self.dosyalar = dosyalar if dosyalar else [secilen_ad]
        self.indeks = self.dosyalar.index(secilen_ad) if secilen_ad in self.dosyalar else 0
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
        pop = Popup(title="Yeni Boş Şeffaf Tuval", size_hint=(0.75, 0.55))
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
        pop = Popup(title="Çokgen & Yıldız Seç", size_hint=(0.82, 0.66))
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
        self.tuval.aktif_renk = rgba
        self._renk_guncelle(rgba)

    def _renk_guncelle(self, rgba):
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
            "firca": ("Çizim: Fırça", "cizim"),
            "kalem": ("Çizim: Kalem", "cizim"),
            "silgi": ("Çizim: Silgi", "cizim"),
            "kova": ("Çizim: Kova", "cizim"),
            "damlalik": ("Çizim: Damlalık", "cizim"),
            "yazi": ("Çizim: Yazı", "cizim"),
            "daire": ("Şekil: Daire", "sekil"),
            "duzgun": ("Şekil: Çokgen", "sekil"),
            "cokgen": ("Şekil: Serbest", "sekil"),
            "sec": ("Düzen: Seç", "duzen"),
            "kaydir": ("Düzen: Kaydır", "duzen"),
        }
        self.btn_menu_cizim.text = "Çizim"
        self.btn_menu_sekil.text = "Şekiller"
        self.btn_menu_duzen.text = "Düzen"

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
        etiket = "Kalınlık" if self.tuval.mod in ("daire", "duzgun", "cokgen") else "Boyut"
        self.firca_lbl.text = f"{etiket}: {cap}"

    def _zoom_degistir(self, inst, val):
        z = round(float(val), 2)
        self.tuval.zoom_ayarla(z)
        self.zoom_lbl.text = f"Zoom: {z:.1f}x"
        self.btn_zoom_sifirla.text = f"Zoom: {z:.1f}x" if Window.width > Window.height else f"{z:.1f}x"

    def _zoom_adim(self, fark):
        yeni = max(1.0, min(5.0, round(self.tuval.zoom + fark, 2)))
        self.zoom_sld.value = yeni
        self._zoom_degistir(None, yeni)

    def _zoom_sifirla(self):
        self.tuval.pan_x = 0.0
        self.tuval.pan_y = 0.0
        self.zoom_sld.value = 1.0
        self._zoom_degistir(None, 1.0)

if __name__ == "__main__":
    SeffafCizimApp().run()
