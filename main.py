import os
import threading
from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.uix.popup import Popup

import motor
from araclar import android_izinlerini_iste, DosyaSeciciPopup, RenkSeciciPopup

class AyarPopup(Popup):
    """Seçilen işlem için parametreleri alan dinamik ayar penceresi."""
    def __init__(self, baslik, alanlar, on_baslat, **kwargs):
        super().__init__(**kwargs)
        self.title = baslik
        self.size_hint = (0.94, 0.85)
        self.on_baslat = on_baslat
        self.degerler = {}
        self.widgetlar = {}

        ana = BoxLayout(orientation="vertical", spacing=8, padding=10)
        scroll = ScrollView()
        form = GridLayout(cols=1, spacing=8, size_hint_y=None)
        form.bind(minimum_height=form.setter("height"))

        for alan in alanlar:
            anahtar = alan["id"]
            tip = alan["tip"]
            etiket = alan["etiket"]

            satir = BoxLayout(size_hint_y=None, height="46dp", spacing=6)
            satir.add_widget(Label(text=etiket, size_hint_x=0.45, halign="left"))

            if tip == "metin":
                ti = TextInput(text=str(alan.get("varsayilan", "")), multiline=False)
                self.widgetlar[anahtar] = ti
                satir.add_widget(ti)

            elif tip == "secim":
                sp = Spinner(text=alan["secenekler"][0], values=alan["secenekler"])
                self.widgetlar[anahtar] = sp
                satir.add_widget(sp)

            elif tip == "klasor" or tip == "dosya":
                self.degerler[anahtar] = None
                btn = Button(text="Seçilmedi (Dokun)", background_color=(0.25, 0.45, 0.7, 1))
                filtre = alan.get("filtre", None)

                def ac(b=btn, k=anahtar, m=tip, f=filtre):
                    DosyaSeciciPopup(
                        secim_modu=m, filtre=f,
                        on_secim=lambda yol: self._yol_secildi(k, b, yol)
                    ).open()

                btn.bind(on_release=lambda *a, fn=ac: fn())
                satir.add_widget(btn)

            elif tip == "renk":
                varsayilan_rgb = alan.get("varsayilan", (255, 255, 255))
                self.degerler[anahtar] = varsayilan_rgb
                r, g, b = varsayilan_rgb
                btn = Button(
                    text=f"{r},{g},{b} ({motor.rgb_to_hex(varsayilan_rgb)})",
                    background_normal="",
                    background_color=(r / 255.0, g / 255.0, b / 255.0, 1),
                    color=(0, 0, 0, 1) if sum(varsayilan_rgb) > 382 else (1, 1, 1, 1)
                )

                def renk_ac(b=btn, k=anahtar):
                    RenkSeciciPopup(
                        on_renk_secildi=lambda rgb: self._renk_secildi(k, b, rgb)
                    ).open()

                btn.bind(on_release=lambda *a, fn=renk_ac: fn())
                satir.add_widget(btn)

            form.add_widget(satir)

        scroll.add_widget(form)
        ana.add_widget(scroll)

        alt = BoxLayout(size_hint_y=None, height="50dp", spacing=8)
        btn_iptal = Button(text="İptal", background_color=(0.7, 0.2, 0.2, 1))
        btn_ok = Button(text="[ İŞLEMİ BAŞLAT ]", background_color=(0.15, 0.65, 0.3, 1), bold=True)
        btn_iptal.bind(on_release=lambda *a: self.dismiss())
        btn_ok.bind(on_release=self._calistir)
        alt.add_widget(btn_iptal)
        alt.add_widget(btn_ok)
        ana.add_widget(alt)

        self.content = ana

    def _yol_secildi(self, anahtar, buton, yol):
        self.degerler[anahtar] = yol
        buton.text = os.path.basename(yol) or yol

    def _renk_secildi(self, anahtar, buton, rgb):
        self.degerler[anahtar] = rgb
        r, g, b = rgb
        buton.background_color = (r / 255.0, g / 255.0, b / 255.0, 1)
        buton.color = (0, 0, 0, 1) if (r * 299 + g * 587 + b * 114) / 1000 > 128 else (1, 1, 1, 1)
        buton.text = f"{r},{g},{b} ({motor.rgb_to_hex(rgb)})"

    def _calistir(self, *args):
        for k, w in self.widgetlar.items():
            self.degerler[k] = w.text.strip()
        self.dismiss()
        if self.on_baslat:
            self.on_baslat(self.degerler)

