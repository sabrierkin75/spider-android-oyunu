import os
from PIL import Image as PILImage
from kivy.utils import platform
from kivy.graphics.texture import Texture
from kivy.uix.popup import Popup
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput
from kivy.uix.image import Image as KivyImage
from kivy.graphics import Color, Rectangle, Line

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
                
                # Pydroid 3 veya Gerçek APK aktif penceresini bul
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

from kivy.uix.scrollview import ScrollView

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
            (0.18, 0.23, 0.30, 1),  # Koyu Mavi-Gri
            (0.24, 0.21, 0.31, 1),  # Koyu Mor-Gri
            (0.17, 0.26, 0.25, 1),  # Koyu Yeşil-Gri
            (0.27, 0.23, 0.19, 1),  # Koyu Kehribar-Gri
        ]

        # 0. Üst Dizine Çık Satırı (Başlangıç dizininin üstüne çıkmayı engeller)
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
        # Klasör satırları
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
        # Dosya satırları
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
        self.pil_img = pil_img.convert("RGB")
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
        except:
            pass

    def _resim_ac(self, *args):
        DosyaSeciciPopup(
            secim_modu="dosya",
            filtre=["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"],
            on_secim=self._resmi_yukle
        ).open()

    def _resmi_yukle(self, yol):
        try:
            pil_img = PILImage.open(yol)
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
    """Kivy içinde parmakla birden fazla dikdörtgen bölge çizip orijinal piksel koordinatlarını çıkaran tuval."""
    def __init__(self, pil_img, bilgi_cb=None, **kwargs):
        super().__init__(**kwargs)
        self.pil_img = pil_img.convert("RGBA")
        self.bilgi_cb = bilgi_cb
        self.allow_stretch = True
        self.keep_ratio = True

        w, h = self.pil_img.size
        tex = Texture.create(size=(w, h), colorfmt="rgba")
        tex.blit_buffer(self.pil_img.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
        tex.flip_vertical()
        self.texture = tex

        self.bolgeler = []
        self.aktif_kutu = None  # (x1, y1, x2, y2) ekran koordinatı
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
        px = int(rel_x * pw)
        py = int((1.0 - rel_y) * ph)
        return (px, py)

    def _resimden_ekrana(self, rx, ry):
        nw, nh = self.norm_image_size
        pw, ph = self.pil_img.size
        img_x = self.center_x - nw / 2.0
        img_y = self.center_y - nh / 2.0
        sx = img_x + (rx / float(pw)) * nw
        sy = img_y + (1.0 - (ry / float(ph))) * nh
        return (sx, sy)

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            pt = self._ekrandan_resme(touch.pos)
            if pt:
                self.aktif_kutu = [pt[0], pt[1], pt[0], pt[1]]
                self._ciz()
                return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self.aktif_kutu is not None and self.collide_point(*touch.pos):
            pt = self._ekrandan_resme(touch.pos)
            if pt:
                self.aktif_kutu[2], self.aktif_kutu[3] = pt[0], pt[1]
                self._ciz()
                return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if self.aktif_kutu is not None:
            self._ciz()
            return True
        return super().on_touch_up(touch)

    def bolge_ekle(self):
        if not self.aktif_kutu:
            return False
        x1, y1, x2, y2 = self.aktif_kutu
        rx, ry = min(x1, x2), min(y1, y2)
        rw, rh = abs(x2 - x1), abs(y2 - y1)
        if rw < 5 or rh < 5:
            return False
        self.bolgeler.append((rx, ry, rw, rh))
        self.aktif_kutu = None
        self._ciz()
        if self.bilgi_cb:
            self.bilgi_cb(f"Kayıtlı Bölge: {len(self.bolgeler)} adet")
        return True

    def son_sil(self):
        if self.aktif_kutu is not None:
            self.aktif_kutu = None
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
            for idx, (rx, ry, rw, rh) in enumerate(self.bolgeler):
                r, g, b = self.renkler[idx % len(self.renkler)]
                p1 = self._resimden_ekrana(rx, ry + rh)
                p2 = self._resimden_ekrana(rx + rw, ry)
                w_ekran, h_ekran = p2[0] - p1[0], p2[1] - p1[1]
                Color(r, g, b, 0.25)
                Rectangle(pos=p1, size=(w_ekran, h_ekran))
                Color(r, g, b, 1.0)
                Line(rectangle=(p1[0], p1[1], w_ekran, h_ekran), width=2)

            if self.aktif_kutu:
                x1, y1, x2, y2 = self.aktif_kutu
                rx, ry = min(x1, x2), min(y1, y2)
                rw, rh = abs(x2 - x1), abs(y2 - y1)
                if rw > 2 and rh > 2:
                    p1 = self._resimden_ekrana(rx, ry + rh)
                    p2 = self._resimden_ekrana(rx + rw, ry)
                    w_ekran, h_ekran = p2[0] - p1[0], p2[1] - p1[1]
                    Color(1, 1, 1, 0.25)
                    Rectangle(pos=p1, size=(w_ekran, h_ekran))
                    Color(1, 1, 1, 1.0)
                    Line(rectangle=(p1[0], p1[1], w_ekran, h_ekran), width=1.8)


class CokluBolgeSeciciPopup(Popup):
    """Resim üzerinde parmakla çoklu bölge seçtiren pencere."""
    def __init__(self, resim_yolu, on_tamam=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Hareketli Bölgeleri Seçin"
        self.size_hint = (0.96, 0.94)
        self.on_tamam = on_tamam

        ana = BoxLayout(orientation="vertical", spacing=6, padding=6)
        self.bilgi_lbl = Label(
            text="Parmağınızla 1. bölgeyi çizin ve 'Bölge Ekle'ye basın.",
            size_hint_y=None, height="34dp", font_size="13sp", halign="center"
        )
        self.bilgi_lbl.bind(width=lambda inst, val: setattr(inst, "text_size", (val - 10, None)))
        ana.add_widget(self.bilgi_lbl)

        pil_img = PILImage.open(resim_yolu)
        self.tuval = DokunmatikBolgeTuvali(pil_img, bilgi_cb=lambda m: setattr(self.bilgi_lbl, "text", m))
        ana.add_widget(self.tuval)

        orta = BoxLayout(size_hint_y=None, height="44dp", spacing=6)
        btn_ekle = Button(text="+ BÖLGE EKLE", background_color=(0.9, 0.45, 0.1, 1), bold=True)
        btn_sil = Button(text="Sonunu Sil", size_hint_x=0.45, background_color=(0.75, 0.2, 0.2, 1))
        btn_ekle.bind(on_release=lambda *a: self.tuval.bolge_ekle())
        btn_sil.bind(on_release=lambda *a: self.tuval.son_sil())
        orta.add_widget(btn_ekle)
        orta.add_widget(btn_sil)
        ana.add_widget(orta)

        alt = BoxLayout(size_hint_y=None, height="46dp", spacing=6)
        btn_iptal = Button(text="İptal", background_color=(0.6, 0.2, 0.2, 1))
        btn_ok = Button(text="SEÇİMİ TAMAMLA", background_color=(0.15, 0.65, 0.3, 1), bold=True)
        btn_iptal.bind(on_release=lambda *a: self.dismiss())
        btn_ok.bind(on_release=self._bitir)
        alt.add_widget(btn_iptal)
        alt.add_widget(btn_ok)
        ana.add_widget(alt)

        self.content = ana

    def _bitir(self, *args):
        secilenler = self.tuval.tum_bolgeleri_al()
        if not secilenler:
            self.bilgi_lbl.text = "Lütfen en az 1 bölge çizin!"
            return
        self.dismiss()
        if self.on_tamam:
            self.on_tamam(secilenler)
