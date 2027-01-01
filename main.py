import os
import threading
import numpy as np
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle, Rectangle
from kivy.graphics.texture import Texture
from kivy.uix.image import Image as KivyImage
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.uix.popup import Popup

import motor
from araclar import (
    android_izinlerini_iste, ekrani_acik_tut, DosyaSeciciPopup, RenkSeciciPopup,
    CokluBolgeSeciciPopup, ManuelHizalamaPopup, SeffafSilgiPopup, SeffafBoyamaPopup,
    AkilliIsaretlemePopup, VideoDuzenlePopup
)

def guvenli_int(deger, varsayilan=0):
    try:
        return int(str(deger).strip())
    except (ValueError, TypeError):
        return varsayilan

def guvenli_float(deger, varsayilan=1.0):
    try:
        return float(str(deger).replace(",", ".").strip())
    except (ValueError, TypeError):
        return varsayilan

def sigan_etiket(metin, oran=0.45, hiza="left", kalin=False):
    """Ekran dışına taşmayan, otomatik alt satıra geçen etiket üretir."""
    lbl = Label(text=metin, size_hint_x=oran, halign=hiza, valign="middle", bold=kalin)
    lbl.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 6, None)))
    return lbl

class CiktiOnizlemePopup(Popup):
    """Klasördeki tüm kareler veya tek dosya üzerinde ofsetli ok+çember ve 4x zoom ile tamir yapar."""
    def __init__(self, klasor_yolu, canli_isleyici=None, cikti_klasoru=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Çıktı Önizleme & Hassas Zoom Tamir"
        self.size_hint = (0.98, 0.94)
        self.klasor_yolu = klasor_yolu
        self.canli_isleyici = canli_isleyici
        self.cikti_klasoru = cikti_klasoru

        uzantilar = motor.DESTEKLENEN_RESIMLER if canli_isleyici else (".png",)
        if os.path.isfile(klasor_yolu):
            self.dosyalar = [klasor_yolu]
        elif os.path.exists(klasor_yolu):
            self.dosyalar = sorted(
                [os.path.join(klasor_yolu, f) for f in os.listdir(klasor_yolu) if f.lower().endswith(uzantilar)],
                key=lambda m: [int(c) if c.isdigit() else c.lower() for c in __import__("re").split(r"(\d+)", os.path.basename(m))]
            )
        else:
            self.dosyalar = []

        self.indeks = 0
        self.firca_modu = "tamir"
        self.firca_yaricap = 14
        self.parmak_ofset_y = 75
        self.orijinal_bgra = None
        self.aktif_bgra = None
        self.aktif_kayit_yolu = None
        self.gecmis = []
        self.zemin_modlari = ["Dama", "Siyah", "Beyaz", "Yeşil"]
        self.zemin_indeks = 0

        from kivy.uix.floatlayout import FloatLayout
        from kivy.graphics import Line

        ana = BoxLayout(orientation="vertical", spacing=5, padding=6)
        self.bilgi_lbl = Label(text="", size_hint_y=None, height="24dp", bold=True, font_size="12sp")
        ana.add_widget(self.bilgi_lbl)

        self.onizleme_alani = FloatLayout(size_hint_y=1)
        with self.onizleme_alani.canvas.before:
            self.zemin_renk = Color(1, 1, 1, 1)
            self.dama_rect = Rectangle(pos=self.onizleme_alani.pos, size=self.onizleme_alani.size)
        self.onizleme_alani.bind(pos=self._zemin_guncelle, size=self._zemin_guncelle)

        self.img_widget = KivyImage(
            allow_stretch=True, keep_ratio=True,
            size_hint=(1, 1), pos_hint={"x": 0, "y": 0}
        )
        self.img_widget.bind(
            on_touch_down=self._dokunma_basladi,
            on_touch_move=self._dokunma_suruklendi,
            on_touch_up=self._dokunma_bitti
        )
        self.onizleme_alani.add_widget(self.img_widget)

        with self.img_widget.canvas.after:
            self.imlec_renk = Color(0.2, 1.0, 0.4, 0.0)
            self.hedef_cember = Line(circle=(0, 0, self.firca_yaricap), width=2.0)
            self.ok_govde = Line(points=[0, 0, 0, 0], width=2.2)
            self.ok_uc1 = Line(points=[0, 0, 0, 0], width=2.2)
            self.ok_uc2 = Line(points=[0, 0, 0, 0], width=2.2)

        self.buyutec_kutusu = BoxLayout(
            size_hint=(None, None), size=("136dp", "136dp"),
            pos_hint={"right": 0.98, "top": 0.98}, opacity=0.0
        )
        with self.buyutec_kutusu.canvas.before:
            Color(0.12, 0.14, 0.18, 1)
            self.buyutec_bg = Rectangle(pos=self.buyutec_kutusu.pos, size=self.buyutec_kutusu.size)
        with self.buyutec_kutusu.canvas.after:
            Color(0.2, 0.9, 0.5, 1)
            self.buyutec_cerceve = Line(rectangle=(0, 0, 136, 136), width=2.0)

        self.buyutec_img = KivyImage(allow_stretch=True, keep_ratio=True)
        self.buyutec_kutusu.add_widget(self.buyutec_img)
        self.buyutec_kutusu.bind(pos=self._buyutec_cerceve_guncelle, size=self._buyutec_cerceve_guncelle)
        self.onizleme_alani.add_widget(self.buyutec_kutusu)
        ana.add_widget(self.onizleme_alani)

        arac_cubugu1 = BoxLayout(size_hint_y=None, height="38dp", spacing=4)
        self.btn_tamir = Button(text="Tamir", background_color=(0.15, 0.65, 0.35, 1), bold=True, font_size="12sp", size_hint_x=0.28)
        self.btn_sil = Button(text="Sil", background_color=(0.35, 0.35, 0.40, 1), font_size="12sp", size_hint_x=0.22)
        btn_kucult = Button(text="-", background_color=(0.28, 0.42, 0.58, 1), bold=True, size_hint_x=0.14)
        self.lbl_boyut = Label(text=f"{self.firca_yaricap}px", size_hint_x=0.22, font_size="12sp", bold=True)
        btn_buyut = Button(text="+", background_color=(0.28, 0.42, 0.58, 1), bold=True, size_hint_x=0.14)

        self.btn_tamir.bind(on_release=lambda *a: self._mod_sec("tamir"))
        self.btn_sil.bind(on_release=lambda *a: self._mod_sec("sil"))
        btn_kucult.bind(on_release=lambda *a: self._firca_boy_ayarla(-4))
        btn_buyut.bind(on_release=lambda *a: self._firca_boy_ayarla(4))

        arac_cubugu1.add_widget(self.btn_tamir)
        arac_cubugu1.add_widget(self.btn_sil)
        arac_cubugu1.add_widget(btn_kucult)
        arac_cubugu1.add_widget(self.lbl_boyut)
        arac_cubugu1.add_widget(btn_buyut)
        ana.add_widget(arac_cubugu1)

        arac_cubugu2 = BoxLayout(size_hint_y=None, height="38dp", spacing=4)
        self.btn_geri_al = Button(text="Geri Al (0)", background_color=(0.45, 0.35, 0.60, 1), font_size="12sp")
        self.btn_zemin = Button(text="Zemin: Dama", background_color=(0.25, 0.45, 0.50, 1), font_size="12sp")
        btn_kaydet = Button(text="Kaydet", background_color=(0.80, 0.48, 0.12, 1), bold=True, font_size="12sp")

        self.btn_geri_al.bind(on_release=self._geri_al)
        self.btn_zemin.bind(on_release=self._zemin_degistir)
        btn_kaydet.bind(on_release=self._tamiri_kaydet)

        arac_cubugu2.add_widget(self.btn_geri_al)
        arac_cubugu2.add_widget(self.btn_zemin)
        arac_cubugu2.add_widget(btn_kaydet)
        ana.add_widget(arac_cubugu2)

        alt = BoxLayout(size_hint_y=None, height="40dp", spacing=4)
        btn_geri10 = Button(text="<< 10", background_color=(0.20, 0.32, 0.52, 1))
        btn_geri = Button(text="< Önceki", background_color=(0.25, 0.40, 0.65, 1))
        btn_ileri = Button(text="Sonraki >", background_color=(0.25, 0.40, 0.65, 1))
        btn_ileri10 = Button(text="10 >>", background_color=(0.20, 0.32, 0.52, 1))
        btn_kapat = Button(text="Kapat", background_color=(0.75, 0.25, 0.25, 1), bold=True)

        btn_geri10.bind(on_release=lambda *a: self._degistir(-10))
        btn_geri.bind(on_release=lambda *a: self._degistir(-1))
        btn_ileri.bind(on_release=lambda *a: self._degistir(1))
        btn_ileri10.bind(on_release=lambda *a: self._degistir(10))
        btn_kapat.bind(on_release=lambda *a: self.dismiss())

        alt.add_widget(btn_geri10)
        alt.add_widget(btn_geri)
        alt.add_widget(btn_ileri)
        alt.add_widget(btn_ileri10)
        alt.add_widget(btn_kapat)
        ana.add_widget(alt)

        self.content = ana
        self._goster()
    def _buyutec_cerceve_guncelle(self, inst, val):
        self.buyutec_bg.pos = inst.pos
        self.buyutec_bg.size = inst.size
        self.buyutec_cerceve.rectangle = (inst.x, inst.y, inst.width, inst.height)

    def _mod_sec(self, mod):
        self.firca_modu = mod
        self.btn_tamir.background_color = (0.15, 0.65, 0.35, 1) if mod == "tamir" else (0.35, 0.35, 0.40, 1)
        self.btn_sil.background_color = (0.75, 0.30, 0.30, 1) if mod == "sil" else (0.35, 0.35, 0.40, 1)

    def _firca_boy_ayarla(self, fark):
        self.firca_yaricap = max(4, min(60, self.firca_yaricap + fark))
        self.lbl_boyut.text = f"{self.firca_yaricap}px"

    def _imlec_ciz(self, parmak_x, parmak_y, gorunur=True):
        if not gorunur:
            self.imlec_renk.a = 0.0
            return None

        hx = parmak_x
        hy = parmak_y + self.parmak_ofset_y
        r = self.firca_yaricap

        if self.firca_modu == "tamir":
            self.imlec_renk.rgba = (0.2, 1.0, 0.4, 0.95)
        else:
            self.imlec_renk.rgba = (1.0, 0.25, 0.25, 0.95)

        self.hedef_cember.circle = (hx, hy, r)

        ok_bas_y = parmak_y + 12
        ok_bit_y = hy - r - 2
        if ok_bit_y > ok_bas_y:
            self.ok_govde.points = [hx, ok_bas_y, hx, ok_bit_y]
            self.ok_uc1.points = [hx - 7, ok_bit_y - 9, hx, ok_bit_y]
            self.ok_uc2.points = [hx + 7, ok_bit_y - 9, hx, ok_bit_y]
        else:
            self.ok_govde.points = [0, 0, 0, 0]
            self.ok_uc1.points = [0, 0, 0, 0]
            self.ok_uc2.points = [0, 0, 0, 0]

        return (hx, hy)

    def _zemin_degistir(self, *a):
        self.zemin_indeks = (self.zemin_indeks + 1) % len(self.zemin_modlari)
        mod = self.zemin_modlari[self.zemin_indeks]
        self.btn_zemin.text = f"Zemin: {mod}"
        self._zemin_guncelle(self.onizleme_alani, None)

    def _zemin_guncelle(self, inst, val):
        self.dama_rect.pos = inst.pos
        self.dama_rect.size = inst.size
        mod = self.zemin_modlari[self.zemin_indeks]

        if mod == "Dama":
            self.zemin_renk.rgba = (1, 1, 1, 1)
            try:
                yy, xx = np.indices((64, 64))
                desen = ((xx // 8) + (yy // 8)) % 2
                doku_arr = np.where(desen[:, :, None] == 0, 210, 155).astype(np.uint8)
                doku_rgb = np.repeat(doku_arr, 3, axis=2)

                tex = Texture.create(size=(64, 64), colorfmt="rgb")
                tex.wrap = "repeat"
                tex.blit_buffer(doku_rgb.tobytes(), colorfmt="rgb", bufferfmt="ubyte")
                self.dama_rect.texture = tex
                self.dama_rect.tex_coords = (0, 0, max(1, inst.width / 64.0), 0, max(1, inst.width / 64.0), max(1, inst.height / 64.0), 0, max(1, inst.height / 64.0))
            except Exception:
                pass
        else:
            self.dama_rect.texture = None
            if mod == "Siyah":
                self.zemin_renk.rgba = (0.04, 0.04, 0.05, 1)
            elif mod == "Beyaz":
                self.zemin_renk.rgba = (0.96, 0.96, 0.96, 1)
            else:
                self.zemin_renk.rgba = (0.05, 0.85, 0.15, 1)

    def _geri_al(self, *a):
        if not self.gecmis:
            return
        self.aktif_bgra = self.gecmis.pop()
        self.btn_geri_al.text = f"Geri Al ({len(self.gecmis)})"
        self._dokuyu_ekrana_bas()

    def _degistir(self, adim):
        if not self.dosyalar:
            return
        self.indeks = (self.indeks + adim) % len(self.dosyalar)
        self._goster()

    def _goster(self):
        self.gecmis.clear()
        self.btn_geri_al.text = "Geri Al (0)"
        if not self.dosyalar:
            self.bilgi_lbl.text = "Gösterilecek görsel bulunamadı."
            return
        yol = self.dosyalar[self.indeks]
        ad = os.path.basename(yol)
        self.bilgi_lbl.text = f"[{self.indeks + 1}/{len(self.dosyalar)}] {ad}"

        ham = motor.cv2_oku_guvenli(yol, motor.cv2.IMREAD_UNCHANGED)
        if ham is not None:
            if ham.ndim == 2:
                ham = motor.cv2.cvtColor(ham, motor.cv2.COLOR_GRAY2BGRA)
            elif ham.shape[2] == 3:
                ham = motor.cv2.cvtColor(ham, motor.cv2.COLOR_BGR2BGRA)
            self.orijinal_bgra = ham

        gosterilecek_yol = self.canli_isleyici(yol) if self.canli_isleyici else yol
        self.aktif_kayit_yolu = gosterilecek_yol

        if gosterilecek_yol and os.path.exists(gosterilecek_yol):
            isl = motor.cv2_oku_guvenli(gosterilecek_yol, motor.cv2.IMREAD_UNCHANGED)
            if isl is not None:
                if isl.ndim == 3 and isl.shape[2] == 3:
                    isl = motor.cv2.cvtColor(isl, motor.cv2.COLOR_BGR2BGRA)
                self.aktif_bgra = isl
                self._dokuyu_ekrana_bas()

    def _dokuyu_ekrana_bas(self):
        if self.aktif_bgra is None:
            return
        rgba = motor.cv2.cvtColor(self.aktif_bgra, motor.cv2.COLOR_BGRA2RGBA)
        rgba = motor.cv2.flip(rgba, 0)
        h, w = rgba.shape[:2]
        tex = Texture.create(size=(w, h), colorfmt="rgba")
        tex.blit_buffer(rgba.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
        self.img_widget.texture = tex

    def _buyutec_guncelle(self, px, py, r_piksel, hedef_x):
        if self.aktif_bgra is None:
            return

        if hedef_x > self.onizleme_alani.center_x:
            self.buyutec_kutusu.pos_hint = {"x": 0.02, "top": 0.98}
        else:
            self.buyutec_kutusu.pos_hint = {"right": 0.98, "top": 0.98}

        self.buyutec_kutusu.opacity = 1.0
        ih, iw = self.aktif_bgra.shape[:2]
        zoom_yaricap = max(24, r_piksel * 3)
        boyut = zoom_yaricap * 2

        mod = self.zemin_modlari[self.zemin_indeks]
        if mod == "Dama":
            yy, xx = np.indices((boyut, boyut))
            desen = ((xx // 6) + (yy // 6)) % 2
            zemin = np.where(desen[:, :, None] == 0, 215, 160).astype(np.uint8)
            zemin_bgr = np.repeat(zemin, 3, axis=2)
        elif mod == "Siyah":
            zemin_bgr = np.full((boyut, boyut, 3), (12, 12, 15), dtype=np.uint8)
        elif mod == "Beyaz":
            zemin_bgr = np.full((boyut, boyut, 3), (245, 245, 245), dtype=np.uint8)
        else:
            zemin_bgr = np.full((boyut, boyut, 3), (38, 217, 13), dtype=np.uint8)

        x1, y1 = px - zoom_yaricap, py - zoom_yaricap
        x2, y2 = px + zoom_yaricap, py + zoom_yaricap

        sx1, sy1 = max(0, x1), max(0, y1)
        sx2, sy2 = min(iw, x2), min(ih, y2)

        if sx2 > sx1 and sy2 > sy1:
            dx1, dy1 = sx1 - x1, sy1 - y1
            dx2, dy2 = dx1 + (sx2 - sx1), dy1 + (sy2 - sy1)
            parca = self.aktif_bgra[sy1:sy2, sx1:sx2]
            alfa = (parca[:, :, 3:4].astype(np.float32)) / 255.0
            bgr = parca[:, :, :3].astype(np.float32)
            bg = zemin_bgr[dy1:dy2, dx1:dx2].astype(np.float32)
            zemin_bgr[dy1:dy2, dx1:dx2] = (bgr * alfa + bg * (1.0 - alfa)).astype(np.uint8)

        renk_bgr = (60, 240, 90) if self.firca_modu == "tamir" else (60, 60, 245)
        motor.cv2.circle(zemin_bgr, (zoom_yaricap, zoom_yaricap), r_piksel, renk_bgr, 1)

        rgb = motor.cv2.cvtColor(zemin_bgr, motor.cv2.COLOR_BGR2RGB)
        rgb = motor.cv2.flip(rgb, 0)
        tex = Texture.create(size=(boyut, boyut), colorfmt="rgb")
        tex.blit_buffer(rgb.tobytes(), colorfmt="rgb", bufferfmt="ubyte")
        self.buyutec_img.texture = tex
    def _dokunma_basladi(self, inst, touch):
        if inst.collide_point(*touch.pos) and self.aktif_bgra is not None:
            self.gecmis.append(self.aktif_bgra.copy())
            if len(self.gecmis) > 15:
                self.gecmis.pop(0)
            self.btn_geri_al.text = f"Geri Al ({len(self.gecmis)})"
            hedef = self._imlec_ciz(touch.x, touch.y, gorunur=True)
            if hedef:
                self._firca_uygula(hedef)
            return True
        return False

    def _dokunma_suruklendi(self, inst, touch):
        if inst.collide_point(*touch.pos):
            hedef = self._imlec_ciz(touch.x, touch.y, gorunur=True)
            if hedef:
                self._firca_uygula(hedef)
            return True
        return False

    def _dokunma_bitti(self, inst, touch):
        self._imlec_ciz(0, 0, gorunur=False)
        self.buyutec_kutusu.opacity = 0.0
        return False

    def _firca_uygula(self, hedef_pos):
        if self.aktif_bgra is None or self.orijinal_bgra is None:
            return
        ih, iw = self.aktif_bgra.shape[:2]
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
        r = max(2, int(self.firca_yaricap * (iw / nw)))

        maske = np.zeros((ih, iw), dtype=np.uint8)
        motor.cv2.circle(maske, (px, py), r, 255, -1)

        if self.firca_modu == "tamir":
            self.aktif_bgra[maske == 255] = self.orijinal_bgra[maske == 255]
        elif self.firca_modu == "sil":
            self.aktif_bgra[maske == 255, 3] = 0

        self._dokuyu_ekrana_bas()
        self._buyutec_guncelle(px, py, r, hedef_pos[0])

    def _tamiri_kaydet(self, *a):
        if self.aktif_bgra is None or not self.dosyalar:
            return
        orijinal_yol = self.dosyalar[self.indeks]
        ad, _ = os.path.splitext(os.path.basename(orijinal_yol))
        temiz_ad = ad.replace("_tamirli", "").replace("_seffaf", "")

        if self.aktif_kayit_yolu:
            motor.cv2_yaz_guvenli(self.aktif_kayit_yolu, self.aktif_bgra)

        hedef_klasor = self.cikti_klasoru or (
            os.path.dirname(self.aktif_kayit_yolu) if self.aktif_kayit_yolu else self.klasor_yolu
        )
        os.makedirs(hedef_klasor, exist_ok=True)
        hedef = os.path.join(hedef_klasor, f"{temiz_ad}_tamirli.png")
        motor.cv2_yaz_guvenli(hedef, self.aktif_bgra)
        self.bilgi_lbl.text = f"KAYDEDİLDİ: {temiz_ad}_tamirli.png"

class AyarPopup(Popup):
    """Seçilen işlem için parametreleri alan dinamik ayar penceresi."""
    def __init__(self, baslik, alanlar, on_baslat, **kwargs):
        super().__init__(**kwargs)
        self.title = baslik
        self.size_hint = (0.96, 0.88)
        self.on_baslat = on_baslat
        self.degerler = {}
        self.widgetlar = {}

        ana = BoxLayout(orientation="vertical", spacing=8, padding=8)
        scroll = ScrollView()
        form = GridLayout(cols=1, spacing=8, size_hint_y=None)
        form.bind(minimum_height=form.setter("height"))

        varsayilan_renkler = [
            (0.16, 0.20, 0.27, 0.95),
            (0.22, 0.19, 0.28, 0.95),
            (0.15, 0.24, 0.23, 0.95),
            (0.25, 0.21, 0.17, 0.95),
        ]

        for idx, alan in enumerate(alanlar):
            anahtar = alan["id"]
            tip = alan["tip"]
            etiket = alan["etiket"]

            satir = BoxLayout(size_hint_y=None, height="48dp", spacing=6, padding=[6, 4])
            renk = alan.get("renk_tonu", varsayilan_renkler[idx % len(varsayilan_renkler)])
            with satir.canvas.before:
                Color(*renk)
                satir.bg_rect = RoundedRectangle(pos=satir.pos, size=satir.size, radius=[8])
            satir.bind(
                pos=lambda inst, val: setattr(inst.bg_rect, "pos", val),
                size=lambda inst, val: setattr(inst.bg_rect, "size", val)
            )

            satir.add_widget(sigan_etiket(etiket, oran=0.44))

            if tip == "metin":
                ti = TextInput(text=str(alan.get("varsayilan", "")), multiline=False)
                self.widgetlar[anahtar] = ti
                satir.add_widget(ti)

            elif tip == "secim":
                sp = Spinner(text=alan["secenekler"][0], values=alan["secenekler"])
                sp.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 12, None)))
                sp.halign = "center"
                self.widgetlar[anahtar] = sp
                satir.add_widget(sp)

            elif tip in ("klasor", "dosya", "klasor_veya_dosya"):
                self.degerler[anahtar] = None
                btn = Button(text="Seç (Dokun)", background_color=(0.25, 0.45, 0.7, 1))
                btn.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 10, None)))
                btn.halign = "center"
                filtre = alan.get("filtre", None)
                btn.bind(
                    on_release=lambda inst, k=anahtar, m=tip, f=filtre: DosyaSeciciPopup(
                        secim_modu=m,
                        filtre=f,
                        on_secim=lambda yol, kk=k, bb=inst: self._yol_secildi(kk, bb, yol)
                    ).open()
                )
                satir.add_widget(btn)

            elif tip == "renk":
                varsayilan_rgb = alan.get("varsayilan", (255, 255, 255))
                self.degerler[anahtar] = varsayilan_rgb
                r, g, b = varsayilan_rgb
                btn = Button(
                    text=f"{r},{g},{b}",
                    background_normal="",
                    background_color=(r / 255.0, g / 255.0, b / 255.0, 1),
                    color=(0, 0, 0, 1) if sum(varsayilan_rgb) > 382 else (1, 1, 1, 1)
                )
                btn.bind(
                    on_release=lambda inst, k=anahtar: RenkSeciciPopup(
                        on_renk_secildi=lambda rgb, kk=k, bb=inst: self._renk_secildi(kk, bb, rgb)
                    ).open()
                )
                satir.add_widget(btn)

            form.add_widget(satir)

        scroll.add_widget(form)
        ana.add_widget(scroll)

        alt = BoxLayout(size_hint_y=None, height="48dp", spacing=8)
        btn_iptal = Button(text="İptal", background_color=(0.7, 0.2, 0.2, 1))
        btn_ok = Button(text="BAŞLAT", background_color=(0.15, 0.65, 0.3, 1), bold=True)
        btn_iptal.bind(on_release=lambda *a: self.dismiss())
        btn_ok.bind(on_release=self._calistir)
        alt.add_widget(btn_iptal)
        alt.add_widget(btn_ok)
        ana.add_widget(alt)
        self.alt_cubuk = alt

        self.content = ana

    def _yol_secildi(self, anahtar, buton, yol):
        self.degerler[anahtar] = yol
        ad = os.path.basename(yol) or yol
        if os.path.isfile(yol) and yol.lower().endswith(motor.DESTEKLENEN_VIDEOLAR):
            bilgi = motor.video_bilgisi_al(yol)
            if bilgi:
                ad = f"{ad} ({bilgi})"
        elif os.path.isfile(yol):
            ad = f"[Dosya] {ad}"
        buton.text = ad

    def _renk_secildi(self, anahtar, buton, rgb):
        self.degerler[anahtar] = rgb
        r, g, b = rgb[:3]
        buton.background_color = (r / 255.0, g / 255.0, b / 255.0, 1)
        buton.color = (0, 0, 0, 1) if (r * 299 + g * 587 + b * 114) / 1000 > 128 else (1, 1, 1, 1)
        buton.text = f"{r},{g},{b}"

    def _calistir(self, *args):
        for k, w in self.widgetlar.items():
            self.degerler[k] = w.text.strip()
        self.dismiss()
        if self.on_baslat:
            self.on_baslat(self.degerler)

