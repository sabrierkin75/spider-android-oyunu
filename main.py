import ast
import os
import re
import ssl
import time
import json
import urllib.parse
import urllib.request
import threading
import xml.etree.ElementTree as ET

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.togglebutton import ToggleButton
from kivy.utils import platform

def android_dosya_izni_iste():
    if platform == 'android':
        from android.permissions import request_permissions, Permission
        from jnius import autoclass
        
        # Klasik izinler
        request_permissions([
            Permission.READ_EXTERNAL_STORAGE,
            Permission.WRITE_EXTERNAL_STORAGE
        ])
        
        # Android 11+ (API 30+) için Tüm Dosyalara Erişim Ayarı
        BuildVersion = autoclass('android.os.Build$VERSION')
        if BuildVersion.SDK_INT >= 30:
            Environment = autoclass('android.os.Environment')
            if not Environment.isExternalStorageManager():
                Intent = autoclass('android.content.Intent')
                Settings = autoclass('android.provider.Settings')
                Uri = autoclass('android.net.Uri')
                PythonActivity = autoclass('org.kivy.android.PythonActivity')
                
                intent = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION)
                uri = Uri.fromParts("package", PythonActivity.mActivity.getPackageName(), None)
                intent.setData(uri)
                PythonActivity.mActivity.startActivity(intent)

SOZLUK_DOSYASI = "ceviri_hafizasi.json"
ATLANANLAR_DOSYASI = "atlanan_metinler.json"
DESTEKLENEN_UZANTILAR = (".py", ".po", ".xml")

HARIC_TUTULACAKLAR = (
    "http://", "https://", "plugin://", "special://",
    "xbmc", "xbmcgui", "xbmcplugin", "xbmcaddon", "xbmcvfs",
    "utf-8", "UTF-8", "GET", "POST", "User-Agent", "Content-Type"
)

def baslangic_dizini_bul():
    for yol in ("/storage/emulated/0/Download", "/storage/emulated/0", os.path.expanduser("~")):
        if os.path.exists(yol):
            return yol
    return os.getcwd()

def cevrilebilir_mi(metin):
    if not metin:
        return False
    temiz = metin.strip()
    if len(temiz) < 2:
        return False
    if temiz.startswith(HARIC_TUTULACAKLAR):
        return False
    if re.fullmatch(r"[\d\W_]+", temiz):
        return False
    if re.fullmatch(r"[\w\-./]+\.(png|jpg|jpeg|gif|xml|py|json|txt|mp4|m3u8|zip)", temiz, re.I):
        return False
    if not re.search(r"[a-zA-Z]", temiz):
        return False
    return True

def kacislari_gorunur_yap(metin):
    """Gerçek yeni satır/sekme karakterlerini ekranda görünür \\n ve \\t haline getirir."""
    return metin.replace("\r\n", "\\n").replace("\n", "\\n").replace("\t", "\\t")

def kacislari_geri_yukle(metin):
    """Ekrandaki görünür \\n ve \\t ifadelerini tekrar gerçek karakterlere çevirir."""
    return metin.replace("\\n", "\n").replace("\\t", "\t")

# ==============================================================================
# GÜVENLİ ÇEVİRİ MOTORU (\n, \t VE KODİ ETİKETİ KORUMALI)
# ==============================================================================