class MedyaStudyosuApp(App):
    def build(self):
        self.title = "Medya Stüdyosu"
        Clock.schedule_once(lambda dt: android_izinlerini_iste(), 0.5)

        ana = BoxLayout(orientation="vertical", padding=8, spacing=8)

        baslik = Label(
            text="MEDYA STÜDYOSU (OpenCV + FFmpeg)",
            size_hint_y=None, height="42dp", bold=True, font_size="17sp"
        )
        ana.add_widget(baslik)

        scroll_menu = ScrollView(size_hint_y=0.62)
        izgara = GridLayout(cols=1, spacing=6, size_hint_y=None)
        izgara.bind(minimum_height=izgara.setter("height"))

        menuler = [
            ("1. Resim Rengini Şeffaflaştır (Manuel / Otomatik)", self.menu_1_seffaf),
            ("2. Çoklu Kenar Kırpma (Üst, Alt, Sol, Sağ)", self.menu_2_kirp),
            ("3. Toplu Dosya İsimlerinden Metin Silme", self.menu_3_isim),
            ("4. GIF Dosyasını Düz Karelerine Ayır (PNG)", self.menu_4_gif_ayir),
            ("5. GIF Karelerini Roket Gövdesine Göre Ortala", self.menu_5_roket),
            ("6. Resimleri Döndür ve Aynala", self.menu_6_dondur),
            ("7. Şeffaflık Maskesi Çıkar & Düz Renk Yap", self.menu_7_maske),
            ("8. Resimleri Orantılı Boyutlandır", self.menu_8_boyut),
            ("9. Klasördeki Resimlerden GIF Üret", self.menu_9_gif_yap),
            ("10. Kanvas (Tuval) Boyutunu Genişlet", self.menu_10_kanvas),
            ("11. Bağımsız Renk Seçici & RGB Sürgü Paneli", self.menu_11_renk),
            ("12. Videoyu PNG Karelerine Ayır (Video -> PNG)", self.menu_12_video),
        ]

        for yazi, fonksiyon in menuler:
            btn = Button(
                text=yazi, size_hint_y=None, height="48dp",
                background_color=(0.18, 0.22, 0.28, 1), halign="left"
            )
            btn.bind(on_release=lambda *a, fn=fonksiyon: fn())
            izgara.add_widget(btn)

        scroll_menu.add_widget(izgara)
        ana.add_widget(scroll_menu)

        log_baslik = BoxLayout(size_hint_y=None, height="30dp")
        log_baslik.add_widget(Label(text="İŞLEM GÜNLÜĞÜ:", halign="left", bold=True))
        btn_temizle = Button(text="Temizle", size_hint_x=0.25)
        btn_temizle.bind(on_release=lambda *a: setattr(self.log_lbl, "text", ""))
        log_baslik.add_widget(btn_temizle)
        ana.add_widget(log_baslik)

        scroll_log = ScrollView(size_hint_y=0.38)
        self.log_lbl = Label(
            text="Hazır. Bir işlem seçin...\n", size_hint_y=None,
            halign="left", valign="top", font_size="13sp"
        )
        self.log_lbl.bind(texture_size=lambda inst, val: setattr(inst, "height", val[1]))
        self.log_lbl.bind(width=lambda inst, val: setattr(inst, "text_size", (val - 10, None)))
        scroll_log.add_widget(self.log_lbl)
        ana.add_widget(scroll_log)

        return ana

    def log(self, mesaj):
        Clock.schedule_once(lambda dt: self._log_ekle(str(mesaj)))

    def _log_ekle(self, metin):
        self.log_lbl.text += metin + "\n"

    def arka_planda_calistir(self, hedef_fn):
        self.log("[BEKLEYİN] İşlem başlatıldı...")
        threading.Thread(target=hedef_fn, daemon=True).start()

    def menu_1_seffaf(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Resim Klasörü:"},
            {"id": "yontem", "tip": "secim", "etiket": "Yöntem:", "secenekler": ["1-Klasik (Dış Arka Plan)", "2-Klasik (Tüm Renkler)", "3-Otomatik AI (GrabCut)"]},
            {"id": "renk", "tip": "renk", "etiket": "Silinecek Renk:"},
            {"id": "tol", "tip": "metin", "etiket": "Tolerans (0-100):", "varsayilan": "30"},
            {"id": "cikti", "tip": "metin", "etiket": "Çıktı Klasörü:", "varsayilan": "Seffaf_Sonuclar"},
        ]
        def baslat(d):
            if not d["klasor"]:
                return self.log("[HATA] Klasör seçilmedi!")
            kayit = os.path.join(d["klasor"], d["cikti"] or "Seffaf_Sonuclar")
            os.makedirs(kayit, exist_ok=True)
            resimler = [f for f in os.listdir(d["klasor"]) if f.lower().endswith(motor.DESTEKLENEN_RESIMLER)]
            def islem():
                for f in resimler:
                    yol = os.path.join(d["klasor"], f)
                    if d["yontem"].startswith("3"):
                        motor.resim_arka_planini_otomatik_sil_opencv(yol, kayit, self.log)
                    else:
                        mod = "sel" if d["yontem"].startswith("1") else "renk"
                        tol = int(d["tol"] or 30)
                        motor.resim_rengini_seffaf_yap_akilli(yol, d["renk"], kayit, tol, mod, self.log)
                self.log("[TAMAM] Tüm resimler tamamlandı!")
            self.arka_planda_calistir(islem)
        AyarPopup("Arka Plan Şeffaflaştır", alanlar, baslat).open()

    def menu_2_kirp(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Resim Klasörü:"},
            {"id": "ust", "tip": "metin", "etiket": "Üst Kırp (px):", "varsayilan": "0"},
            {"id": "alt", "tip": "metin", "etiket": "Alt Kırp (px):", "varsayilan": "0"},
            {"id": "sol", "tip": "metin", "etiket": "Sol Kırp (px):", "varsayilan": "0"},
            {"id": "sag", "tip": "metin", "etiket": "Sağ Kırp (px):", "varsayilan": "0"},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("[HATA] Klasör seçilmedi!")
            miktar = {1: int(d["ust"] or 0), 2: int(d["alt"] or 0), 3: int(d["sol"] or 0), 4: int(d["sag"] or 0)}
            self.arka_planda_calistir(lambda: motor.dinamik_kareleri_kirp(d["klasor"], f"{d['klasor']}_kirpilmis", miktar, self.log))
        AyarPopup("Çoklu Kenar Kırpma", alanlar, baslat).open()

    def menu_3_isim(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Hedef Klasör:"},
            {"id": "metin", "tip": "metin", "etiket": "Silinecek Metin:", "varsayilan": "_seffaf"},
        ]
        def baslat(d):
            if not d["klasor"] or not d["metin"]: return self.log("[HATA] Eksik bilgi!")
            self.arka_planda_calistir(lambda: self.log(f"[TAMAM] {motor.dosya_isimlerini_temizle(d['klasor'], d['metin'], self.log)} dosya düzenlendi."))
        AyarPopup("Dosya İsimlerinden Metin Sil", alanlar, baslat).open()

    def menu_4_gif_ayir(self):
        alanlar = [{"id": "gif", "tip": "dosya", "etiket": "GIF Dosyası:", "filtre": ["*.gif"]}]
        def baslat(d):
            if not d["gif"]: return self.log("[HATA] GIF seçilmedi!")
            ad, _ = os.path.splitext(os.path.basename(d["gif"]))
            cikis = os.path.join(os.path.dirname(d["gif"]), f"{ad}_kareleri")
            self.arka_planda_calistir(lambda: motor.gif_karelerini_ayir_ve_merkezle(d["gif"], cikis, odakli=False, log_cb=self.log))
        AyarPopup("GIF Karelerini Ayır", alanlar, baslat).open()

    def menu_5_roket(self):
        alanlar = [
            {"id": "gif", "tip": "dosya", "etiket": "GIF Dosyası:", "filtre": ["*.gif"]},
            {"id": "govde", "tip": "renk", "etiket": "Gövde Rengi:"},
            {"id": "kanat", "tip": "renk", "etiket": "Kanat Rengi:"},
            {"id": "boyut", "tip": "metin", "etiket": "Tuval (örn 600,600):", "varsayilan": "600,600"},
        ]
        def baslat(d):
            if not d["gif"]: return self.log("[HATA] GIF seçilmedi!")
            ad, _ = os.path.splitext(os.path.basename(d["gif"]))
            cikis = os.path.join(os.path.dirname(d["gif"]), f"{ad}_odakli")
            parca = d["boyut"].split(",")
            tuval = (int(parca[0]), int(parca[-1]))
            self.arka_planda_calistir(lambda: motor.gif_karelerini_ayir_ve_merkezle(d["gif"], cikis, True, d["govde"], d["kanat"], tuval, self.log))
        AyarPopup("GIF Roket Odaklama", alanlar, baslat).open()

    def menu_6_dondur(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Resim Klasörü:"},
            {"id": "yon", "tip": "secim", "etiket": "İşlem:", "secenekler": ["1: 90° Sola", "2: 90° Sağa", "3: 180° Döndür", "4: Yatay Aynala", "5: Dikey Aynala"]},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("[HATA] Klasör seçilmedi!")
            kod = d["yon"].split(":")[0]
            self.arka_planda_calistir(lambda: motor.toplu_dondur_ve_aynala(d["klasor"], kod, self.log))
        AyarPopup("Döndür ve Aynala", alanlar, baslat).open()

    def menu_7_maske(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Resim Klasörü:"},
            {"id": "renk", "tip": "renk", "etiket": "Arka Plan Rengi:"},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("[HATA] Klasör seçilmedi!")
            self.arka_planda_calistir(lambda: motor.maske_ve_duz_renk_uret(d["klasor"], d["renk"], self.log))
        AyarPopup("Maske & Düz Renk", alanlar, baslat).open()

    def menu_8_boyut(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Resim Klasörü:"},
            {"id": "tip", "tip": "secim", "etiket": "Referans:", "secenekler": ["Genişlik (px)", "Yükseklik (px)", "Yüzde (%)"]},
            {"id": "deger", "tip": "metin", "etiket": "Değer:", "varsayilan": "512"},
            {"id": "cikti", "tip": "metin", "etiket": "Çıktı Klasörü:", "varsayilan": "Boyutlandirilmis"},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("[HATA] Klasör seçilmedi!")
            val = float(d["deger"])
            yg = int(val) if "Genişlik" in d["tip"] else None
            yy = int(val) if "Yükseklik" in d["tip"] else None
            yz = (val / 100.0) if "Yüzde" in d["tip"] else None
            cikis = os.path.join(d["klasor"], d["cikti"] or "Boyutlandirilmis")
            self.arka_planda_calistir(lambda: motor.resimleri_orantili_boyutlandir(d["klasor"], cikis, yg, yy, yz, self.log))
        AyarPopup("Orantılı Boyutlandır", alanlar, baslat).open()

    def menu_9_gif_yap(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Kare Klasörü:"},
            {"id": "ad", "tip": "metin", "etiket": "GIF Adı:", "varsayilan": "animasyon"},
            {"id": "ms", "tip": "metin", "etiket": "Kare Süresi (ms):", "varsayilan": "100"},
            {"id": "dongu", "tip": "secim", "etiket": "Sonsuz Döngü:", "secenekler": ["Evet", "Hayır"]},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("[HATA] Klasör seçilmedi!")
            self.arka_planda_calistir(lambda: motor.toplu_resimden_gif_uret(d["klasor"], d["ad"], int(d["ms"] or 100), d["dongu"] == "Evet", self.log))
        AyarPopup("Resimlerden GIF Üret", alanlar, baslat).open()

    def menu_10_kanvas(self):
        alanlar = [
            {"id": "klasor", "tip": "klasor", "etiket": "Resim Klasörü:"},
            {"id": "boyut", "tip": "metin", "etiket": "Hedef (G,Y):", "varsayilan": "1080,1920"},
            {"id": "hiza", "tip": "secim", "etiket": "Hizalama (1-9):", "secenekler": ["5 (Tam Merkez)", "1 (Sol-Üst)", "2 (Orta-Üst)", "3 (Sağ-Üst)", "4 (Sol-Orta)", "6 (Sağ-Orta)", "7 (Sol-Alt)", "8 (Orta-Alt)", "9 (Sağ-Alt)"]},
            {"id": "dolgu", "tip": "secim", "etiket": "Dolgu Tipi:", "secenekler": ["Şeffaf (PNG)", "Düz Renk", "Kenar Uzat", "Kenar Yansıt"]},
            {"id": "renk", "tip": "renk", "etiket": "Düz Renk Seçimi:"},
            {"id": "cikti", "tip": "metin", "etiket": "Çıktı Klasörü:", "varsayilan": "Genisletilmis_Kanvas"},
        ]
        def baslat(d):
            if not d["klasor"]: return self.log("[HATA] Klasör seçilmedi!")
            hw, hh = map(int, d["boyut"].split(","))
            hiza = int(d["hiza"][0])
            dtip = "uzat" if "Uzat" in d["dolgu"] else ("yansit" if "Yansıt" in d["dolgu"] else "sabit")
            r, g, b = d["renk"]
            bgra = (b, g, r, 255) if d["dolgu"] == "Düz Renk" else (0, 0, 0, 0)
            cikis = os.path.join(d["klasor"], d["cikti"] or "Genisletilmis_Kanvas")
            self.arka_planda_calistir(lambda: motor.tuval_boyutunu_genislet_gelismis(d["klasor"], cikis, "hedef_boyut", None, hw, hh, hiza, dtip, bgra, self.log))
        AyarPopup("Kanvas Boyutunu Genişlet", alanlar, baslat).open()

    def menu_11_renk(self):
        RenkSeciciPopup(
            on_renk_secildi=lambda rgb: self.log(f"[RENK] Seçilen Renk -> RGB: {rgb} | HEX: {motor.rgb_to_hex(rgb)}")
        ).open()

    def menu_12_video(self):
        alanlar = [
            {"id": "video", "tip": "dosya", "etiket": "Video Dosyası:", "filtre": ["*.mp4", "*.avi", "*.mov", "*.mkv", "*.webm"]},
            {"id": "adim", "tip": "metin", "etiket": "Her Kaç Karede 1:", "varsayilan": "1"},
        ]
        def baslat(d):
            if not d["video"]: return self.log("[HATA] Video seçilmedi!")
            ad, _ = os.path.splitext(os.path.basename(d["video"]))
            cikis = os.path.join(os.path.dirname(d["video"]), f"{ad}_kareleri")
            self.arka_planda_calistir(lambda: motor.videoyu_png_karelerine_ayir(d["video"], cikis, int(d["adim"] or 1), self.log))
        AyarPopup("Videoyu PNG Karelerine Ayır", alanlar, baslat).open()

if __name__ == "__main__":
    MedyaStudyosuApp().run()