class AnimasyonOnizlemePopup(Popup):
    """Üretilen veya seçilen kareleri şeffaf dama tahtası üzerinde GIF gibi döngüde oynatır."""
    def __init__(self, kareler_rgba, baslangic_ms=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Canlı Animasyon Önizleme (GIF Döngüsü)"
        self.size_hint = (0.94, 0.85)
        self.dokular = []
        self.indeks = 0
        self.ozel_sure = (max(10, int(baslangic_ms)) / 1000.0) if baslangic_ms else None
        self.hiz_secenekleri = [(0.16, "Yavaş"), (0.10, "Normal"), (0.05, "Hızlı")]
        self.hiz_idx = 1
        self._ev = None

        for rgba in kareler_rgba:
            h, w = rgba.shape[:2]
            tex = Texture.create(size=(w, h), colorfmt="rgba")
            tex.blit_buffer(rgba.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
            self.dokular.append(tex)

        ana = BoxLayout(orientation="vertical", spacing=6, padding=6)
        self.bilgi_lbl = Label(text=f"Toplam {len(self.dokular)} kare oynatılıyor...", size_hint_y=None, height="28dp", bold=True, font_size="13sp")
        ana.add_widget(self.bilgi_lbl)

        self.tuval_kutusu = BoxLayout(size_hint_y=1)
        with self.tuval_kutusu.canvas.before:
            Color(1, 1, 1, 1)
            self.dama_rect = Rectangle(pos=self.tuval_kutusu.pos, size=self.tuval_kutusu.size)
        self.tuval_kutusu.bind(pos=self._dama_guncelle, size=self._dama_guncelle)

        self.img_widget = KivyImage(allow_stretch=True, keep_ratio=True)
        self.tuval_kutusu.add_widget(self.img_widget)
        ana.add_widget(self.tuval_kutusu)

        alt = BoxLayout(size_hint_y=None, height="44dp", spacing=6)
        hiz_baslik = f"Hız: {int(round(self.ozel_sure * 1000))}ms" if self.ozel_sure else "Hız: Normal"
        self.btn_hiz = Button(text=hiz_baslik, background_color=(0.25, 0.45, 0.70, 1))
        btn_kapat = Button(text="Kapat (Ayarlara Dön)", background_color=(0.75, 0.25, 0.25, 1), bold=True)

        self.btn_hiz.bind(on_release=self._hiz_degistir)
        btn_kapat.bind(on_release=lambda *a: self.dismiss())

        alt.add_widget(self.btn_hiz)
        alt.add_widget(btn_kapat)
        ana.add_widget(alt)

        self.content = ana
        if self.dokular:
            self.img_widget.texture = self.dokular[0]
            self._oynatmayi_baslat()

    def _dama_guncelle(self, inst, val):
        self.dama_rect.pos = inst.pos
        self.dama_rect.size = inst.size
        try:
            yy, xx = np.indices((64, 64))
            desen = ((xx // 8) + (yy // 8)) % 2
            doku_arr = np.where(desen[:, :, None] == 0, 210, 155).astype(np.uint8)
            doku_rgb = np.repeat(doku_arr, 3, axis=2)

            tex = Texture.create(size=(64, 64), colorfmt="rgb")
            tex.wrap = "repeat"
            tex.blit_buffer(doku_rgb.tobytes(), colorfmt="rgb", bufferfmt="ubyte")
            self.dama_rect.texture = tex
            self.dama_rect.tex_coords = (0, 0, max(1, inst.width / 64.0), 0, max(1, inst.width / 64.0), max(1, inst.height / 64.0), 0, max(1, inst.height / 64.0))
        except Exception:
            pass

    def _oynatmayi_baslat(self):
        if self._ev:
            self._ev.cancel()
        if self.ozel_sure is not None:
            sure = self.ozel_sure
        else:
            sure, _ = self.hiz_secenekleri[self.hiz_idx]
        self._ev = Clock.schedule_interval(self._sonraki_kare, sure)

    def _sonraki_kare(self, dt):
        if not self.dokular:
            return
        self.indeks = (self.indeks + 1) % len(self.dokular)
        self.img_widget.texture = self.dokular[self.indeks]
        self.bilgi_lbl.text = f"Kare: {self.indeks + 1} / {len(self.dokular)}"

    def _hiz_degistir(self, *a):
        if self.ozel_sure is not None:
            self.ozel_sure = None
            self.hiz_idx = 0
        else:
            self.hiz_idx = (self.hiz_idx + 1) % len(self.hiz_secenekleri)
        _, ad = self.hiz_secenekleri[self.hiz_idx]
        self.btn_hiz.text = f"Hız: {ad}"
        self._oynatmayi_baslat()

    def on_dismiss(self):
        if self._ev:
            self._ev.cancel()
        super().on_dismiss()

class TekResimOnizlemePopup(Popup):
    """Menü 2, 6, 7 ve 10 için klasördeki görseller veya tek dosya üzerinde canlı işlem önizlemesi sunar."""
    def __init__(self, baslik, klasor_yolu, islem_fn, **kwargs):
        super().__init__(**kwargs)
        self.title = baslik
        self.size_hint = (0.94, 0.86)
        self.islem_fn = islem_fn
        if os.path.isfile(klasor_yolu):
            self.dosyalar = [klasor_yolu]
        elif os.path.exists(klasor_yolu):
            self.dosyalar = sorted(
                [os.path.join(klasor_yolu, f) for f in os.listdir(klasor_yolu) if f.lower().endswith(motor.DESTEKLENEN_RESIMLER)],
                key=lambda m: [int(c) if c.isdigit() else c.lower() for c in __import__("re").split(r"(\d+)", os.path.basename(m))]
            )
        else:
            self.dosyalar = []
        self.indeks = 0

        ana = BoxLayout(orientation="vertical", spacing=6, padding=6)
        self.bilgi_lbl = Label(text="", size_hint_y=None, height="28dp", bold=True, font_size="12.5sp")
        ana.add_widget(self.bilgi_lbl)

        self.tuval = BoxLayout(size_hint_y=1)
        with self.tuval.canvas.before:
            Color(1, 1, 1, 1)
            self.dama_rect = Rectangle(pos=self.tuval.pos, size=self.tuval.size)
        self.tuval.bind(pos=self._dama_guncelle, size=self._dama_guncelle)

        self.img_widget = KivyImage(allow_stretch=True, keep_ratio=True)
        self.tuval.add_widget(self.img_widget)
        ana.add_widget(self.tuval)

        alt = BoxLayout(size_hint_y=None, height="42dp", spacing=6)
        btn_geri = Button(text="< Önceki", background_color=(0.25, 0.40, 0.65, 1))
        btn_ileri = Button(text="Sonraki >", background_color=(0.25, 0.40, 0.65, 1))
        btn_kapat = Button(text="Kapat", background_color=(0.75, 0.25, 0.25, 1), bold=True)

        btn_geri.bind(on_release=lambda *a: self._degistir(-1))
        btn_ileri.bind(on_release=lambda *a: self._degistir(1))
        btn_kapat.bind(on_release=lambda *a: self.dismiss())

        alt.add_widget(btn_geri)
        alt.add_widget(btn_ileri)
        alt.add_widget(btn_kapat)
        ana.add_widget(alt)

        self.content = ana
        self._goster()
    def _dama_guncelle(self, inst, val):
        self.dama_rect.pos = inst.pos
        self.dama_rect.size = inst.size
        try:
            yy, xx = np.indices((64, 64))
            desen = ((xx // 8) + (yy // 8)) % 2
            doku_arr = np.where(desen[:, :, None] == 0, 210, 155).astype(np.uint8)
            doku_rgb = np.repeat(doku_arr, 3, axis=2)
            tex = Texture.create(size=(64, 64), colorfmt="rgb")
            tex.wrap = "repeat"
            tex.blit_buffer(doku_rgb.tobytes(), colorfmt="rgb", bufferfmt="ubyte")
            self.dama_rect.texture = tex
            self.dama_rect.tex_coords = (0, 0, max(1, inst.width / 64.0), 0, max(1, inst.width / 64.0), max(1, inst.height / 64.0), 0, max(1, inst.height / 64.0))
        except Exception:
            pass

    def _degistir(self, adim):
        if self.dosyalar:
            self.indeks = (self.indeks + adim) % len(self.dosyalar)
            self._goster()

    def _goster(self):
        if not self.dosyalar:
            self.bilgi_lbl.text = "Gösterilecek görsel bulunamadı."
            return
        yol = self.dosyalar[self.indeks]
        ham = motor.cv2_oku_guvenli(yol, motor.cv2.IMREAD_UNCHANGED)
        if ham is None:
            return
        if ham.ndim == 2:
            ham = motor.cv2.cvtColor(ham, motor.cv2.COLOR_GRAY2BGRA)
        elif ham.shape[2] == 3:
            ham = motor.cv2.cvtColor(ham, motor.cv2.COLOR_BGR2BGRA)

        sonuc_bgra, aciklama = self.islem_fn(ham)
        h, w = sonuc_bgra.shape[:2]
        self.bilgi_lbl.text = f"[{self.indeks + 1}/{len(self.dosyalar)}] {os.path.basename(yol)} | {w}x{h} {aciklama}"

        rgba = motor.cv2.cvtColor(sonuc_bgra, motor.cv2.COLOR_BGRA2RGBA)
        rgba = motor.cv2.flip(rgba, 0)
        tex = Texture.create(size=(w, h), colorfmt="rgba")
        tex.blit_buffer(rgba.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
        self.img_widget.texture = tex

class IslemAnimasyonPopup(Popup):
    """Arka planda işlem sürerken dönen halka ve anlık durum mesajı gösteren pencere."""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.title = ""
        self.separator_height = 0
        self.size_hint = (0.76, 0.30)
        self.auto_dismiss = False
        self.background_color = (0.10, 0.13, 0.18, 0.96)
        self._aci = 0
        self._ev = None

        from kivy.uix.widget import Widget
        from kivy.graphics import Line

        ana = BoxLayout(orientation="vertical", padding=12, spacing=8)

        self.spinner_tuval = Widget(size_hint_y=1)
        with self.spinner_tuval.canvas:
            Color(0.22, 0.28, 0.36, 0.5)
            self.arka_halka = Line(circle=(0, 0, 24), width=3.5)
            Color(0.20, 0.85, 0.55, 1.0)
            self.donen_yay = Line(circle=(0, 0, 24, 0, 110), width=4.0)

        self.spinner_tuval.bind(pos=self._konum_guncelle, size=self._konum_guncelle)
        ana.add_widget(self.spinner_tuval)

        self.durum_lbl = Label(
            text="İşlem yapılıyor, lütfen bekleyin...",
            size_hint_y=None, height="40dp", font_size="12.5sp",
            bold=True, halign="center", valign="middle"
        )
        self.durum_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 10, None)))
        ana.add_widget(self.durum_lbl)

        self.content = ana

    def _konum_guncelle(self, *args):
        cx, cy = self.spinner_tuval.center_x, self.spinner_tuval.center_y
        self.arka_halka.circle = (cx, cy, 24)
        self.donen_yay.circle = (cx, cy, 24, self._aci, self._aci + 110)

    def _animasyon_adimi(self, dt):
        self._aci = (self._aci - 12) % 360
        cx, cy = self.spinner_tuval.center_x, self.spinner_tuval.center_y
        self.donen_yay.circle = (cx, cy, 24, self._aci, self._aci + 110)

    def on_open(self):
        super().on_open()
        self._ev = Clock.schedule_interval(self._animasyon_adimi, 1.0 / 30.0)

    def on_dismiss(self):
        if self._ev:
            self._ev.cancel()
            self._ev = None
        super().on_dismiss()

class MedyaStudyosuApp(App):
    def build(self):
        self.title = "Medya Stüdyosu"
        self.islem_devam_ediyor = False
        self.yukleme_popup = None
        Window.bind(on_keyboard=self._geri_tusu_yakala)
        Clock.schedule_once(lambda dt: android_izinlerini_iste(self.log), 0.5)
        Clock.schedule_once(lambda dt: ekrani_acik_tut(True), 0.8)

        ana = BoxLayout(orientation="vertical", padding=8, spacing=6)

        baslik = Label(
            text="MEDYA STÜDYOSU",
            size_hint_y=None, height="36dp", bold=True, font_size="17sp", halign="center"
        )
        baslik.bind(size=lambda inst, val: setattr(inst, "text_size", val))
        ana.add_widget(baslik)

        scroll_menu = ScrollView(size_hint_y=0.76)
        izgara = GridLayout(cols=1, spacing=4, size_hint_y=None)
        izgara.bind(minimum_height=izgara.setter("height"))

        menuler = [
            (" • 1. Arka Planı Şeffaf Yap", self.menu_1_seffaf),
            (" • 2. Kenar Kırpma (Tek / Toplu)", self.menu_2_kirp),
            (" • 3. Dosya Adından Metin Sil", self.menu_3_isim),
            (" • 4. GIF -> PNG Karelerine Ayır", self.menu_4_gif_ayir),
            (" • 5. GIF Roket Odakla / Ortala", self.menu_5_roket),
            (" • 6. Döndür ve Aynala", self.menu_6_dondur),
            (" • 7. Maske & Düz Arka Plan", self.menu_7_maske),
            (" • 8. Orantılı Boyutlandır", self.menu_8_boyut),
            (" • 9. Resimlerden GIF Üret", self.menu_9_gif_yap),
            (" • 10. Kanvas (Tuval) Genişlet", self.menu_10_kanvas),
            (" • 11. Renk Seçici & RGB Sürgü", self.menu_11_renk),
            (" • 12. Video -> PNG Karelerine Ayır", self.menu_12_video),
            (" • 13. Bölgesel Esnetme / Yüzgeç Animatörü", self.menu_13_bolgesel_anim),
            (" • 14. Manuel Kare Hizalayıcı (Sanal Izgara)", self.menu_14_manuel_hizala),
            (" • 15. Şeffaf Resim Kalıntı Silgisi (Manuel)", self.menu_15_seffaf_silgi),
            (" • 16. Şeffaf Alan Boyama & Damlalık", self.menu_16_seffaf_boyama),
            (" • 17. Video Düzenle (Kes/Kırp/Boyut/Döndür)", self.menu_17_video_duzenle),
        ]

        buton_renkleri = [
            (0.18, 0.28, 0.38, 1),
            (0.24, 0.22, 0.36, 1),
            (0.17, 0.31, 0.27, 1),
            (0.32, 0.24, 0.18, 1),
        ]

        def guvenli_menu_ac(fn):
            try:
                fn()
            except Exception as e:
                self.log(f"MENÜ HATASI: {e}")

        for idx, (yazi, fonksiyon) in enumerate(menuler):
            btn = Button(
                text=yazi, size_hint_y=None, height="42dp",
                background_color=buton_renkleri[idx % len(buton_renkleri)],
                halign="left", valign="middle"
            )
            btn.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 24, None)))
            btn.bind(on_release=lambda inst, fn=fonksiyon: guvenli_menu_ac(fn))
            izgara.add_widget(btn)

        scroll_menu.add_widget(izgara)
        ana.add_widget(scroll_menu)

        log_baslik = BoxLayout(size_hint_y=None, height="28dp")
        log_baslik.add_widget(sigan_etiket("İşlem Günlüğü:", oran=0.75, kalin=True))
        btn_temizle = Button(text="Temizle", size_hint_x=0.25)
        btn_temizle.bind(on_release=lambda *a: setattr(self.log_lbl, "text", ""))
        log_baslik.add_widget(btn_temizle)
        ana.add_widget(log_baslik)

        self.scroll_log = ScrollView(size_hint_y=0.24, do_scroll_x=False, do_scroll_y=True)
        self.log_lbl = Label(
            text="Hazır. Bir işlem seçin...\n", size_hint_y=None,
            halign="left", valign="top", font_size="13sp"
        )
        self.log_lbl.bind(texture_size=lambda inst, val: setattr(inst, "height", val[1]))
        self.log_lbl.bind(width=lambda inst, val: setattr(inst, "text_size", (val - 12, None)))
        self.scroll_log.add_widget(self.log_lbl)
        ana.add_widget(self.scroll_log)

        return ana
    def _geri_tusu_yakala(self, window, key, *args):
        if key == 27:
            for widget in Window.children:
                if isinstance(widget, IslemAnimasyonPopup):
                    return True
                if isinstance(widget, Popup):
                    widget.dismiss()
                    return True

            self._cikis_onayi_sor()
            return True
        return False

    def _cikis_onayi_sor(self):
        onay_pop = Popup(
            title="Çıkış Onayı",
            size_hint=(0.82, 0.30),
            auto_dismiss=True
        )
        kutu = BoxLayout(orientation="vertical", padding=12, spacing=10)
        lbl = Label(
            text="Uygulamadan çıkmak istiyor musunuz?",
            font_size="14sp", bold=True, halign="center", valign="middle"
        )
        lbl.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - 10, None)))
        kutu.add_widget(lbl)

        btn_bar = BoxLayout(size_hint_y=None, height="42dp", spacing=8)
        btn_hayir = Button(text="Hayır", background_color=(0.25, 0.45, 0.70, 1), bold=True)
        btn_evet = Button(text="Evet, Çık", background_color=(0.75, 0.22, 0.22, 1), bold=True)

        btn_hayir.bind(on_release=lambda *a: onay_pop.dismiss())
        btn_evet.bind(on_release=lambda *a: (onay_pop.dismiss(), self.stop()))

        btn_bar.add_widget(btn_hayir)
        btn_bar.add_widget(btn_evet)
        kutu.add_widget(btn_bar)

        onay_pop.content = kutu
        onay_pop.open()

    def log(self, mesaj):
        Clock.schedule_once(lambda dt: self._log_ekle(str(mesaj)))

    def _log_ekle(self, metin):
        self.log_lbl.text += metin + "\n"
        if len(self.log_lbl.text) > 12000:
            self.log_lbl.text = self.log_lbl.text[-10000:]
        Clock.schedule_once(lambda dt: setattr(self.scroll_log, "scroll_y", 0), 0)
        if self.yukleme_popup is not None:
            self.yukleme_popup.durum_lbl.text = metin[:75]

    def arka_planda_calistir(self, hedef_fn):
        if self.islem_devam_ediyor:
            self.log("UYARI: Devam eden bir işlem var, lütfen bitmesini bekleyin!")
            return
        self.islem_devam_ediyor = True
        self.yukleme_popup = IslemAnimasyonPopup()
        self.yukleme_popup.open()
        self.log("İşlem başlatıldı, bekleyin...")

        def _animasyonu_kapat(dt):
            if self.yukleme_popup is not None:
                self.yukleme_popup.dismiss()
                self.yukleme_popup = None

        def sarmalayici():
            try:
                hedef_fn()
            except Exception as e:
                self.log(f"BEKLENMEYEN HATA: {e}")
            finally:
                self.islem_devam_ediyor = False
                Clock.schedule_once(_animasyonu_kapat, 0.25)

        threading.Thread(target=sarmalayici, daemon=True).start()

    def menu_1_seffaf(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor_veya_dosya", "etiket": "Klasör/Dosya:", "filtre": ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"]},
            {"id": "yontem", "tip": "secim", "etiket": "Yöntem:", "secenekler": [
                "1-Dış Arka Plan",
                "2-Tüm Renkler",
                "3-Otomatik AI",
                "4-Parlayan Nesne (Biyolüminesans)",
                "5-Ters Biyolüminesans (Parlak Zemin Sil)"
            ]},
            {"id": "renk", "tip": "renk", "etiket": "Renk:"},
            {"id": "tol", "tip": "metin", "etiket": "Tolerans / Eşik:", "varsayilan": "35"},
            {"id": "yumusatma", "tip": "metin", "etiket": "Yumuşatma (Yüzgeç):", "varsayilan": "45"},
            {"id": "tiras", "tip": "secim", "etiket": "Kenar Tıraş (px):", "secenekler": ["1", "0", "2", "3"]},
            {"id": "cikti", "tip": "metin", "etiket": "Çıktı Adı:", "varsayilan": "Seffaf_Sonuclar"},
        ]

        def onizleme_penceresi_ac(hedef_klasor):
            try:
                if not os.path.exists(hedef_klasor):
                    return self.log("UYARI: Henüz çıktı klasörü oluşmamış!")
                CiktiOnizlemePopup(hedef_klasor).open()
            except Exception as err:
                self.log(f"ÖNİZLEME HATASI: {err}")

        def baslat(d):
            if not d.get("klasor"):
                return self.log("HATA: Klasör veya dosya seçilmedi!")
            try:
                secilen = d["klasor"]
                ana_dizin = os.path.dirname(secilen) if os.path.isfile(secilen) else secilen
                kayit = motor.guvenli_cikti_klasoru(secilen, ozel_alt_ad=d["cikti"] or "Seffaf_Sonuclar")
                os.makedirs(kayit, exist_ok=True)
                if os.path.isfile(secilen):
                    resimler = [os.path.basename(secilen)]
                else:
                    resimler = sorted([f for f in os.listdir(secilen) if f.lower().endswith(motor.DESTEKLENEN_RESIMLER)])
            except Exception as e:
                return self.log(f"KLASÖR HATASI: {e}")

            if not resimler:
                return self.log("UYARI: Seçilen konumda uygun resim bulunamadı!")

            tol = guvenli_int(d["tol"], 35)
            yum = guvenli_int(d.get("yumusatma", "45"), 45)
            tiras_px = guvenli_int(d.get("tiras", "1"), 1)

            def islem():
                self.log(f"Toplam {len(resimler)} resim işleniyor (Tıraş: {tiras_px}px)...")
                for f in resimler:
                    ad_kok, _ = os.path.splitext(f)
                    if os.path.exists(os.path.join(kayit, f"{ad_kok}_tamirli.png")):
                        self.log(f" — Korundu (Tamirli mevcut): {ad_kok}_tamirli.png")
                        continue

                    yol = os.path.join(ana_dizin, f)
                    if d["yontem"].startswith("5"):
                        motor.resim_parlayan_arka_plan_seffaf_yap(
                            yol, kayit, hedef_renk=d["renk"], esik=tol, yumusatma=yum, log_cb=self.log, tiras_px=tiras_px
                        )
                    elif d["yontem"].startswith("4"):
                        motor.resim_parlayan_nesne_seffaf_yap(
                            yol, kayit, hedef_renk=d["renk"], esik=tol, yumusatma=yum, log_cb=self.log, tiras_px=tiras_px
                        )
                    elif d["yontem"].startswith("3"):
                        motor.resim_arka_planini_otomatik_sil_opencv(yol, kayit, self.log, tiras_px=tiras_px)
                    else:
                        mod = "sel" if d["yontem"].startswith("1") else "renk"
                        motor.resim_rengini_seffaf_yap_akilli(yol, d["renk"], kayit, tol, mod, self.log, tiras_px=tiras_px)

                self.log("TAMAMLANDI! Çıktı önizlemesi açılıyor...")
                Clock.schedule_once(lambda dt: onizleme_penceresi_ac(kayit), 0.3)

            self.arka_planda_calistir(islem)

        popup = AyarPopup("Arka Plan Şeffaflaştır", alanlar, baslat)

        btn_onizle = Button(text="Önizle", background_color=(0.2, 0.45, 0.7, 1))
        def _manuel_onizle(*a):
            secilen = popup.degerler.get("klasor")
            if not secilen:
                return self.log("Önizleme için önce bir klasör veya dosya seçin!")

            ana_dizin = os.path.dirname(secilen) if os.path.isfile(secilen) else secilen
            yontem = popup.widgetlar["yontem"].text
            tol = guvenli_int(popup.widgetlar["tol"].text, 35)
            yum = guvenli_int(popup.widgetlar["yumusatma"].text, 45)
            tiras_px = guvenli_int(popup.widgetlar["tiras"].text, 1)
            renk = popup.degerler.get("renk", (255, 255, 255))
            onizleme_klasoru = os.path.join(ana_dizin, "_Onizleme_Gecici")
            os.makedirs(onizleme_klasoru, exist_ok=True)

            def tek_kare_isle(resim_yolu):
                if yontem.startswith("5"):
                    motor.resim_parlayan_arka_plan_seffaf_yap(
                        resim_yolu, onizleme_klasoru, hedef_renk=renk, esik=tol, yumusatma=yum, log_cb=lambda m: None, tiras_px=tiras_px
                    )
                    ad, _ = os.path.splitext(os.path.basename(resim_yolu))
                    return os.path.join(onizleme_klasoru, f"{ad}_seffaf.png")
                elif yontem.startswith("4"):
                    motor.resim_parlayan_nesne_seffaf_yap(
                        resim_yolu, onizleme_klasoru, hedef_renk=renk, esik=tol, yumusatma=yum, log_cb=lambda m: None, tiras_px=tiras_px
                    )
                    ad, _ = os.path.splitext(os.path.basename(resim_yolu))
                    return os.path.join(onizleme_klasoru, f"{ad}_seffaf.png")
                elif yontem.startswith("3"):
                    motor.resim_arka_planini_otomatik_sil_opencv(resim_yolu, onizleme_klasoru, lambda m: None, tiras_px=tiras_px)
                    ad, _ = os.path.splitext(os.path.basename(resim_yolu))
                    return os.path.join(onizleme_klasoru, f"{ad}_keskin_seffaf.png")
                else:
                    mod = "sel" if yontem.startswith("1") else "renk"
                    motor.resim_rengini_seffaf_yap_akilli(resim_yolu, renk, onizleme_klasoru, tol, mod, lambda m: None, tiras_px=tiras_px)
                    ad, _ = os.path.splitext(os.path.basename(resim_yolu))
                    return os.path.join(onizleme_klasoru, f"{ad}_seffaf.png")

            try:
                CiktiOnizlemePopup(secilen, canli_isleyici=tek_kare_isle).open()
            except Exception as err:
                self.log(f"ÖNİZLEME HATASI: {err}")

        btn_onizle.bind(on_release=_manuel_onizle)
        popup.alt_cubuk.add_widget(btn_onizle)

        btn_isaretle = Button(text="İşaretle", background_color=(0.85, 0.45, 0.12, 1), bold=True)
        def _isaretle_ekrani_ac(*a):
            secilen = popup.degerler.get("klasor")
            if not secilen:
                return self.log("İşaretleme için önce bir klasör veya dosya seçin!")
            ana_dizin = os.path.dirname(secilen) if os.path.isfile(secilen) else secilen
            cikti_adi = popup.widgetlar["cikti"].text.strip() or "Seffaf_Sonuclar"
            hedef_klasor = os.path.join(ana_dizin, cikti_adi)
            popup.dismiss()
            AkilliIsaretlemePopup(secilen, cikti_klasoru=hedef_klasor, log_cb=self.log).open()

        btn_isaretle.bind(on_release=_isaretle_ekrani_ac)
        popup.alt_cubuk.add_widget(btn_isaretle)

        popup.open()

    def menu_2_kirp(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor_veya_dosya", "etiket": "Klasör/Dosya:", "filtre": ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"]},
            {"id": "ust", "tip": "metin", "etiket": "Üst (px):", "varsayilan": "0"},
            {"id": "alt", "tip": "metin", "etiket": "Alt (px):", "varsayilan": "0"},
            {"id": "sol", "tip": "metin", "etiket": "Sol (px):", "varsayilan": "0"},
            {"id": "sag", "tip": "metin", "etiket": "Sağ (px):", "varsayilan": "0"},
        ]
        def baslat(d):
            if not d["klasor"]:
                return self.log("HATA: Klasör veya dosya seçilmedi!")
            secilen = d["klasor"]
            cikis_klasoru = motor.guvenli_cikti_klasoru(secilen, ek_etiket="kirpilmis")
            miktar = {
                1: guvenli_int(d["ust"], 0),
                2: guvenli_int(d["alt"], 0),
                3: guvenli_int(d["sol"], 0),
                4: guvenli_int(d["sag"], 0)
            }
            self.arka_planda_calistir(lambda: motor.dinamik_kareleri_kirp(secilen, cikis_klasoru, miktar, self.log))

            miktar = {
                1: guvenli_int(d["ust"], 0),
                2: guvenli_int(d["alt"], 0),
                3: guvenli_int(d["sol"], 0),
                4: guvenli_int(d["sag"], 0)
            }
            self.arka_planda_calistir(lambda: motor.dinamik_kareleri_kirp(secilen, cikis_klasoru, miktar, self.log))

        popup = AyarPopup("Kenar Kırpma", alanlar, baslat)
        btn_onizle = Button(text="Önizle", background_color=(0.20, 0.48, 0.78, 1), bold=True)

        def _kirp_onizle(*a):
            secilen = popup.degerler.get("klasor")
            if not secilen:
                return self.log("Önizleme için önce bir klasör veya dosya seçin!")
            u = max(0, guvenli_int(popup.widgetlar["ust"].text, 0))
            alt = max(0, guvenli_int(popup.widgetlar["alt"].text, 0))
            sol = max(0, guvenli_int(popup.widgetlar["sol"].text, 0))
            sag = max(0, guvenli_int(popup.widgetlar["sag"].text, 0))

            def _islem(img):
                h, w = img.shape[:2]
                y2, x2 = h - alt, w - sag
                if x2 <= sol or y2 <= u:
                    return img, "(HATA: Kırpma boyutu resimden büyük!)"
                goster = img.copy()
                overlay = goster.copy()
                overlay[:u, :] = (0, 0, 255, 220)
                overlay[y2:, :] = (0, 0, 255, 220)
                overlay[:, :sol] = (0, 0, 255, 220)
                overlay[:, x2:] = (0, 0, 255, 220)
                motor.cv2.addWeighted(overlay, 0.45, goster, 0.55, 0, goster)
                motor.cv2.rectangle(goster, (sol, u), (x2 - 1, y2 - 1), (0, 255, 100, 255), 2)
                return goster, f"-> Yeni: {x2 - sol}x{y2 - u}"

            TekResimOnizlemePopup("Kırpma Önizleme (Kırmızı Alan Kesilir)", secilen, _islem).open()

        btn_onizle.bind(on_release=_kirp_onizle)
        popup.alt_cubuk.add_widget(btn_onizle)
        popup.open()

    def menu_3_isim(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor_veya_dosya", "etiket": "Klasör/Dosya:"},
            {"id": "metin", "tip": "metin", "etiket": "Silinecek:", "varsayilan": "_seffaf"},
        ]
        def baslat(d):
            if not d["klasor"] or not d["metin"]: return self.log("HATA: Eksik bilgi!")
            self.arka_planda_calistir(lambda: self.log(f"{motor.dosya_isimlerini_temizle(d['klasor'], d['metin'], self.log)} dosya düzenlendi."))
        AyarPopup("İsimden Metin Sil", alanlar, baslat).open()

    def menu_4_gif_ayir(self):
        alanlar = [{"id": "gif", "tip": "dosya", "etiket": "GIF Seç:", "filtre": ["*.gif"]}]
        def baslat(d):
            if not d["gif"]: return self.log("HATA: GIF seçilmedi!")
            ad, _ = os.path.splitext(os.path.basename(d["gif"]))
            cikis = os.path.join(os.path.dirname(d["gif"]), f"{ad}_kareleri")
            self.arka_planda_calistir(lambda: motor.gif_karelerini_ayir_ve_merkezle(d["gif"], cikis, odakli=False, log_cb=self.log))
        AyarPopup("GIF -> PNG Ayır", alanlar, baslat).open()

    def menu_5_roket(self):
        alanlar = [
            {"id": "gif", "tip": "dosya", "etiket": "GIF Seç:", "filtre": ["*.gif"]},
            {"id": "govde", "tip": "renk", "etiket": "Gövde Rengi:"},
            {"id": "kanat", "tip": "renk", "etiket": "Kanat Rengi:"},
            {"id": "boyut", "tip": "metin", "etiket": "Tuval (G,Y):", "varsayilan": "600,600"},
        ]
        def _tuval_oku(metin):
            parca = [int(x.strip()) for x in metin.split(",")]
            if len(parca) != 2 or parca[0] <= 0 or parca[1] <= 0:
                raise ValueError
            return (parca[0], parca[1])

        def baslat(d):
            if not d["gif"]: return self.log("HATA: GIF seçilmedi!")
            try:
                tuval = _tuval_oku(d["boyut"])
            except Exception:
                return self.log("HATA: Tuval boyutu 'Genişlik,Yükseklik' formatında olmalıdır (Örn: 600,600)!")

            ad, _ = os.path.splitext(os.path.basename(d["gif"]))
            cikis = os.path.join(os.path.dirname(d["gif"]), f"{ad}_odakli")
            self.arka_planda_calistir(lambda: motor.gif_karelerini_ayir_ve_merkezle(d["gif"], cikis, True, d["govde"], d["kanat"], tuval, self.log))

        popup = AyarPopup("Roket Ortala", alanlar, baslat)
        btn_onizle = Button(text="Önizle", background_color=(0.20, 0.48, 0.78, 1), bold=True)

    def menu_5_roket(self):
        alanlar = [
            {"id": "kaynak", "tip": "klasor_veya_dosya", "etiket": "GIF / Resim / Klasör:", "filtre": ["*.gif", "*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"]},
            {"id": "govde", "tip": "renk", "etiket": "Gövde Rengi:"},
            {"id": "kanat", "tip": "renk", "etiket": "Kanat Rengi:"},
            {"id": "boyut", "tip": "metin", "etiket": "Tuval (G,Y):", "varsayilan": "600,600"},
        ]

        def _tuval_oku(metin):
            parca = [int(x.strip()) for x in metin.split(",")]
            if len(parca) != 2 or parca[0] <= 0 or parca[1] <= 0:
                raise ValueError
            return (parca[0], parca[1])

        def baslat(d):
            kaynak = d.get("kaynak")
            if not kaynak or not os.path.exists(kaynak):
                return self.log("HATA: GIF, resim veya klasör seçilmedi!")
            try:
                tuval = _tuval_oku(d["boyut"])
            except Exception:
                return self.log("HATA: Tuval boyutu 'Genişlik,Yükseklik' formatında olmalıdır (Örn: 600,600)!")

            govde = tuple(d.get("govde", (255, 255, 255))[:3])
            kanat = tuple(d.get("kanat", (255, 255, 255))[:3])

            if os.path.isfile(kaynak) and kaynak.lower().endswith(".gif"):
                ad, _ = os.path.splitext(os.path.basename(kaynak))
                cikis = motor.guvenli_cikti_klasoru(kaynak, ozel_alt_ad=f"{ad}_odakli")
                self.arka_planda_calistir(
                    lambda: motor.gif_karelerini_ayir_ve_merkezle(kaynak, cikis, True, govde, kanat, tuval, self.log)
                )
            else:
                ad = os.path.splitext(os.path.basename(kaynak))[0] if os.path.isfile(kaynak) else os.path.basename(kaynak)
                cikis = motor.guvenli_cikti_klasoru(kaynak, ozel_alt_ad=f"{ad}_odakli")
                self.arka_planda_calistir(
                    lambda: motor.resimleri_roket_merkezle(kaynak, cikis, govde, kanat, tuval, self.log)
                )

        popup = AyarPopup("Roket Ortala", alanlar, baslat)
        btn_onizle = Button(text="Önizle", background_color=(0.20, 0.48, 0.78, 1), bold=True)

        def _roket_onizle(*a):
            kaynak = popup.degerler.get("kaynak")
            if not kaynak or not os.path.exists(kaynak):
                return self.log("Önizleme için önce bir GIF, resim veya klasör seçin!")
            try:
                tw, th = _tuval_oku(popup.widgetlar["boyut"].text)
            except Exception:
                return self.log("HATA: Geçersiz tuval boyutu!")

            govde_rgb = tuple(popup.degerler.get("govde", (255, 255, 255))[:3])
            kanat_rgb = tuple(popup.degerler.get("kanat", (255, 255, 255))[:3])

            try:
                kareler_rgba = motor.roket_onizleme_kareleri_uret(kaynak, govde_rgb, kanat_rgb, (tw, th))
                if kareler_rgba:
                    AnimasyonOnizlemePopup(kareler_rgba, baslangic_ms=100).open()
                else:
                    self.log("UYARI: Önizleme için uygun görsel/kare bulunamadı.")
            except Exception as err:
                self.log(f"ROKET ÖNİZLEME HATASI: {err}")

        btn_onizle.bind(on_release=_roket_onizle)
        popup.alt_cubuk.add_widget(btn_onizle)
        popup.open()

    def menu_6_dondur(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor_veya_dosya", "etiket": "Klasör/Dosya:", "filtre": ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"]},
            {"id": "yon", "tip": "secim", "etiket": "Yön:", "secenekler": ["1: 90° Sola", "2: 90° Sağa", "3: 180°", "4: Yatay Ayna", "5: Dikey Ayna"]},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("HATA: Klasör veya dosya seçilmedi!")
            self.arka_planda_calistir(lambda: motor.toplu_dondur_ve_aynala(d["klasor"], d["yon"][0], self.log))

        popup = AyarPopup("Döndür / Aynala", alanlar, baslat)
        btn_onizle = Button(text="Önizle", background_color=(0.20, 0.48, 0.78, 1), bold=True)

        def _dondur_onizle(*a):
            secilen = popup.degerler.get("klasor")
            if not secilen: return self.log("Önizleme için önce bir klasör veya dosya seçin!")
            kod = popup.widgetlar["yon"].text[0]

            def _islem(img):
                if kod == "1": img = motor.cv2.rotate(img, motor.cv2.ROTATE_90_COUNTERCLOCKWISE)
                elif kod == "2": img = motor.cv2.rotate(img, motor.cv2.ROTATE_90_CLOCKWISE)
                elif kod == "3": img = motor.cv2.rotate(img, motor.cv2.ROTATE_180)
                elif kod == "4": img = motor.cv2.flip(img, 1)
                elif kod == "5": img = motor.cv2.flip(img, 0)
                return img, f"({popup.widgetlar['yon'].text})"

            TekResimOnizlemePopup("Döndürme & Aynalama Önizleme", secilen, _islem).open()

        btn_onizle.bind(on_release=_dondur_onizle)
        popup.alt_cubuk.add_widget(btn_onizle)
        popup.open()

    def menu_7_maske(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor_veya_dosya", "etiket": "Klasör/Dosya:", "filtre": ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"]},
            {"id": "renk", "tip": "renk", "etiket": "Arka Plan:"},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("HATA: Klasör veya dosya seçilmedi!")
            self.arka_planda_calistir(lambda: motor.maske_ve_duz_renk_uret(d["klasor"], d["renk"], self.log))

        popup = AyarPopup("Maske & Düz Renk", alanlar, baslat)
        btn_onizle = Button(text="Önizle", background_color=(0.20, 0.48, 0.78, 1), bold=True)

        def _maske_onizle(*a):
            secilen = popup.degerler.get("klasor")
            if not secilen: return self.log("Önizleme için önce bir klasör veya dosya seçin!")
            r, g, b = popup.degerler.get("renk", (255, 255, 255))

            def _islem(img):
                bgr, alpha = img[:, :, :3], img[:, :, 3]
                _, maske = motor.cv2.threshold(alpha, 1, 255, motor.cv2.THRESH_BINARY)
                b_arka = np.zeros_like(bgr, dtype=np.uint8)
                b_arka[:] = [b, g, r]
                maske_3k = motor.cv2.merge([maske, maske, maske])
                duz_bgr = np.where(maske_3k == 255, bgr, b_arka)
                duz_bgra = motor.cv2.cvtColor(duz_bgr, motor.cv2.COLOR_BGR2BGRA)
                maske_bgra = motor.cv2.cvtColor(maske, motor.cv2.COLOR_GRAY2BGRA)
                yan_yana = np.hstack([duz_bgra, maske_bgra])
                return yan_yana, "(Sol: Düz Renk | Sağ: Maske)"

            TekResimOnizlemePopup("Maske & Düz Arka Plan Önizleme", secilen, _islem).open()

        btn_onizle.bind(on_release=_maske_onizle)
        popup.alt_cubuk.add_widget(btn_onizle)
        popup.open()

    def menu_8_boyut(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor_veya_dosya", "etiket": "Klasör/Dosya:", "filtre": ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"]},
            {"id": "tip", "tip": "secim", "etiket": "Referans:", "secenekler": ["Genişlik (px)", "Yükseklik (px)", "Yüzde (%)"]},
            {"id": "deger", "tip": "metin", "etiket": "Değer:", "varsayilan": "512"},
            {"id": "cikti", "tip": "metin", "etiket": "Çıktı Adı:", "varsayilan": "Boyutlandirilmis"},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("HATA: Klasör veya dosya seçilmedi!")
            val = guvenli_float(d["deger"], 0.0)
            if val <= 0:
                return self.log("HATA: Geçerli bir pozitif sayı girin!")

            secilen = d["klasor"]
            ana_dizin = os.path.dirname(secilen) if os.path.isfile(secilen) else secilen
            yg = int(val) if "Genişlik" in d["tip"] else None
            yy = int(val) if "Yükseklik" in d["tip"] else None
            yz = (val / 100.0) if "Yüzde" in d["tip"] else None
            cikis = motor.guvenli_cikti_klasoru(secilen, ozel_alt_ad=d["cikti"] or "Boyutlandirilmis")
            self.arka_planda_calistir(lambda: motor.resimleri_orantili_boyutlandir(secilen, cikis, yg, yy, yz, self.log))
        AyarPopup("Boyutlandır", alanlar, baslat).open()

    def menu_9_gif_yap(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Klasör:"},
            {"id": "ad", "tip": "metin", "etiket": "GIF Adı:", "varsayilan": "animasyon"},
            {"id": "ms", "tip": "metin", "etiket": "Hız (ms):", "varsayilan": "100"},
            {"id": "dongu", "tip": "secim", "etiket": "Döngü:", "secenekler": ["Evet", "Hayır"]},
        ]

        def baslat(d):
            if not d["klasor"]:
                return self.log("HATA: Klasör seçilmedi!")
            hiz_ms = max(10, guvenli_int(d["ms"], 100))
            self.arka_planda_calistir(
                lambda: motor.toplu_resimden_gif_uret(d["klasor"], d["ad"], hiz_ms, d["dongu"] == "Evet", self.log)
            )

        popup = AyarPopup("GIF Üret", alanlar, baslat)
        btn_onizle = Button(text="Önizle", background_color=(0.20, 0.48, 0.78, 1), bold=True)

        def _gif_onizle(*a):
            klasor = popup.degerler.get("klasor")
            if not klasor or not os.path.exists(klasor):
                return self.log("Önizleme için önce bir klasör seçin!")

            dosyalar = [f for f in os.listdir(klasor) if f.lower().endswith(motor.DESTEKLENEN_RESIMLER)]
            if not dosyalar:
                return self.log("UYARI: Klasörde önizlenecek resim bulunamadı!")

            dosyalar.sort(key=lambda m: [int(c) if c.isdigit() else c.lower() for c in __import__("re").split(r"(\d+)", m)])
            hiz_ms = max(10, guvenli_int(popup.widgetlar["ms"].text, 100))

            kareler_rgba = []
            for d_adi in dosyalar:
                yol = os.path.join(klasor, d_adi)
                img = motor.cv2_oku_guvenli(yol, motor.cv2.IMREAD_UNCHANGED)
                if img is None:
                    continue
                if img.ndim == 2:
                    img = motor.cv2.cvtColor(img, motor.cv2.COLOR_GRAY2BGRA)
                elif img.ndim == 3 and img.shape[2] == 3:
                    img = motor.cv2.cvtColor(img, motor.cv2.COLOR_BGR2BGRA)

                h, w = img.shape[:2]
                if max(h, w) > 512:
                    olcek = 512.0 / float(max(h, w))
                    img = motor.cv2.resize(img, (max(16, int(w * olcek)), max(16, int(h * olcek))), interpolation=motor.cv2.INTER_AREA)

                rgba = motor.cv2.cvtColor(img, motor.cv2.COLOR_BGRA2RGBA)
                rgba = motor.cv2.flip(rgba, 0)
                kareler_rgba.append(rgba)

            if kareler_rgba:
                AnimasyonOnizlemePopup(kareler_rgba, baslangic_ms=hiz_ms).open()
            else:
                self.log("Önizleme kareleri okunamadı.")

        btn_onizle.bind(on_release=_gif_onizle)
        popup.alt_cubuk.add_widget(btn_onizle)
        popup.open()

    def menu_10_kanvas(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor_veya_dosya", "etiket": "Klasör/Dosya:", "filtre": ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"]},
            {"id": "boyut", "tip": "metin", "etiket": "Boyut (G,Y):", "varsayilan": "1080,1920"},
            {"id": "hiza", "tip": "secim", "etiket": "Hiza:", "secenekler": ["5-Merkez", "1-SolÜst", "2-OrtaÜst", "3-SağÜst", "4-SolOrta", "6-SağOrta", "7-SolAlt", "8-OrtaAlt", "9-SağAlt"]},
            {"id": "dolgu", "tip": "secim", "etiket": "Dolgu:", "secenekler": ["Şeffaf", "Düz Renk", "Kenar Uzat", "Kenar Yansıt"]},
            {"id": "renk", "tip": "renk", "etiket": "Renk:"},
            {"id": "cikti", "tip": "metin", "etiket": "Çıktı Adı:", "varsayilan": "Genisletilmis_Kanvas"},
        ]
        def _parametre_coz(boyut_str, hiza_str, dolgu_str, renk_rgb):
            parcalar = [int(x.strip()) for x in boyut_str.split(",")]
            if len(parcalar) != 2 or parcalar[0] <= 0 or parcalar[1] <= 0:
                raise ValueError
            hw, hh = parcalar[0], parcalar[1]
            hiza = int(hiza_str[0])
            dtip = "uzat" if "Uzat" in dolgu_str else ("yansit" if "Yansıt" in dolgu_str else "sabit")
            r, g, b = renk_rgb
            bgra = (b, g, r, 255) if dolgu_str == "Düz Renk" else (0, 0, 0, 0)
            return hw, hh, hiza, dtip, bgra

        def baslat(d):
            if not d["klasor"]: return self.log("HATA: Klasör veya dosya seçilmedi!")
            try:
                hw, hh, hiza, dtip, bgra = _parametre_coz(d["boyut"], d["hiza"], d["dolgu"], d["renk"])
            except Exception:
                return self.log("HATA: Boyut 'Genişlik,Yükseklik' formatında olmalıdır (Örn: 1080,1920)!")

            secilen = d["klasor"]
            ana_dizin = os.path.dirname(secilen) if os.path.isfile(secilen) else secilen
            cikis = motor.guvenli_cikti_klasoru(secilen, ozel_alt_ad=d["cikti"] or "Genisletilmis_Kanvas")
            self.arka_planda_calistir(lambda: motor.tuval_boyutunu_genislet_gelismis(secilen, cikis, "hedef_boyut", None, hw, hh, hiza, dtip, bgra, self.log))

        popup = AyarPopup("Kanvas Genişlet", alanlar, baslat)
        btn_onizle = Button(text="Önizle", background_color=(0.20, 0.48, 0.78, 1), bold=True)

        def _kanvas_onizle(*a):
            secilen = popup.degerler.get("klasor")
            if not secilen: return self.log("Önizleme için önce bir klasör veya dosya seçin!")
            try:
                hw, hh, hiza, dtip, bgra = _parametre_coz(
                    popup.widgetlar["boyut"].text,
                    popup.widgetlar["hiza"].text,
                    popup.widgetlar["dolgu"].text,
                    popup.degerler.get("renk", (255, 255, 255))
                )
            except Exception:
                return self.log("HATA: Geçersiz boyut formatı! (Örn: 1080,1920)")

            def _islem(img):
                h, w = img.shape[:2]
                fw, fh = max(0, hw - w), max(0, hh - h)
                sol = 0 if hiza in (1, 4, 7) else (fw // 2 if hiza in (2, 5, 8) else fw)
                sag = fw - sol
                ust = 0 if hiza in (1, 2, 3) else (fh // 2 if hiza in (4, 5, 6) else fh)
                alt = fh - ust
                b_type = motor.cv2.BORDER_REPLICATE if dtip == "uzat" else (motor.cv2.BORDER_REFLECT_101 if dtip == "yansit" else motor.cv2.BORDER_CONSTANT)
                genis = motor.cv2.copyMakeBorder(img, ust, alt, sol, sag, borderType=b_type, value=bgra)
                return genis, f"({popup.widgetlar['hiza'].text})"

            TekResimOnizlemePopup("Kanvas Genişletme Önizleme", secilen, _islem).open()

        btn_onizle.bind(on_release=_kanvas_onizle)
        popup.alt_cubuk.add_widget(btn_onizle)
        popup.open()

    def menu_11_renk(self):
        RenkSeciciPopup(
            on_renk_secildi=lambda rgb: self.log(f"Renk -> RGB: {rgb} | HEX: {motor.rgb_to_hex(rgb)}")
        ).open()

    def menu_12_video(self):
        alanlar = [
            {"id": "video", "tip": "dosya", "etiket": "Video Seç:", "filtre": ["*.mp4", "*.avi", "*.mov", "*.mkv", "*.webm"]},
            {"id": "mod", "tip": "secim", "etiket": "Çıkarma Modu:", "secenekler": [
                "1-Tüm Kareleri Al",
                "2-Saniyede X Kare (FPS)",
                "3-Her X Saniyede 1 Al",
                "4-Her N Karede 1 Al"
            ]},
            {"id": "deger", "tip": "metin", "etiket": "Değer (X / N):", "varsayilan": "2"},
            {"id": "cikti", "tip": "metin", "etiket": "Klasör Adı:", "varsayilan": ""},
        ]
        def baslat(d):
            if not d["video"]:
                return self.log("HATA: Video seçilmedi!")
            ad, _ = os.path.splitext(os.path.basename(d["video"]))
            klasor_adi = d["cikti"] if d["cikti"] else f"{ad}_kareleri"
            cikis = os.path.join(os.path.dirname(d["video"]), klasor_adi)

            if d["mod"].startswith("1"):
                secilen_mod = "tum"
            elif d["mod"].startswith("2"):
                secilen_mod = "fps"
            elif d["mod"].startswith("3"):
                secilen_mod = "saniye"
            else:
                secilen_mod = "adim"

            val = max(0.1, guvenli_float(d["deger"], 1.0))
            self.arka_planda_calistir(lambda: motor.videoyu_png_karelerine_ayir(d["video"], cikis, secilen_mod, val, self.log))
        AyarPopup("Video -> PNG Kareleri", alanlar, baslat).open()

    def menu_13_bolgesel_anim(self):
        DosyaSeciciPopup(
            secim_modu="dosya",
            filtre=["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"],
            on_secim=self._menu_13_bolge_sec
        ).open()

    def _menu_13_bolge_sec(self, resim_yolu):
        CokluBolgeSeciciPopup(
            resim_yolu,
            on_tamam=lambda bolgeler: self._menu_13_ayar_ac(resim_yolu, bolgeler)
        ).open()

    def _menu_13_ayar_ac(self, resim_yolu, bolgeler):
        bolge_satir_renkleri = [
            (0.12, 0.32, 0.20, 0.95),
            (0.12, 0.25, 0.38, 0.95),
            (0.35, 0.31, 0.12, 0.95),
            (0.36, 0.14, 0.25, 0.95),
            (0.29, 0.15, 0.36, 0.95),
        ]

        alanlar = [
            {"id": "kare_sayisi", "tip": "metin", "etiket": "Toplam Kare:", "varsayilan": "8"},
            {"id": "cikti", "tip": "metin", "etiket": "Klasör Adı:", "varsayilan": ""},
        ]
        for idx, b_veri in enumerate(bolgeler, 1):
            ton = bolge_satir_renkleri[(idx - 1) % len(bolge_satir_renkleri)]
            elle_kok_var = len(b_veri.get("kok_cizgi", [])) >= 2

            alanlar.append(
                {"id": f"tip_{idx}", "tip": "secim", "etiket": f"#{idx} Hareket:", "secenekler": ["3-Kombine Yüzme", "1-Salınım/Dalga", "2-Uzama/Kısalma"], "renk_tonu": ton}
            )
            if not elle_kok_var:
                alanlar.append(
                    {"id": f"kok_{idx}", "tip": "secim", "etiket": f"#{idx} Sabit Kök:", "secenekler": ["1-Sol Sabit", "2-Sağ Sabit", "3-Üst Sabit", "4-Alt Sabit"], "renk_tonu": ton}
                )
            alanlar.extend([
                {"id": f"genlik_{idx}", "tip": "metin", "etiket": f"#{idx} Esneme (px):", "varsayilan": "20", "renk_tonu": ton},
                {"id": f"dalga_{idx}", "tip": "secim", "etiket": f"#{idx} Kıvrım:", "secenekler": ["1-Hafif Kıvrım", "0-Düz Salınım", "2-S-Dalga"], "renk_tonu": ton},
            ])
            if idx > 1:
                alanlar.append(
                    {"id": f"zit_{idx}", "tip": "secim", "etiket": f"#{idx} Yön Fazı:", "secenekler": ["Aynı Yön", "Ters (Zıt) Yön"], "renk_tonu": ton}
                )

        def ayar_sozlugu_topla(kaynak_dict):
            import math
            kok_map = {"1": "sol", "2": "sag", "3": "ust", "4": "alt"}
            liste = []
            for idx, b_veri in enumerate(bolgeler, 1):
                elle_kok_var = len(b_veri.get("kok_cizgi", [])) >= 2
                kok_yonu = "elle" if elle_kok_var else kok_map.get(kaynak_dict.get(f"kok_{idx}", "1")[0], "sol")
                liste.append({
                    "rect": b_veri["rect"],
                    "noktalar": b_veri.get("noktalar", []),
                    "kok_cizgi": b_veri.get("kok_cizgi", []),
                    "hareket_tipi": kaynak_dict[f"tip_{idx}"][0],
                    "kok_yonu": kok_yonu,
                    "genlik_px": guvenli_int(kaynak_dict[f"genlik_{idx}"], 20),
                    "dalga_sayisi": float(kaynak_dict[f"dalga_{idx}"][0]),
                    "faz_farki": math.pi if (idx > 1 and kaynak_dict.get(f"zit_{idx}", "").startswith("Ters")) else 0.0
                })
            return liste

        def baslat(d):
            bolge_ayarlari = ayar_sozlugu_topla(d)
            ad, _ = os.path.splitext(os.path.basename(resim_yolu))
            klasor_adi = d["cikti"] if d["cikti"] else f"{ad}_coklu_anim"
            cikis = os.path.join(os.path.dirname(resim_yolu), klasor_adi)
            kare_sayisi = max(2, guvenli_int(d["kare_sayisi"], 8))

            self.arka_planda_calistir(
                lambda: motor.coklu_bolgesel_animasyon_uret(resim_yolu, cikis, bolge_ayarlari, kare_sayisi, self.log)
            )

        popup = AyarPopup(f"Bölge Ayarları ({len(bolgeler)} Bölge)", alanlar, baslat)
        btn_onizle = Button(text="Önizle (Oynat)", background_color=(0.20, 0.48, 0.78, 1), bold=True)

        def _canli_animasyon_onizle(*a):
            anlik_veriler = dict(popup.degerler)
            for k, w in popup.widgetlar.items():
                anlik_veriler[k] = w.text.strip()

            bolge_ayarlari = ayar_sozlugu_topla(anlik_veriler)
            kare_sayisi = max(2, guvenli_int(anlik_veriler.get("kare_sayisi"), 8))
            kareler = motor.coklu_bolgesel_animasyon_onizleme_uret(resim_yolu, bolge_ayarlari, kare_sayisi)
            if kareler:
                AnimasyonOnizlemePopup(kareler).open()
            else:
                self.log("Önizleme kareleri oluşturulamadı.")

        btn_onizle.bind(on_release=_canli_animasyon_onizle)
        popup.alt_cubuk.add_widget(btn_onizle)
        popup.open()

    def menu_14_manuel_hizala(self):
        DosyaSeciciPopup(
            secim_modu="klasor_veya_dosya",
            filtre=["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"],
            on_secim=lambda yol: ManuelHizalamaPopup(yol, log_cb=self.log).open()
        ).open()

    def menu_15_seffaf_silgi(self):
        DosyaSeciciPopup(
            secim_modu="klasor_veya_dosya",
            filtre=["*.png", "*.webp"],
            on_secim=lambda yol: SeffafSilgiPopup(yol, log_cb=self.log).open()
        ).open()

    def menu_16_seffaf_boyama(self):
        secim_pop = Popup(
            title="Şeffaf Çizim & Boyama",
            size_hint=(0.75 if Window.width > Window.height else 0.88, None),
            height="230dp"
        )
        kutu = BoxLayout(orientation="vertical", padding=10, spacing=8)

        lbl = Label(text="Nasıl devam etmek istersiniz?", size_hint_y=None, height="28dp", font_size="13.5sp", bold=True)
        kutu.add_widget(lbl)

        btn_mevcut = Button(
            text="Mevcut Resimleri / Dosyayı Düzenle",
            size_hint_y=None, height="42dp",
            font_size="13sp", bold=True,
            background_color=(0.20, 0.55, 0.75, 1)
        )
        btn_yeni = Button(
            text="+ Yeni Boş Tuval Oluştur",
            size_hint_y=None, height="42dp",
            font_size="13sp", bold=True,
            background_color=(0.15, 0.65, 0.35, 1)
        )
        btn_iptal = Button(
            text="İptal",
            size_hint_y=None, height="36dp",
            font_size="12.5sp",
            background_color=(0.60, 0.25, 0.25, 1)
        )

        def _mevcut_secildi(*a):
            secim_pop.dismiss()
            DosyaSeciciPopup(
                secim_modu="klasor_veya_dosya",
                filtre=["*.png", "*.webp", "*.jpg", "*.jpeg"],
                on_secim=lambda yol: SeffafBoyamaPopup(yol, log_cb=self.log, yeni_tuval_baslat=False).open()
            ).open()

        def _yeni_secildi(*a):
            secim_pop.dismiss()
            DosyaSeciciPopup(
                secim_modu="klasor",
                on_secim=lambda yol: SeffafBoyamaPopup(yol, log_cb=self.log, yeni_tuval_baslat=True).open()
            ).open()

        btn_mevcut.bind(on_release=_mevcut_secildi)
        btn_yeni.bind(on_release=_yeni_secildi)
        btn_iptal.bind(on_release=lambda *a: secim_pop.dismiss())

        kutu.add_widget(btn_mevcut)
        kutu.add_widget(btn_yeni)
        kutu.add_widget(btn_iptal)
        secim_pop.content = kutu
        secim_pop.open()

    def menu_17_video_duzenle(self):
        DosyaSeciciPopup(
            secim_modu="dosya",
            filtre=["*.mp4", "*.avi", "*.mov", "*.mkv", "*.webm"],
            on_secim=lambda yol: VideoDuzenlePopup(
                yol, log_cb=self.log, arka_plan_cb=self.arka_planda_calistir
            ).open()
        ).open()

if __name__ == "__main__":
    MedyaStudyosuApp().run()
