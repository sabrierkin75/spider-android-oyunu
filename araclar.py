import os
import re
from PIL import Image as PILImage, ImageOps
from kivy.utils import platform
from kivy.clock import Clock
from kivy.graphics import PushMatrix, PopMatrix, Rotate, Color, Rectangle, Line
from kivy.graphics.texture import Texture
from kivy.uix.widget import Widget
from kivy.uix.popup import Popup
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput
from kivy.uix.image import Image as KivyImage

from motor import rgb_to_hex

BASLANGIC_DIZINI = "/storage/emulated/0/" if platform == "android" else os.getcwd()


def android_izinlerini_iste(log_cb=print):
    """Hem Pydroid 3'te hatasız çalışır hem de gerçek APK'da tüm dosya izinlerini ister."""
    if platform != "android":
        return
    try:
        from jnius import autoclass
        Build_VERSION = autoclass("android.os.Build$VERSION")
        sdk = Build_VERSION.SDK_INT

        # 1. Standart veya Android 13+ Medya İzinlerini İste (Pydroid 3'te sessizce atlanır)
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

        # 2. Android 11+ (API 30+) Tüm Dosyalara Erişim Ayar Ekranını Aç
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
    """Klasör veya dosyaları farklı renkli (zebra) satırlarla listeleyen dokunmatik seçici."""
    def __init__(self, secim_modu="klasor", filtre=None, on_secim=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Klasör Seçin" if secim_modu == "klasor" else "Dosya Seçin"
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
        self.secili_dosya = yol
        for b in self.dosya_butonlari:
            b.background_color = (0.15, 0.55, 0.30, 1) if b == secilen_btn else b.orig_color

    def _onayla(self, *args):
        if self.secim_modu == "klasor":
            if self.on_secim:
                self.on_secim(self.mevcut_yol)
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
    """Damlalık + RGB Sürgü + HEX girişini tek pencerede sunan renk seçici."""
    def __init__(self, on_renk_secildi=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Renk Seçici"
        self.size_hint = (0.96, 0.94)
        self.on_renk_secildi = on_renk_secildi
        self.secilen_rgb = (255, 255, 255)

        self.ana = BoxLayout(orientation="vertical", spacing=6, padding=8)

        self.onizleme_btn = Button(
            text="RGB: 255,255,255 | #FFFFFF",
            size_hint_y=None, height="48dp",
            background_normal="", background_color=(1, 1, 1, 1),
            color=(0, 0, 0, 1), bold=True
        )
        self.ana.add_widget(self.onizleme_btn)

        surgu_alani = GridLayout(cols=2, size_hint_y=None, height="115dp", spacing=4)
        self.sliders = {}
        for ad, idx, renk in [("Kırmızı (R):", 0, (1, 0.3, 0.3, 1)), ("Yeşil (G):", 1, (0.3, 1, 0.4, 1)), ("Mavi (B):", 2, (0.3, 0.6, 1, 1))]:
            lbl = Label(text=ad, size_hint_x=0.35, color=renk, bold=True)
            sld = Slider(min=0, max=255, value=255, step=1)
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
            text="Resimden renk almak için 'Resimden Seç' butonuna dokunun.",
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

    def _surguden_guncelle(self, *args):
        r = int(self.sliders[0].value)
        g = int(self.sliders[1].value)
        b = int(self.sliders[2].value)
        self._rengi_ayarla((r, g, b), surgu_guncelle=False)

    def _rengi_ayarla(self, rgb, surgu_guncelle=True):
        self.secilen_rgb = rgb
        r, g, b = rgb
        if surgu_guncelle:
            self.sliders[0].value = r
            self.sliders[1].value = g
            self.sliders[2].value = b
        hex_k = rgb_to_hex(rgb)
        parlak = (r * 299 + g * 587 + b * 114) / 1000 > 128
        self.onizleme_btn.background_color = (r / 255.0, g / 255.0, b / 255.0, 1)
        self.onizleme_btn.color = (0, 0, 0, 1) if parlak else (1, 1, 1, 1)
        self.onizleme_btn.text = f"RGB: {r},{g},{b} | {hex_k}"

    def _koddan_uygula(self, *args):
        metin = self.kod_input.text.replace("#", "").strip()
        try:
            if len(metin) == 6 and "," not in metin:
                rgb = (int(metin[0:2], 16), int(metin[2:4], 16), int(metin[4:6], 16))
            else:
                r, g, b = map(int, metin.split(","))
                rgb = (r, g, b)
            if all(0 <= c <= 255 for c in rgb):
                self._rengi_ayarla(rgb)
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
            damlalik = DokunmatikResimDamlalik(pil_img, self._rengi_ayarla)
            self.resim_kutusu.add_widget(damlalik)
        except Exception as e:
            self.resim_kutusu.clear_widgets()
            err = Label(text=f"Resim yüklenemedi: {e}", halign="center")
            err.bind(width=lambda inst, val: setattr(inst, "text_size", (val - 20, None)))
            self.resim_kutusu.add_widget(err)

    def _onayla(self, *args):
        if self.on_renk_secildi:
            self.on_renk_secildi(self.secilen_rgb)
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

        self.secim_modu = "serbest"  # "serbest", "kutu", "kok"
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
            # Eğer henüz eklenmemiş aktif bir kutu/serbest bölge varsa, çizilen sabit kökü ona sakla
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
            self.on_tamam(secilenler)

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
            # 1. Koyu Tuval Arka Planı
            Color(0.11, 0.11, 0.13, 1.0)
            Rectangle(pos=(gx, gy), size=(gw, gh))

            # 2. Hayalet Önceki Kare (Referans Gölge)
            if self.hayalet_tex and self.hayalet_opaklik > 0.01:
                Color(0.4, 0.85, 1.0, self.hayalet_opaklik)
                Rectangle(pos=(gx, gy), size=(gw, gh), texture=self.hayalet_tex)

            # 3. Aktif Kaydırılan ve Döndürülen Kare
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

            # 4. Sanal Izgara
            if self.izgara_bolum > 1:
                Color(1.0, 1.0, 1.0, 0.20)
                adim_x = gw / float(self.izgara_bolum)
                adim_y = gh / float(self.izgara_bolum)
                for i in range(1, self.izgara_bolum):
                    Line(points=[gx + i * adim_x, gy, gx + i * adim_x, gy + gh], width=1)
                    Line(points=[gx, gy + i * adim_y, gx + gw, gy + i * adim_y], width=1)

            # 5. Merkez Artısı ve Dış Çerçeve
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
    """Klasördeki kareleri tek tek sanal ızgara, döndürme, hayalet katman ve canlı önizleme ile hizalayan pencere."""
    def __init__(self, kaynak_klasor, log_cb=print, **kwargs):
        super().__init__(**kwargs)
        self.title = "Manuel Kare Hizalayıcı & Döndürücü"
        self.size_hint = (0.98, 0.96)
        self.kaynak_klasor = kaynak_klasor
        self.cikis_klasor = f"{kaynak_klasor}_hizali"
        self.log_cb = log_cb

        uzantilar = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')
        try:
            ham_liste = os.listdir(kaynak_klasor)
        except Exception as e:
            ham_liste = []
            self.log_cb(f"Klasör okuma hatası: {e}")

        dosyalar = [f for f in ham_liste if f.lower().endswith(uzantilar)]
        dosyalar.sort(key=lambda m: [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', m)])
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
        self.kaynak_klasor = kaynak_klasor
        self.log_cb = log_cb

        uzantilar = ('.png', '.webp')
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
    """Şeffaf PNG üzerinde damlalıkla renk alma, fırçayla boyama ve kapalı boşluk doldurma tuvali."""
    def __init__(self, renk_degisti_cb=None, **kwargs):
        super().__init__(**kwargs)
        self.renk_degisti_cb = renk_degisti_cb
        self.pil_img = None
        self.orijinal_pil = None
        self.gecmis = []
        self.tex = None
        self.dama_tex = None
        self.resim_w = 100
        self.resim_h = 100

        self.mod = "damlalik"  # "damlalik", "firca", "kova", "kaydir"
        self.aktif_renk = (255, 0, 0, 255)
        self.firca_yaricap = 12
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

    def _gecmise_ekle(self):
        if len(self.gecmis) >= 15:
            self.gecmis.pop(0)
        self.gecmis.append(self.pil_img.copy())

    def _renk_al(self, pt):
        if self.pil_img is None:
            return
        r, g, b, a = self.pil_img.getpixel(pt)
        if a > 10:  # Şeffaf olmayan alandan renk al
            self.aktif_renk = (r, g, b, 255)
            if self.renk_degisti_cb:
                self.renk_degisti_cb(self.aktif_renk)

    def _firca_ciz(self, p1, p2):
        if self.pil_img is None:
            return
        from PIL import ImageDraw
        cizim = ImageDraw.Draw(self.pil_img)
        cap = max(1, int(self.firca_yaricap))
        cizim.line([p1, p2], fill=self.aktif_renk, width=cap * 2)
        cizim.ellipse([p2[0] - cap, p2[1] - cap, p2[0] + cap, p2[1] + cap], fill=self.aktif_renk)
        self._doku_guncelle()

    def _kova_doldur(self, pt):
        if self.pil_img is None:
            return
        from PIL import ImageDraw
        self._gecmise_ekle()
        ImageDraw.floodfill(self.pil_img, pt, self.aktif_renk, thresh=25)
        self._doku_guncelle()

    def geri_al(self):
        if self.gecmis:
            self.pil_img = self.gecmis.pop()
            self._doku_guncelle()

    def sifirla(self):
        if self.orijinal_pil is not None:
            self._gecmise_ekle()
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

            pt = self._ekrandan_resme(touch.pos)
            if not pt:
                return True

            if self.mod == "damlalik":
                self._renk_al(pt)
                return True
            elif self.mod == "kova":
                self._kova_doldur(pt)
                return True
            elif self.mod == "firca":
                self._imlec_pos = touch.pos
                self._gecmise_ekle()
                self._son_nokta = pt
                self._firca_ciz(pt, pt)
                return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self.mod == "kaydir" and self._son_ekran_pos is not None:
            self.pan_x += touch.pos[0] - self._son_ekran_pos[0]
            self.pan_y += touch.pos[1] - self._son_ekran_pos[1]
            self._son_ekran_pos = touch.pos
            self._ciz()
            return True

        if self.collide_point(*touch.pos) and self.pil_img is not None:
            pt = self._ekrandan_resme(touch.pos)
            if not pt:
                return True
            if self.mod == "damlalik":
                self._renk_al(pt)
                return True
            elif self.mod == "firca" and self._son_nokta is not None:
                self._imlec_pos = touch.pos
                self._firca_ciz(self._son_nokta, pt)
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

            if self._imlec_pos and self.mod == "firca":
                r, g, b, _ = self.aktif_renk
                Color(r / 255.0, g / 255.0, b / 255.0, 0.95)
                Line(circle=(self._imlec_pos[0], self._imlec_pos[1], self.firca_yaricap * oran), width=2.0)


class SeffafBoyamaPopup(Popup):
    """Resimden renk alıp şeffaf boşlukları fırça veya kovayla dolduran pencere."""
    def __init__(self, kaynak_klasor, log_cb=print, **kwargs):
        super().__init__(**kwargs)
        self.title = "Şeffaf Resim Boyama & Boşluk Doldurucu"
        self.size_hint = (0.98, 0.96)
        self.kaynak_klasor = kaynak_klasor
        self.log_cb = log_cb

        uzantilar = ('.png', '.webp')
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

        ust_bar = BoxLayout(size_hint_y=None, height="30dp", spacing=6)
        self.ust_lbl = Label(text="", size_hint_x=0.68, font_size="12sp", bold=True, halign="left")
        self.ust_lbl.bind(width=lambda inst, val: setattr(inst, "text_size", (val - 8, None)))

        self.renk_onizleme = Button(
            text="Seçili Renk", size_hint_x=0.32, font_size="11sp", bold=True,
            background_normal="", background_color=(1, 0, 0, 1)
        )
        ust_bar.add_widget(self.ust_lbl)
        ust_bar.add_widget(self.renk_onizleme)
        ana.add_widget(ust_bar)

        mod_bar = BoxLayout(size_hint_y=None, height="38dp", spacing=3)
        self.btn_damlalik = Button(text="Renk Al", size_hint_x=0.21, font_size="11.5sp", bold=True, background_color=(0.20, 0.65, 0.45, 1))
        self.btn_firca = Button(text="Fırça", size_hint_x=0.19, font_size="11.5sp", bold=True, background_color=(0.25, 0.30, 0.35, 1))
        self.btn_kova = Button(text="Doldur", size_hint_x=0.20, font_size="11.5sp", bold=True, background_color=(0.25, 0.30, 0.35, 1))
        self.btn_kaydir = Button(text="Kaydır", size_hint_x=0.20, font_size="11.5sp", bold=True, background_color=(0.25, 0.30, 0.35, 1))
        btn_geri = Button(text="Geri Al", size_hint_x=0.20, font_size="11.5sp", background_color=(0.45, 0.35, 0.55, 1))

        self.btn_damlalik.bind(on_release=lambda *a: self._mod_sec("damlalik"))
        self.btn_firca.bind(on_release=lambda *a: self._mod_sec("firca"))
        self.btn_kova.bind(on_release=lambda *a: self._mod_sec("kova"))
        self.btn_kaydir.bind(on_release=lambda *a: self._mod_sec("kaydir"))
        btn_geri.bind(on_release=lambda *a: self.tuval.geri_al())

        mod_bar.add_widget(self.btn_damlalik)
        mod_bar.add_widget(self.btn_firca)
        mod_bar.add_widget(self.btn_kova)
        mod_bar.add_widget(self.btn_kaydir)
        mod_bar.add_widget(btn_geri)
        ana.add_widget(mod_bar)

        surgu_bar = BoxLayout(size_hint_y=None, height="36dp", spacing=4)
        self.firca_lbl = Label(text="Çap: 12", size_hint_x=0.18, font_size="11.5sp", bold=True)
        self.firca_sld = Slider(min=1, max=60, value=12, step=1, size_hint_x=0.32)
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
        self.tuval = BoyamaTuvali(renk_degisti_cb=self._renk_guncelle)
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
            self.ust_lbl.text = "Klasörde PNG/WEBP bulunamadı!"

    def _renk_guncelle(self, rgba):
        r, g, b, _ = rgba
        self.renk_onizleme.background_color = (r / 255.0, g / 255.0, b / 255.0, 1)
        parlak = (r * 299 + g * 587 + b * 114) / 1000 > 128
        self.renk_onizleme.color = (0, 0, 0, 1) if parlak else (1, 1, 1, 1)
        self.renk_onizleme.text = f"RGB({r},{g},{b})"

    def _mod_sec(self, yeni_mod):
        self.tuval.mod = yeni_mod
        pasif = (0.25, 0.30, 0.35, 1)
        self.btn_damlalik.background_color = (0.20, 0.65, 0.45, 1) if yeni_mod == "damlalik" else pasif
        self.btn_firca.background_color = (0.85, 0.45, 0.15, 1) if yeni_mod == "firca" else pasif
        self.btn_kova.background_color = (0.25, 0.50, 0.85, 1) if yeni_mod == "kova" else pasif
        self.btn_kaydir.background_color = (0.45, 0.45, 0.55, 1) if yeni_mod == "kaydir" else pasif

    def _firca_degistir(self, inst, val):
        cap = int(val)
        self.tuval.firca_yaricap = cap
        self.firca_lbl.text = f"Çap: {cap}"

    def _zoom_degistir(self, inst, val):
        z = round(float(val), 2)
        self.tuval.zoom_ayarla(z)
        self.zoom_lbl.text = f"Zoom: {z:.1f}x"

    def _kare_goster(self):
        if self.indeks >= len(self.dosyalar):
            self.log_cb("TAMAMLANDI! Tüm görseller boyandı.")
            self.dismiss()
            return
        ad = self.dosyalar[self.indeks]
        yol = os.path.join(self.kaynak_klasor, ad)
        self.ust_lbl.text = f"[{self.indeks + 1}/{len(self.dosyalar)}] {ad}"
        self.zoom_sld.value = 1.0
        self._mod_sec("damlalik")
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
                self.log_cb(f" — Boyandı ve kaydedildi: {os.path.basename(hedef)}")
            except Exception as e:
                self.log_cb(f" — Kayıt hatası ({ad}): {e}")
        else:
            self.log_cb(f" — Atlandı: {ad}")

        self.indeks += 1
        self._kare_goster()

