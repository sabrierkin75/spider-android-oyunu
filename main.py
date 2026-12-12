import os
import threading
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.uix.popup import Popup

import motor
from araclar import android_izinlerini_iste, ekrani_acik_tut, DosyaSeciciPopup, RenkSeciciPopup, CokluBolgeSeciciPopup, ManuelHizalamaPopup, SeffafSilgiPopup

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

            elif tip == "klasor" or tip == "dosya":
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

        self.content = ana

    def _yol_secildi(self, anahtar, buton, yol):
        self.degerler[anahtar] = yol
        ad = os.path.basename(yol) or yol
        if os.path.isfile(yol) and yol.lower().endswith(motor.DESTEKLENEN_VIDEOLAR):
            bilgi = motor.video_bilgisi_al(yol)
            if bilgi:
                ad = f"{ad} ({bilgi})"
        buton.text = ad

    def _renk_secildi(self, anahtar, buton, rgb):
        self.degerler[anahtar] = rgb
        r, g, b = rgb
        buton.background_color = (r / 255.0, g / 255.0, b / 255.0, 1)
        buton.color = (0, 0, 0, 1) if (r * 299 + g * 587 + b * 114) / 1000 > 128 else (1, 1, 1, 1)
        buton.text = f"{r},{g},{b}"

    def _calistir(self, *args):
        for k, w in self.widgetlar.items():
            self.degerler[k] = w.text.strip()
        self.dismiss()
        if self.on_baslat:
            self.on_baslat(self.degerler)

