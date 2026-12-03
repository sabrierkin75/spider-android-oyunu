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
from kivy.uix.filechooser import FileChooserListView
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

class DosyaSeciciPopup(Popup):
    """Klasör veya tekil dosya seçmek için dokunmatik pencere."""
    def __init__(self, secim_modu="klasor", filtre=None, on_secim=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Klasör Seçin" if secim_modu == "klasor" else "Dosya Seçin"
        self.size_hint = (0.96, 0.92)
        self.secim_modu = secim_modu
        self.on_secim = on_secim

        ana = BoxLayout(orientation="vertical", spacing=6, padding=6)
        yol = BASLANGIC_DIZINI if os.path.exists(BASLANGIC_DIZINI) else os.getcwd()

        # Büyük/küçük harf duyarlılığını aşmak için özel filtre fonksiyonu
        self.fc = FileChooserListView(
            path=yol,
            dirselect=(secim_modu == "klasor"),
            show_hidden=False
        )
        if filtre:
            uzantilar = tuple(f.replace("*", "").lower() for f in filtre)
            self.fc.filters = [lambda folder, filename: os.path.isdir(os.path.join(folder, filename)) or filename.lower().endswith(uzantilar)]

        ana.add_widget(self.fc)

        alt = BoxLayout(size_hint_y=None, height="46dp", spacing=6)
        btn_iptal = Button(text="İptal", background_color=(0.7, 0.2, 0.2, 1))
        btn_sec = Button(text="SEÇİMİ ONAYLA", background_color=(0.2, 0.65, 0.3, 1), bold=True)

        btn_iptal.bind(on_release=lambda *a: self.dismiss())
        btn_sec.bind(on_release=self._onayla)
        alt.add_widget(btn_iptal)
        alt.add_widget(btn_sec)
        ana.add_widget(alt)
        self.content = ana

    def _onayla(self, *args):
        if self.secim_modu == "klasor":
            secilen = self.fc.selection[0] if self.fc.selection else self.fc.path
            if os.path.isfile(secilen):
                secilen = os.path.dirname(secilen)
            if self.on_secim:
                self.on_secim(secilen)
            self.dismiss()
        else:
            if self.fc.selection and os.path.isfile(self.fc.selection[0]):
                if self.on_secim:
                    self.on_secim(self.fc.selection[0])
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