class GuvenliCevirici:
    def __init__(self, log_fn):
        self.log_fn = log_fn
        self.google_engelli = False
        try:
            import certifi
            self.ssl_ctx = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            self.ssl_ctx = ssl._create_unverified_context()

    def _http_get_json(self, url):
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36"}
        )
        with urllib.request.urlopen(req, timeout=10, context=self.ssl_ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _istek_at(self, metin):
        q = urllib.parse.quote(metin)
        if not self.google_engelli:
            try:
                time.sleep(0.5)
                url = f"https://googleapis.com{q}"
                veri = self._http_get_json(url)
                if veri and isinstance(veri[0], list):
                    return "".join(parca[0] for parca in veri[0] if parca and parca[0])
            except Exception as e:
                hata = str(e).lower()
                if "429" in hata or "too many" in hata or "forbidden" in hata:
                    self.google_engelli = True
                    self.log_fn("[Bilgi] Google kısıtladı, yedek motora geçildi.")
        try:
            time.sleep(0.7)
            url_yedek = f"https://translated.net{q}&langpair=en|tr"
            veri_y = self._http_get_json(url_yedek)
            sonuc = veri_y.get("responseData", {}).get("translatedText")
            if sonuc:
                return sonuc
        except Exception:
            pass
        return metin

    def metin_cevir(self, gorunur_metin):
        kalip = r"(\[/?COLOR[^\]]*\]|\[/?B\]|\[/?I\]|\[CR\]|\\n|\\t|\{[^}]*\}|%[sdif])"
        parcalar = re.split(kalip, gorunur_metin)
        sonuc = []
        for parca in parcalar:
            if not parca:
                continue
            if re.fullmatch(kalip, parca) or not cevrilebilir_mi(parca):
                sonuc.append(parca)
            else:
                sol = parca[:len(parca) - len(parca.lstrip())]
                sag = parca[len(parca.rstrip()):]
                ceviri = self._istek_at(parca.strip())
                sonuc.append(f"{sol}{ceviri}{sag}")
        return "".join(sonuc)

# ==============================================================================
# ESKİ DOSYALARDAN ÖĞRENME & DOSYA İŞLEYİCİLER
# ==============================================================================
class StringToplayici(ast.NodeVisitor):
    def __init__(self, kaynak_kod):
        self.satirlar = kaynak_kod.splitlines(keepends=True)
        self.metinler = []

    def visit_Constant(self, node):
        if isinstance(node.value, str):
            ham = ast.get_source_segment("".join(self.satirlar), node)
            if ham and not ham.startswith(("f'", 'f"', "F'", 'F"', "r'", 'r"', "b'", 'b"')):
                self.metinler.append({
                    "lineno": node.lineno,
                    "col_offset": node.col_offset,
                    "end_lineno": node.end_lineno,
                    "end_col_offset": node.end_col_offset,
                    "deger": node.value,
                    "ham": ham
                })
        self.generic_visit(node)

def py_eski_ogren(yeni_kod, eski_kod):
    eslesmeler = {}
    try:
        yeni_agac = ast.parse(yeni_kod)
        eski_agac = ast.parse(eski_kod)
    except SyntaxError:
        return eslesmeler

    y_fonklar = {n.name: n for n in ast.walk(yeni_agac) if isinstance(n, ast.FunctionDef)}
    e_fonklar = {n.name: n for n in ast.walk(eski_agac) if isinstance(n, ast.FunctionDef)}

    for ad, y_fonk in y_fonklar.items():
        if ad in e_fonklar:
            y_str = [n.value for n in ast.walk(y_fonk) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
            e_str = [n.value for n in ast.walk(e_fonklar[ad]) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
            if len(y_str) == len(e_str):
                for ing, tr in zip(y_str, e_str):
                    if ing != tr and cevrilebilir_mi(ing):
                        eslesmeler[ing] = tr

    y_tum = [n.value for n in ast.walk(yeni_agac) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    e_tum = [n.value for n in ast.walk(eski_agac) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    if len(y_tum) == len(e_tum):
        for ing, tr in zip(y_tum, e_tum):
            if ing != tr and cevrilebilir_mi(ing) and ing not in eslesmeler:
                eslesmeler[ing] = tr
    return eslesmeler

def _po_parcalari_birlestir(ham_blok):
    """Tek veya çok satırlı PO tırnak bloklarını tek bir temiz metin haline getirir."""
    parcalar = re.findall(r'"((?:[^"\\]|\\.)*)"', ham_blok)
    return "".join(parcalar)

def po_ayristir(icerik):
    """Eski .po dosyasından hem msgid->msgstr hem de msgctxt(#ID)->msgstr eşleşmelerini çıkarır."""
    eslesmeler = {}
    id_eslesmeleri = {}

    # msgctxt (isteğe bağlı), msgid (çok satırlı olabilir) ve msgstr (çok satırlı olabilir) bloklarını yakala
    blok_kalip = re.compile(
        r'(?:msgctxt\s+("(?:[^"\\]|\\.)*"(?:\s*"(?:[^"\\]|\\.)*")*)\s+)?'
        r'msgid\s+("(?:[^"\\]|\\.)*"(?:\s*"(?:[^"\\]|\\.)*")*)\s+'
        r'msgstr\s+("(?:[^"\\]|\\.)*"(?:\s*"(?:[^"\\]|\\.)*")*)',
        re.MULTILINE
    )

    for m in blok_kalip.finditer(icerik):
        ham_ctxt, ham_id, ham_str = m.groups()
        msgid = _po_parcalari_birlestir(ham_id)
        msgstr = _po_parcalari_birlestir(ham_str)
        msgctxt = _po_parcalari_birlestir(ham_ctxt) if ham_ctxt else ""

        if msgstr and msgstr != msgid:
            if msgid:
                eslesmeler[msgid] = msgstr
            if msgctxt:
                id_eslesmeleri[msgctxt] = msgstr

    return eslesmeler, id_eslesmeleri

def xml_eski_ogren(yeni_kok, eski_kok):
    eslesmeler = {}
    eski_etiketler = {}
    for elem in eski_kok.iter():
        elem_id = elem.get("id")
        if elem_id:
            eski_etiketler[elem_id] = {"label": elem.get("label"), "lvalues": elem.get("lvalues")}

    for elem in yeni_kok.iter():
        elem_id = elem.get("id")
        if elem_id and elem_id in eski_etiketler:
            y_label, e_label = elem.get("label"), eski_etiketler[elem_id]["label"]
            if y_label and e_label and not y_label.isdigit() and y_label != e_label:
                eslesmeler[y_label] = e_label
            y_lval, e_lval = elem.get("lvalues"), eski_etiketler[elem_id]["lvalues"]
            if y_lval and e_lval and y_lval != e_lval:
                yp_list, ep_list = y_lval.split("|"), e_lval.split("|")
                if len(yp_list) == len(ep_list):
                    for yp, ep in zip(yp_list, ep_list):
                        if yp != ep and cevrilebilir_mi(yp):
                            eslesmeler[yp] = ep
    return eslesmeler

def tirnak_icini_degistir(ham_metin, yeni_deger):
    for tirnak in ('"""', "'''", '"', "'"):
        if ham_metin.startswith(tirnak) and ham_metin.endswith(tirnak):
            if len(tirnak) == 1:
                kacisli = (
                    yeni_deger.replace("\\", "\\\\")
                    .replace("\n", "\\n")
                    .replace("\t", "\\t")
                    .replace(tirnak[0], "\\" + tirnak[0])
                )
            else:
                kacisli = yeni_deger
            return f"{tirnak}{kacisli}{tirnak}"
    return repr(yeni_deger)

# ==============================================================================
# TELEFON İÇİN ETKİLEŞİMLİ KIVY UYGULAMASI
# ==============================================================================
class KodiCeviriApp(App):
    def build(self):
        self.mevcut_dizin = baslangic_dizini_bul()
        self.secili_oge = None
        self.secili_tur = None
        self.yeni_yol = ""
        self.eski_yol = ""
        self.mod = "DOSYA"

        self.kullanici_onay_olayi = threading.Event()
        self.kullanici_karari = "ATLA"
        self.kullanici_metni = ""
        self.oturum_iptal = False

        self.ana_ekran = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        self.gezgin_arayuzu_kur()
        return self.ana_ekran

    def gezgin_arayuzu_kur(self):
        self.ana_ekran.clear_widgets()

        mod_kutu = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(5))
        self.btn_tekli = ToggleButton(text="Tekli Dosya", group="mod", state="down", font_size="13sp", size_hint_x=0.32)
        self.btn_toplu = ToggleButton(text="Toplu Klasör", group="mod", font_size="13sp", size_hint_x=0.33)
        self.btn_cevrimdisi = ToggleButton(text="Çevrimdışı", state="down", font_size="13sp", size_hint_x=0.35)

        self.btn_tekli.bind(on_press=lambda x: self.mod_degistir("DOSYA"))
        self.btn_toplu.bind(on_press=lambda x: self.mod_degistir("KLASOR"))

        mod_kutu.add_widget(self.btn_tekli)
        mod_kutu.add_widget(self.btn_toplu)
        mod_kutu.add_widget(self.btn_cevrimdisi)
        self.ana_ekran.add_widget(mod_kutu)

        nav_kutu = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        btn_ust = Button(text="< Üst", size_hint_x=0.22, font_size="14sp", bold=True)
        btn_ust.bind(on_press=self.ust_dizine_git)

        btn_dl = Button(text="İndirilen", size_hint_x=0.26, font_size="13sp")
        btn_dl.bind(on_press=lambda x: self.dizini_yukle(baslangic_dizini_bul()))

        self.arama_input = TextInput(
            hint_text="Ara...", multiline=False,
            size_hint_x=0.52, font_size="14sp", padding=[dp(8), dp(10)]
        )
        self.arama_input.bind(text=lambda inst, val: self.listeyi_yenile())

        nav_kutu.add_widget(btn_ust)
        nav_kutu.add_widget(btn_dl)
        nav_kutu.add_widget(self.arama_input)
        self.ana_ekran.add_widget(nav_kutu)

        self.yol_lbl = Label(
            text=self.mevcut_dizin, size_hint_y=None, height=dp(24),
            font_size="12sp", color=(0.7, 0.85, 1, 1), halign="left", valign="middle"
        )
        self.yol_lbl.bind(size=self.yol_lbl.setter("text_size"))
        self.ana_ekran.add_widget(self.yol_lbl)

        self.scroll = ScrollView(do_scroll_x=False, bar_width=dp(8))
        self.liste_grid = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        self.liste_grid.bind(minimum_height=self.liste_grid.setter("height"))
        self.scroll.add_widget(self.liste_grid)
        self.ana_ekran.add_widget(self.scroll)

        atama_kutu = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        btn_yeni = Button(text="+ YENİ Yap", background_color=(0.15, 0.55, 0.85, 1), font_size="14sp", bold=True)
        btn_eski = Button(text="+ ESKİ Referans", background_color=(0.35, 0.45, 0.55, 1), font_size="13sp")
        btn_temizle = Button(text="X", size_hint_x=0.20, font_size="14sp", bold=True)

        btn_yeni.bind(on_press=lambda x: self.secimi_ata("YENI"))
        btn_eski.bind(on_press=lambda x: self.secimi_ata("ESKI"))
        btn_temizle.bind(on_press=self.secimleri_temizle)

        atama_kutu.add_widget(btn_yeni)
        atama_kutu.add_widget(btn_eski)
        atama_kutu.add_widget(btn_temizle)
        self.ana_ekran.add_widget(atama_kutu)

        self.ozet_lbl = Label(
            text="YENİ: Seçilmedi\nESKİ: Yok (İsteğe bağlı)",
            size_hint_y=None, height=dp(48), font_size="12sp", halign="left", valign="middle"
        )
        self.ozet_lbl.bind(size=self.ozet_lbl.setter("text_size"))
        self.ana_ekran.add_widget(self.ozet_lbl)

        self.btn_baslat = Button(
            text=">> ÇEVİRİYİ BAŞLAT", size_hint_y=None, height=dp(52),
            background_color=(0.1, 0.7, 0.35, 1), font_size="16sp", bold=True
        )
        self.btn_baslat.bind(on_press=self.ceviriyi_baslat)
        self.ana_ekran.add_widget(self.btn_baslat)

        self.dizini_yukle(self.mevcut_dizin)
        self.ozet_guncelle()

    def editor_arayuzu_kur(self):
        self.ana_ekran.clear_widgets()

        self.ed_baslik = Label(
            text="Dosyalar taranıyor, lütfen bekleyin...", size_hint_y=None, height=dp(36),
            font_size="13sp", bold=True, color=(0.4, 0.85, 1, 1), halign="left", valign="middle"
        )
        self.ed_baslik.bind(size=self.ed_baslik.setter("text_size"))
        self.ana_ekran.add_widget(self.ed_baslik)

        ust_etiket = Label(
            text="ORİJİNAL METİN (\\n ve \\t korunur):", size_hint_y=None, height=dp(24),
            font_size="12sp", color=(0.8, 0.8, 0.8, 1), halign="left", valign="middle"
        )
        ust_etiket.bind(size=ust_etiket.setter("text_size"))
        self.ana_ekran.add_widget(ust_etiket)

        self.ed_eski_kutu = TextInput(
            text="", readonly=True, font_size="15sp",
            background_color=(0.16, 0.18, 0.22, 1), foreground_color=(0.95, 0.95, 0.95, 1),
            size_hint_y=0.38, padding=[dp(10), dp(10)]
        )
        self.ana_ekran.add_widget(self.ed_eski_kutu)

        alt_etiket = Label(
            text="ÇEVRİLECEK METİN (Elle düzenleyebilirsiniz):", size_hint_y=None, height=dp(24),
            font_size="12sp", color=(0.5, 1, 0.6, 1), halign="left", valign="middle"
        )
        alt_etiket.bind(size=alt_etiket.setter("text_size"))
        self.ana_ekran.add_widget(alt_etiket)

        self.ed_yeni_kutu = TextInput(
            text="", readonly=False, font_size="15sp",
            background_color=(0.12, 0.20, 0.16, 1), foreground_color=(1, 1, 1, 1),
            size_hint_y=0.38, padding=[dp(10), dp(10)]
        )
        self.ana_ekran.add_widget(self.ed_yeni_kutu)

        yardimci_kutu = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        self.btn_oto_cevir = Button(text="Oto Çevir (Tek Satır)", background_color=(0.25, 0.45, 0.75, 1), font_size="13sp")
        btn_sifirla = Button(text="Orijinali Kopyala", background_color=(0.35, 0.35, 0.40, 1), font_size="13sp")

        self.btn_oto_cevir.bind(on_press=self.tek_satir_oto_cevir)
        btn_sifirla.bind(on_press=lambda x: setattr(self.ed_yeni_kutu, "text", self.aktif_gorunur_orijinal))

        yardimci_kutu.add_widget(self.btn_oto_cevir)
        yardimci_kutu.add_widget(btn_sifirla)
        self.ana_ekran.add_widget(yardimci_kutu)

        aksiyon_kutu = BoxLayout(size_hint_y=None, height=dp(54), spacing=dp(8))
        btn_atla = Button(
            text="ATLA (Çevirme)", background_color=(0.75, 0.35, 0.15, 1),
            font_size="15sp", bold=True, size_hint_x=0.45
        )
        btn_onayla = Button(
            text="ONAYLA & SONRAKİ >>", background_color=(0.1, 0.7, 0.35, 1),
            font_size="15sp", bold=True, size_hint_x=0.55
        )

        btn_atla.bind(on_press=lambda x: self.karar_ver("ATLA"))
        btn_onayla.bind(on_press=lambda x: self.karar_ver("ONAYLA"))

        aksiyon_kutu.add_widget(btn_atla)
        aksiyon_kutu.add_widget(btn_onayla)
        self.ana_ekran.add_widget(aksiyon_kutu)

        btn_iptal = Button(text="< İşlemi Bitir / Gezgine Dön", size_hint_y=None, height=dp(36), font_size="12sp")
        btn_iptal.bind(on_press=self.oturumu_sonlandir)
        self.ana_ekran.add_widget(btn_iptal)

    def log_yaz(self, mesaj):
        def _guncelle(dt):
            if hasattr(self, "ed_baslik") and self.ed_baslik.parent:
                self.ed_baslik.text = mesaj
            elif hasattr(self, "ozet_lbl") and self.ozet_lbl.parent:
                self.ozet_lbl.text = mesaj
        Clock.schedule_once(_guncelle)

    def mod_degistir(self, yeni_mod):
        self.mod = yeni_mod
        self.secimleri_temizle()
        self.listeyi_yenile()

    def secimleri_temizle(self, *args):
        self.yeni_yol = ""
        self.eski_yol = ""
        self.ozet_guncelle()

    def ozet_guncelle(self):
        y_ad = os.path.basename(self.yeni_yol) if self.yeni_yol else "Seçilmedi"
        e_ad = os.path.basename(self.eski_yol) if self.eski_yol else "Yok"
        self.ozet_lbl.text = f"YENİ ({self.mod}): {y_ad}\nESKİ Referans: {e_ad}"

    def dizini_yukle(self, yol):
        if not os.path.isdir(yol):
            return
        self.mevcut_dizin = os.path.abspath(yol)
        self.yol_lbl.text = self.mevcut_dizin
        self.arama_input.text = ""
        self.secili_oge = None
        self.secili_tur = None
        self.listeyi_yenile()

    def ust_dizine_git(self, *args):
        kok_sinir = os.path.abspath("/storage/emulated/0")
        if self.mevcut_dizin == kok_sinir:
            self.log_yaz("Zaten ana depolama dizinindesiniz.")
            return

        ust = os.path.dirname(self.mevcut_dizin)
        if ust and ust != self.mevcut_dizin:
            self.dizini_yukle(ust)

    def listeyi_yenile(self):
        self.liste_grid.clear_widgets()
        self.scroll.scroll_y = 1.0
        filtre = self.arama_input.text.lower().strip()

        try:
            ogeler = os.listdir(self.mevcut_dizin)
        except PermissionError:
            self.log_yaz("Bu klasöre erişim izni yok.")
            return

        klasorler = []
        dosyalar = []
        for ad in ogeler:
            if ad.startswith("."):
                continue
            if filtre and filtre not in ad.lower():
                continue
            tam_yol = os.path.join(self.mevcut_dizin, ad)
            if os.path.isdir(tam_yol):
                klasorler.append((ad, tam_yol))
            elif os.path.splitext(ad)[1].lower() in DESTEKLENEN_UZANTILAR:
                dosyalar.append((ad, tam_yol))

        for ad, tam_yol in sorted(klasorler, key=lambda x: x[0].lower()):
            btn = Button(
                text=f"[ K ]  {ad}", size_hint_y=None, height=dp(48),
                halign="left", valign="middle", font_size="14sp",
                background_color=(0.22, 0.25, 0.30, 1)
            )
            btn.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - dp(20), val[1])))
            btn.bind(on_press=lambda inst, y=tam_yol: self.klasor_tiklandi(inst, y))
            self.liste_grid.add_widget(btn)

        if self.mod == "DOSYA":
            for ad, tam_yol in sorted(dosyalar, key=lambda x: x[0].lower()):
                btn = Button(
                    text=f"[ D ]  {ad}", size_hint_y=None, height=dp(48),
                    halign="left", valign="middle", font_size="14sp",
                    background_color=(0.15, 0.17, 0.20, 1)
                )
                btn.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - dp(20), val[1])))
                btn.bind(on_press=lambda inst, y=tam_yol: self.dosya_tiklandi(inst, y))
                self.liste_grid.add_widget(btn)

    def _buton_vurgula(self, aktif_btn):
        for child in self.liste_grid.children:
            if child.text.startswith("[ K ]"):
                child.background_color = (0.22, 0.25, 0.30, 1)
            else:
                child.background_color = (0.15, 0.17, 0.20, 1)
        aktif_btn.background_color = (0.2, 0.5, 0.8, 1)

    def klasor_tiklandi(self, btn, tam_yol):
        if self.secili_oge == tam_yol:
            self.dizini_yukle(tam_yol)
        else:
            self.secili_oge = tam_yol
            self.secili_tur = "KLASOR"
            self._buton_vurgula(btn)

    def dosya_tiklandi(self, btn, tam_yol):
        self.secili_oge = tam_yol
        self.secili_tur = "DOSYA"
        self._buton_vurgula(btn)

    def secimi_ata(self, hedef):
        if not self.secili_oge:
            self.log_yaz("Önce listeden bir dosya veya klasöre dokunun!")
            return
        if self.mod == "DOSYA" and self.secili_tur != "DOSYA":
            self.log_yaz("Tekli modda bir dosya (.py/.po/.xml) seçmelisiniz!")
            return
        if self.mod == "KLASOR" and self.secili_tur != "KLASOR":
            self.log_yaz("Toplu modda bir klasör seçmelisiniz!")
            return

        if hedef == "YENI":
            self.yeni_yol = self.secili_oge
        else:
            self.eski_yol = self.secili_oge
        self.ozet_guncelle()

    def ceviriyi_baslat(self, *args):
        if not self.yeni_yol:
            self.log_yaz("Hata: Önce '+ YENİ Yap' ile kaynak seçin!")
            return

        self.cevrimdisi_aktif = (self.btn_cevrimdisi.state == "down")
        self.oturum_iptal = False

        self.editor_arayuzu_kur()
        threading.Thread(target=self._arka_plan_islem, daemon=True).start()

    def _dosya_aday_metinleri_say(self, dosya_listesi, hafiza, atlananlar):
        adaylar = set()
        for yeni_dosya, eski_dosya, _ in dosya_listesi:
            uzanti = os.path.splitext(yeni_dosya)[1].lower()
            if uzanti == ".py":
                with open(yeni_dosya, "r", encoding="utf-8") as f:
                    y_kod = f.read()
                if eski_dosya and os.path.exists(eski_dosya):
                    with open(eski_dosya, "r", encoding="utf-8") as f:
                        hafiza.update(py_eski_ogren(y_kod, f.read()))
                try:
                    agac = ast.parse(y_kod)
                    top = StringToplayici(y_kod)
                    top.visit(agac)
                    for item in top.metinler:
                        m = item["deger"]
                        if cevrilebilir_mi(m) and m not in hafiza and m not in atlananlar:
                            adaylar.add(m)
                except SyntaxError:
                    pass

            elif uzanti == ".po":
                with open(yeni_dosya, "r", encoding="utf-8") as f:
                    y_ic = f.read()
                id_hafiza = {}
                if eski_dosya and os.path.exists(eski_dosya):
                    with open(eski_dosya, "r", encoding="utf-8") as f:
                        e_metin, e_id = po_ayristir(f.read())
                        hafiza.update(e_metin)
                        id_hafiza.update(e_id)

                blok_kalip = re.compile(
                    r'(?:msgctxt\s+("(?:[^"\\]|\\.)*"(?:\s*"(?:[^"\\]|\\.)*")*)\s+)?'
                    r'msgid\s+("(?:[^"\\]|\\.)*"(?:\s*"(?:[^"\\]|\\.)*")*)\s+'
                    r'msgstr\s+("(?:[^"\\]|\\.)*"(?:\s*"(?:[^"\\]|\\.)*")*)',
                    re.MULTILINE
                )
                for m in blok_kalip.finditer(y_ic):
                    ham_ctxt, ham_id, ham_str = m.groups()
                    msgid = _po_parcalari_birlestir(ham_id)
                    msgstr = _po_parcalari_birlestir(ham_str)
                    msgctxt = _po_parcalari_birlestir(ham_ctxt) if ham_ctxt else ""

                    if not msgid:
                        continue
                    if msgctxt and msgctxt in id_hafiza:
                        hafiza[msgid] = id_hafiza[msgctxt]
                        continue
                    if not msgstr or msgstr == msgid:
                        if cevrilebilir_mi(msgid) and msgid not in hafiza and msgid not in atlananlar:
                            adaylar.add(msgid)

            elif uzanti == ".xml":
                try:
                    kok = ET.parse(yeni_dosya).getroot()
                    if eski_dosya and os.path.exists(eski_dosya):
                        hafiza.update(xml_eski_ogren(kok, ET.parse(eski_dosya).getroot()))
                    for elem in kok.iter():
                        for attr in ("label", "lvalues"):
                            val = elem.get(attr)
                            if val:
                                for parca in (val.split("|") if attr == "lvalues" else [val]):
                                    if not parca.isdigit() and cevrilebilir_mi(parca) and parca not in hafiza and parca not in atlananlar:
                                        adaylar.add(parca)
                        if elem.tag in ("label", "heading", "description") and elem.text:
                            t = elem.text.strip()
                            if t and not t.isdigit() and cevrilebilir_mi(t) and t not in hafiza and t not in atlananlar:
                                adaylar.add(t)
                except ET.ParseError:
                    pass
        return len(adaylar)

    def kullaniciya_sor(self, dosya_adi, gorunur_orijinal, gorunur_onerilen):
        if self.oturum_iptal:
            return None

        self.aktif_gorunur_orijinal = gorunur_orijinal
        self.kullanici_onay_olayi.clear()

        def _ekrani_doldur(dt):
            self.ed_baslik.text = (
                f"{dosya_adi} | İlerleme: {self.sorulan_sayisi}/{self.toplam_aday} "
                f"(Değişen: {self.degisen_sayisi})"
            )
            self.ed_eski_kutu.text = gorunur_orijinal
            self.ed_yeni_kutu.text = gorunur_onerilen

        Clock.schedule_once(_ekrani_doldur)
        self.kullanici_onay_olayi.wait()

        if self.oturum_iptal or self.kullanici_karari == "ATLA":
            return None
        return self.kullanici_metni

    def karar_ver(self, karar):
        self.kullanici_karari = karar
        self.kullanici_metni = self.ed_yeni_kutu.text
        self.kullanici_onay_olayi.set()

    def tek_satir_oto_cevir(self, *args):
        metin = self.ed_yeni_kutu.text.strip()
        if not metin:
            return
        self.btn_oto_cevir.disabled = True
        self.btn_oto_cevir.text = "Çevriliyor..."

        def _cevir_ve_yaz():
            sonuc = self.motor.metin_cevir(metin)
            def _bitir(dt):
                self.ed_yeni_kutu.text = sonuc
                self.btn_oto_cevir.disabled = False
                self.btn_oto_cevir.text = "Oto Çevir (Tek Satır)"
            Clock.schedule_once(_bitir)

        threading.Thread(target=_cevir_ve_yaz, daemon=True).start()

    def oturumu_sonlandir(self, *args):
        self.oturum_iptal = True
        self.kullanici_karari = "ATLA"
        self.kullanici_onay_olayi.set()
        self.gezgin_arayuzu_kur()

    def _metin_cozumle(self, dosya_adi, orijinal, hafiza, atlananlar, po_modu=False):
        if not cevrilebilir_mi(orijinal):
            return orijinal
        if orijinal in hafiza:
            return hafiza[orijinal]
        if orijinal in atlananlar:
            return orijinal

        self.sorulan_sayisi += 1
        gorunur_orijinal = orijinal if po_modu else kacislari_gorunur_yap(orijinal)

        if self.cevrimdisi_aktif:
            gorunur_onerilen = gorunur_orijinal
        else:
            self.log_yaz(f"Öneri alınıyor ({self.sorulan_sayisi}/{self.toplam_aday})...")
            gorunur_onerilen = self.motor.metin_cevir(gorunur_orijinal)

        karar_gorunur = self.kullaniciya_sor(dosya_adi, gorunur_orijinal, gorunur_onerilen)

        if karar_gorunur is None:
            atlananlar.add(orijinal)
            return orijinal

        nihai_metin = karar_gorunur if po_modu else kacislari_geri_yukle(karar_gorunur)
        if nihai_metin != orijinal:
            hafiza[orijinal] = nihai_metin
            self.degisen_sayisi += 1
        else:
            atlananlar.add(orijinal)
        return nihai_metin

    def _dosya_isle(self, yeni_dosya, cikti_dosya, hafiza, atlananlar):
        dosya_adi = os.path.basename(yeni_dosya)
        uzanti = os.path.splitext(yeni_dosya)[1].lower()

        if uzanti == ".py":
            with open(yeni_dosya, "r", encoding="utf-8") as f:
                yeni_kod = f.read()
            try:
                agac = ast.parse(yeni_kod)
            except SyntaxError:
                return

            toplayici = StringToplayici(yeni_kod)
            toplayici.visit(agac)
            satirlar = yeni_kod.splitlines(keepends=True)

            degisiklikler = []
            for item in toplayici.metinler:
                if self.oturum_iptal:
                    break
                yeni_deger = self._metin_cozumle(dosya_adi, item["deger"], hafiza, atlananlar)
                if yeni_deger != item["deger"]:
                    degisiklikler.append((item, yeni_deger))

            for item, yeni_deger in reversed(degisiklikler):
                yeni_ham = tirnak_icini_degistir(item["ham"], yeni_deger)
                bas, bit = item["lineno"] - 1, item["end_lineno"] - 1
                if bas == bit:
                    s = satirlar[bas]
                    satirlar[bas] = s[:item["col_offset"]] + yeni_ham + s[item["end_col_offset"]:]
                else:
                    satirlar[bas] = satirlar[bas][:item["col_offset"]] + yeni_ham + satirlar[bit][item["end_col_offset"]:]
                    for idx in range(bas + 1, bit + 1):
                        satirlar[idx] = ""

            yeni_kaynak = "".join(satirlar)
            try:
                ast.parse(yeni_kaynak)
            except SyntaxError as e:
                self.log_yaz(f"HATA ({dosya_adi}): Parantez/tırnak bozuldu, kaydedilmedi! ({e})")
                return

            os.makedirs(os.path.dirname(cikti_dosya), exist_ok=True)
            with open(cikti_dosya, "w", encoding="utf-8") as f:
                f.write(yeni_kaynak)

        elif uzanti == ".po":
            with open(yeni_dosya, "r", encoding="utf-8") as f:
                yeni_icerik = f.read()

            # Eğer tekli dosya veya toplu klasörde eski referans .po varsa ID haritasını da al
            id_hafiza = {}
            eski_aday = None
            if self.mod == "DOSYA" and self.eski_yol and os.path.exists(self.eski_yol):
                eski_aday = self.eski_yol
            elif self.mod == "KLASOR" and self.eski_yol:
                goreceli = os.path.relpath(yeni_dosya, self.yeni_yol)
                aday_yol = os.path.join(self.eski_yol, goreceli)
                if os.path.exists(aday_yol):
                    eski_aday = aday_yol

            if eski_aday:
                with open(eski_aday, "r", encoding="utf-8") as f:
                    e_metin, e_id = po_ayristir(f.read())
                    hafiza.update(e_metin)
                    id_hafiza.update(e_id)

            blok_kalip = re.compile(
                r'((?:msgctxt\s+("(?:[^"\\]|\\.)*"(?:\s*"(?:[^"\\]|\\.)*")*)\s+)?'
                r'msgid\s+("(?:[^"\\]|\\.)*"(?:\s*"(?:[^"\\]|\\.)*")*)\s+'
                r'msgstr\s+)("(?:[^"\\]|\\.)*"(?:\s*"(?:[^"\\]|\\.)*")*)',
                re.MULTILINE
            )

            def blok_degistir(eslesme):
                on_kisim, ham_ctxt, ham_id, ham_str = eslesme.groups()
                msgid = _po_parcalari_birlestir(ham_id)
                mevcut_msgstr = _po_parcalari_birlestir(ham_str)
                msgctxt = _po_parcalari_birlestir(ham_ctxt) if ham_ctxt else ""

                if not msgid or self.oturum_iptal:
                    return eslesme.group(0)

                # 1. Öncelik: Eski .po dosyasında aynı msgctxt (#ID) ile çevrilmiş karşılık varsa aktar
                if msgctxt and msgctxt in id_hafiza:
                    turkce = id_hafiza[msgctxt]
                    hafiza[msgid] = turkce
                # 2. Öncelik: Eski .po dosyasında veya hafızada aynı msgid metni varsa aktar
                elif msgid in hafiza:
                    turkce = hafiza[msgid]
                # 3. Öncelik: Yeni dosyada zaten İngilizce'den farklı bir çeviri varsa koru
                elif mevcut_msgstr and mevcut_msgstr != msgid:
                    hafiza[msgid] = mevcut_msgstr
                    return eslesme.group(0)
                # 4. Hiçbiri yoksa çeviri motoruna / kullanıcıya sor
                else:
                    turkce = self._metin_cozumle(dosya_adi, msgid, hafiza, atlananlar, po_modu=True)

                # Çift tırnakları güvenli kaçış karakterine çevir
                turkce_kacisli = re.sub(r'(?<!\\)"', r'\"', turkce)
                return f'{on_kisim}"{turkce_kacisli}"'

            guncel = blok_kalip.sub(blok_degistir, yeni_icerik)
            os.makedirs(os.path.dirname(cikti_dosya), exist_ok=True)
            with open(cikti_dosya, "w", encoding="utf-8") as f:
                f.write(guncel)

        elif uzanti == ".xml":
            try:
                agac = ET.parse(yeni_dosya)
            except ET.ParseError:
                return
            kok = agac.getroot()
            for elem in kok.iter():
                if self.oturum_iptal:
                    break
                label = elem.get("label")
                if label and not label.isdigit():
                    elem.set("label", self._metin_cozumle(dosya_adi, label, hafiza, atlananlar))

                lvalues = elem.get("lvalues")
                if lvalues and not lvalues.replace("|", "").isdigit():
                    yeni_sec = [
                        self._metin_cozumle(dosya_adi, s, hafiza, atlananlar)
                        for s in lvalues.split("|")
                    ]
                    elem.set("lvalues", "|".join(yeni_sec))

                if elem.tag in ("label", "heading", "description") and elem.text:
                    metin = elem.text.strip()
                    if metin and not metin.isdigit():
                        elem.text = self._metin_cozumle(dosya_adi, metin, hafiza, atlananlar)

            os.makedirs(os.path.dirname(cikti_dosya), exist_ok=True)
            agac.write(cikti_dosya, encoding="utf-8", xml_declaration=True)

    def _arka_plan_islem(self):
        betik_klasoru = self.user_data_dir
        sozluk_yolu = os.path.join(betik_klasoru, SOZLUK_DOSYASI)
        atlanan_yolu = os.path.join(betik_klasoru, ATLANANLAR_DOSYASI)

        hafiza = {}
        if os.path.exists(sozluk_yolu):
            with open(sozluk_yolu, "r", encoding="utf-8") as f:
                hafiza = json.load(f)

        atlananlar = set()
        if os.path.exists(atlanan_yolu):
            with open(atlanan_yolu, "r", encoding="utf-8") as f:
                atlananlar = set(json.load(f))

        self.motor = GuvenliCevirici(self.log_yaz)
        self.sorulan_sayisi = 0
        self.degisen_sayisi = 0

        dosya_listesi = []
        if self.mod == "DOSYA":
            klasor = os.path.dirname(self.yeni_yol)
            ad, uzanti = os.path.splitext(os.path.basename(self.yeni_yol))
            cikti_yol = os.path.join(klasor, f"{ad}_TR{uzanti}")
            dosya_listesi.append((self.yeni_yol, self.eski_yol or None, cikti_yol))
        else:
            ust = os.path.dirname(self.yeni_yol)
            k_adi = os.path.basename(self.yeni_yol)
            cikti_yol = os.path.join(ust, f"{k_adi}_TR")
            for kok_dizin, _, dosyalar in os.walk(self.yeni_yol):
                for dosya in dosyalar:
                    if os.path.splitext(dosya)[1].lower() in DESTEKLENEN_UZANTILAR:
                        tam_yeni = os.path.join(kok_dizin, dosya)
                        goreceli = os.path.relpath(tam_yeni, self.yeni_yol)
                        tam_eski = os.path.join(self.eski_yol, goreceli) if self.eski_yol else None
                        tam_cikti = os.path.join(cikti_yol, goreceli)
                        dosya_listesi.append((tam_yeni, tam_eski, tam_cikti))

        self.toplam_aday = self._dosya_aday_metinleri_say(dosya_listesi, hafiza, atlananlar)

        for tam_yeni, _, tam_cikti in dosya_listesi:
            if self.oturum_iptal:
                break
            self._dosya_isle(tam_yeni, tam_cikti, hafiza, atlananlar)

        with open(sozluk_yolu, "w", encoding="utf-8") as f:
            json.dump(hafiza, f, ensure_ascii=False, indent=2)
        with open(atlanan_yolu, "w", encoding="utf-8") as f:
            json.dump(list(atlananlar), f, ensure_ascii=False, indent=2)

        def _tamamlandi(dt):
            if not self.oturum_iptal:
                self.ed_baslik.text = (
                    f"TAMAMLANDI! Toplam: {self.toplam_aday} | Değişen: {self.degisen_sayisi}"
                )
                self.ed_eski_kutu.text = f"Çıktı konumu:\n{cikti_yol}"
                self.ed_yeni_kutu.text = "Tüm işlemler bitti. Alttaki butonla gezgine dönebilirsiniz."

        Clock.schedule_once(_tamamlandi)

if __name__ == "__main__":
    KodiCeviriApp().run()