class MedyaStudyosuApp(App):
    def build(self):
        self.title = "Medya Stüdyosu"
        self.islem_devam_ediyor = False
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
            (" • 2. Kenar Kırpma (Toplu)", self.menu_2_kirp),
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
            btn.bind(on_release=lambda *a, fn=fonksiyon: guvenli_menu_ac(fn))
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
                if isinstance(widget, Popup):
                    widget.dismiss()
                    return True
        return False

    def log(self, mesaj):
        Clock.schedule_once(lambda dt: self._log_ekle(str(mesaj)))

    def _log_ekle(self, metin):
        self.log_lbl.text += metin + "\n"
        if len(self.log_lbl.text) > 12000:
            self.log_lbl.text = self.log_lbl.text[-10000:]
        Clock.schedule_once(lambda dt: setattr(self.scroll_log, "scroll_y", 0), 0)

    def arka_planda_calistir(self, hedef_fn):
        if self.islem_devam_ediyor:
            self.log("UYARI: Devam eden bir işlem var, lütfen bitmesini bekleyin!")
            return
        self.islem_devam_ediyor = True
        self.log("İşlem başlatıldı, bekleyin...")

        def sarmalayici():
            try:
                hedef_fn()
            except Exception as e:
                self.log(f"BEKLENMEYEN HATA: {e}")
            finally:
                self.islem_devam_ediyor = False

        threading.Thread(target=sarmalayici, daemon=True).start()

    def menu_1_seffaf(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Klasör:"},
            {"id": "yontem", "tip": "secim", "etiket": "Yöntem:", "secenekler": ["1-Dış Arka Plan", "2-Tüm Renkler", "3-Otomatik AI"]},
            {"id": "renk", "tip": "renk", "etiket": "Renk:"},
            {"id": "tol", "tip": "metin", "etiket": "Tolerans:", "varsayilan": "30"},
            {"id": "tiras", "tip": "secim", "etiket": "Kenar Tıraş (px):", "secenekler": ["1", "0", "2", "3"]},
            {"id": "cikti", "tip": "metin", "etiket": "Çıktı Adı:", "varsayilan": "Seffaf_Sonuclar"},
        ]
        def baslat(d):
            if not d.get("klasor"):
                return self.log("HATA: Klasör seçilmedi!")
            try:
                kayit = os.path.join(d["klasor"], d["cikti"] or "Seffaf_Sonuclar")
                os.makedirs(kayit, exist_ok=True)
                resimler = [f for f in os.listdir(d["klasor"]) if f.lower().endswith(motor.DESTEKLENEN_RESIMLER)]
            except Exception as e:
                return self.log(f"KLASÖR HATASI: {e}")

            if not resimler:
                return self.log("UYARI: Seçilen klasörde uygun resim bulunamadı!")

            tol = guvenli_int(d["tol"], 30)
            tiras_px = guvenli_int(d.get("tiras", "1"), 1)

            def islem():
                self.log(f"Toplam {len(resimler)} resim işleniyor (Tıraş: {tiras_px}px)...")
                for f in resimler:
                    yol = os.path.join(d["klasor"], f)
                    if d["yontem"].startswith("3"):
                        motor.resim_arka_planini_otomatik_sil_opencv(yol, kayit, self.log, tiras_px=tiras_px)
                    else:
                        mod = "sel" if d["yontem"].startswith("1") else "renk"
                        motor.resim_rengini_seffaf_yap_akilli(yol, d["renk"], kayit, tol, mod, self.log, tiras_px=tiras_px)
                self.log("TAMAMLANDI!")
            self.arka_planda_calistir(islem)
        AyarPopup("Arka Plan Şeffaflaştır", alanlar, baslat).open()

    def menu_2_kirp(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Klasör:"},
            {"id": "ust", "tip": "metin", "etiket": "Üst (px):", "varsayilan": "0"},
            {"id": "alt", "tip": "metin", "etiket": "Alt (px):", "varsayilan": "0"},
            {"id": "sol", "tip": "metin", "etiket": "Sol (px):", "varsayilan": "0"},
            {"id": "sag", "tip": "metin", "etiket": "Sağ (px):", "varsayilan": "0"},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("HATA: Klasör seçilmedi!")
            miktar = {
                1: guvenli_int(d["ust"], 0),
                2: guvenli_int(d["alt"], 0),
                3: guvenli_int(d["sol"], 0),
                4: guvenli_int(d["sag"], 0)
            }
            self.arka_planda_calistir(lambda: motor.dinamik_kareleri_kirp(d["klasor"], f"{d['klasor']}_kirpilmis", miktar, self.log))
        AyarPopup("Kenar Kırpma", alanlar, baslat).open()

    def menu_3_isim(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Klasör:"},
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
        def baslat(d):
            if not d["gif"]: return self.log("HATA: GIF seçilmedi!")
            try:
                parca = [int(x.strip()) for x in d["boyut"].split(",")]
                if len(parca) != 2 or parca[0] <= 0 or parca[1] <= 0:
                    raise ValueError
                tuval = (parca[0], parca[1])
            except Exception:
                return self.log("HATA: Tuval boyutu 'Genişlik,Yükseklik' formatında olmalıdır (Örn: 600,600)!")

            ad, _ = os.path.splitext(os.path.basename(d["gif"]))
            cikis = os.path.join(os.path.dirname(d["gif"]), f"{ad}_odakli")
            self.arka_planda_calistir(lambda: motor.gif_karelerini_ayir_ve_merkezle(d["gif"], cikis, True, d["govde"], d["kanat"], tuval, self.log))
        AyarPopup("Roket Ortala", alanlar, baslat).open()

    def menu_6_dondur(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Klasör:"},
            {"id": "yon", "tip": "secim", "etiket": "Yön:", "secenekler": ["1: 90° Sola", "2: 90° Sağa", "3: 180°", "4: Yatay Ayna", "5: Dikey Ayna"]},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("HATA: Klasör seçilmedi!")
            self.arka_planda_calistir(lambda: motor.toplu_dondur_ve_aynala(d["klasor"], d["yon"][0], self.log))
        AyarPopup("Döndür / Aynala", alanlar, baslat).open()

    def menu_7_maske(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Klasör:"},
            {"id": "renk", "tip": "renk", "etiket": "Arka Plan:"},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("HATA: Klasör seçilmedi!")
            self.arka_planda_calistir(lambda: motor.maske_ve_duz_renk_uret(d["klasor"], d["renk"], self.log))
        AyarPopup("Maske & Düz Renk", alanlar, baslat).open()

    def menu_8_boyut(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Klasör:"},
            {"id": "tip", "tip": "secim", "etiket": "Referans:", "secenekler": ["Genişlik (px)", "Yükseklik (px)", "Yüzde (%)"]},
            {"id": "deger", "tip": "metin", "etiket": "Değer:", "varsayilan": "512"},
            {"id": "cikti", "tip": "metin", "etiket": "Çıktı Adı:", "varsayilan": "Boyutlandirilmis"},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("HATA: Klasör seçilmedi!")
            val = guvenli_float(d["deger"], 0.0)
            if val <= 0:
                return self.log("HATA: Geçerli bir pozitif sayı girin!")

            yg = int(val) if "Genişlik" in d["tip"] else None
            yy = int(val) if "Yükseklik" in d["tip"] else None
            yz = (val / 100.0) if "Yüzde" in d["tip"] else None
            cikis = os.path.join(d["klasor"], d["cikti"] or "Boyutlandirilmis")
            self.arka_planda_calistir(lambda: motor.resimleri_orantili_boyutlandir(d["klasor"], cikis, yg, yy, yz, self.log))
        AyarPopup("Boyutlandır", alanlar, baslat).open()

    def menu_9_gif_yap(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Klasör:"},
            {"id": "ad", "tip": "metin", "etiket": "GIF Adı:", "varsayilan": "animasyon"},
            {"id": "ms", "tip": "metin", "etiket": "Hız (ms):", "varsayilan": "100"},
            {"id": "dongu", "tip": "secim", "etiket": "Döngü:", "secenekler": ["Evet", "Hayır"]},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("HATA: Klasör seçilmedi!")
            hiz_ms = max(10, guvenli_int(d["ms"], 100))
            self.arka_planda_calistir(lambda: motor.toplu_resimden_gif_uret(d["klasor"], d["ad"], hiz_ms, d["dongu"] == "Evet", self.log))
        AyarPopup("GIF Üret", alanlar, baslat).open()

    def menu_10_kanvas(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Klasör:"},
            {"id": "boyut", "tip": "metin", "etiket": "Boyut (G,Y):", "varsayilan": "1080,1920"},
            {"id": "hiza", "tip": "secim", "etiket": "Hiza:", "secenekler": ["5-Merkez", "1-SolÜst", "2-OrtaÜst", "3-SağÜst", "4-SolOrta", "6-SağOrta", "7-SolAlt", "8-OrtaAlt", "9-SağAlt"]},
            {"id": "dolgu", "tip": "secim", "etiket": "Dolgu:", "secenekler": ["Şeffaf", "Düz Renk", "Kenar Uzat", "Kenar Yansıt"]},
            {"id": "renk", "tip": "renk", "etiket": "Renk:"},
            {"id": "cikti", "tip": "metin", "etiket": "Çıktı Adı:", "varsayilan": "Genisletilmis_Kanvas"},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("HATA: Klasör seçilmedi!")
            try:
                parcalar = [int(x.strip()) for x in d["boyut"].split(",")]
                if len(parcalar) != 2 or parcalar[0] <= 0 or parcalar[1] <= 0:
                    raise ValueError
                hw, hh = parcalar[0], parcalar[1]
            except Exception:
                return self.log("HATA: Boyut 'Genişlik,Yükseklik' formatında olmalıdır (Örn: 1080,1920)!")

            hiza = int(d["hiza"][0])
            dtip = "uzat" if "Uzat" in d["dolgu"] else ("yansit" if "Yansıt" in d["dolgu"] else "sabit")
            r, g, b = d["renk"]
            bgra = (b, g, r, 255) if d["dolgu"] == "Düz Renk" else (0, 0, 0, 0)
            cikis = os.path.join(d["klasor"], d["cikti"] or "Genisletilmis_Kanvas")
            self.arka_planda_calistir(lambda: motor.tuval_boyutunu_genislet_gelismis(d["klasor"], cikis, "hedef_boyut", None, hw, hh, hiza, dtip, bgra, self.log))
        AyarPopup("Kanvas Genişlet", alanlar, baslat).open()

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
        for idx, rect in enumerate(bolgeler, 1):
            ton = bolge_satir_renkleri[(idx - 1) % len(bolge_satir_renkleri)]
            alanlar.extend([
                {"id": f"tip_{idx}", "tip": "secim", "etiket": f"#{idx} Hareket:", "secenekler": ["3-Kombine Yüzme", "1-Salınım/Dalga", "2-Uzama/Kısalma"], "renk_tonu": ton},
                {"id": f"kok_{idx}", "tip": "secim", "etiket": f"#{idx} Sabit Kök:", "secenekler": ["1-Sol Sabit", "2-Sağ Sabit", "3-Üst Sabit", "4-Alt Sabit"], "renk_tonu": ton},
                {"id": f"genlik_{idx}", "tip": "metin", "etiket": f"#{idx} Esneme (px):", "varsayilan": "20", "renk_tonu": ton},
                {"id": f"dalga_{idx}", "tip": "secim", "etiket": f"#{idx} Kıvrım:", "secenekler": ["1-Hafif Kıvrım", "0-Düz Salınım", "2-S-Dalga"], "renk_tonu": ton},
            ])
            if idx > 1:
                alanlar.append(
                    {"id": f"zit_{idx}", "tip": "secim", "etiket": f"#{idx} Yön Fazı:", "secenekler": ["Aynı Yön", "Ters (Zıt) Yön"], "renk_tonu": ton}
                )

        def baslat(d):
            import math
            kok_map = {"1": "sol", "2": "sag", "3": "ust", "4": "alt"}
            bolge_ayarlari = []
            for idx, rect in enumerate(bolgeler, 1):
                bolge_ayarlari.append({
                    "rect": rect,
                    "hareket_tipi": d[f"tip_{idx}"][0],
                    "kok_yonu": kok_map.get(d[f"kok_{idx}"][0], "sol"),
                    "genlik_px": guvenli_int(d[f"genlik_{idx}"], 20),
                    "dalga_sayisi": float(d[f"dalga_{idx}"][0]),
                    "faz_farki": math.pi if (idx > 1 and d.get(f"zit_{idx}", "").startswith("Ters")) else 0.0
                })

            ad, _ = os.path.splitext(os.path.basename(resim_yolu))
            klasor_adi = d["cikti"] if d["cikti"] else f"{ad}_coklu_anim"
            cikis = os.path.join(os.path.dirname(resim_yolu), klasor_adi)
            kare_sayisi = max(2, guvenli_int(d["kare_sayisi"], 8))

            self.arka_planda_calistir(
                lambda: motor.coklu_bolgesel_animasyon_uret(resim_yolu, cikis, bolge_ayarlari, kare_sayisi, self.log)
            )

        AyarPopup(f"Bölge Ayarları ({len(bolgeler)} Bölge)", alanlar, baslat).open()

    def menu_14_manuel_hizala(self):
        DosyaSeciciPopup(
            secim_modu="klasor",
            on_secim=lambda yol: ManuelHizalamaPopup(yol, log_cb=self.log).open()
        ).open()

    def menu_15_seffaf_silgi(self):
        DosyaSeciciPopup(
            secim_modu="klasor",
            on_secim=lambda yol: SeffafSilgiPopup(yol, log_cb=self.log).open()
        ).open()

if __name__ == "__main__":
    MedyaStudyosuApp().run()
