# -*- coding: utf-8 -*-
import os
import sys
import random
import json
import math

from kivy.app import App
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.uix.scrollview import ScrollView
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.core.image import Image as CoreImage
from kivy.graphics import Color, Rectangle, PushMatrix, PopMatrix, Rotate, RoundedRectangle, Ellipse, Line
from kivy.animation import Animation
from kivy.config import Config

Config.set('graphics', 'resizable', '1')
Window.clearcolor = (0.12, 0.12, 0.12, 1)

from araclar import ANDROID_AVAILABLE, activity, force_fullscreen, AndroidKeyListener, set_screen_awake, request_all_files_access, ParticleEmitter
from motor import KivySpiderEntity

class CreatureOverlayApp(App):
    def build(self):
        Config.set('graphics', 'max_fps', '60')
        Config.set('graphics', 'vsync', '1')

        self.title = "Spider Android - Kumanda & 4 Tür Overlay"
        self.about_sparkles = []
        self.sparkle_spawn_timer = 0.0
        self.sparkle_layer = None

        self.SCREEN_WIDTH = Window.width if Window.width > 100 else 1080
        self.SCREEN_HEIGHT = Window.height if Window.height > 100 else 1920

        self.layout = FloatLayout()
        self.bg_layer = Widget()
        self.wall_layer = FloatLayout()
        self.gold_orb_layer = Widget()
        self.particle_layer = Widget()
        self.creature_layer = FloatLayout()
        self.ui_layer = FloatLayout()
        self.toggle_layer = FloatLayout()
        self.focus_layer = Widget()
        self.cursor_layer = Widget()

        self.layout.add_widget(self.bg_layer)
        self.layout.add_widget(self.gold_orb_layer)
        self.layout.add_widget(self.wall_layer)
        self.layout.add_widget(self.particle_layer)
        self.layout.add_widget(self.creature_layer)
        self.layout.add_widget(self.ui_layer)
        self.layout.add_widget(self.toggle_layer)
        self.layout.add_widget(self.focus_layer)
        self.layout.add_widget(self.cursor_layer)
        self.wall_layer.bind(on_touch_down=self.on_wall_touch)

        self.particle_emitter = ParticleEmitter(self.particle_layer.canvas)

        if ANDROID_AVAILABLE and activity:
            ext_dir = activity.getExternalFilesDir(None)
            if ext_dir:
                self.CONFIG_FILE = os.path.join(ext_dir.getAbsolutePath(), "settings_android.json")
            else:
                self.CONFIG_FILE = os.path.join(self.user_data_dir, "settings_android.json")
        else:
            self.CONFIG_FILE = "settings_android.json"

        self.settings = {
            "slot_indices": [ 0, 1, 2, 3 ],
            "active_type_count": 2,
            "selected_config_slot": 0,
            "start_program": 0,
            "creature_size": 120,
            "anim_speed": 80,
            "move_speed": 4,
            "max_creatures": 3,
            "image_facing": 0,
            "visual_offset": 15,
            "screen_awake": 0,
            "folder_settings": {},
            "super_speed_mult": 3.0,
            "current_hab_idx1": 0,
            "demo_duration": 20
        }
        self.load_settings()

        if "slot_indices" not in self.settings or len(self.settings["slot_indices"]) < 4:
            self.settings["slot_indices"] = [
                self.settings.get("animation_folder_idx", 0),
                self.settings.get("animation_folder_idx2", 1),
                2,
                3
            ]

        self.habitats_list = ["KARA", "HAVA", "DENIZ", "UZAY", "DIGER"]
        self.spider_list = []
        self.walls = []
        self.spider_active = True if self.settings["start_program"] == 1 else False
        self.current_view = "main"
        self.active_settings_tab = "visual"
        self.ui_visible = True

        self.focus_items = []
        self.focus_index = 0
        self.cursor_x = self.SCREEN_WIDTH / 2
        self.cursor_y = self.SCREEN_HEIGHT / 2
        self.cursor_vx = 0
        self.cursor_vy = 0

        self.demo_active = False
        self.demo_timer = 0.0
        self.demo_hab_idx = 0

        self.gold_orb = None
        self.gold_orb_timer = 0.0
        self.gold_orb_spawn_time = 20.0

        self.animation_folders = self.get_available_animation_folders()
        self.normalize_slots_for_habitat()
        self.sync_active_folder_settings()

        self.rebuild_toggle_button()
        self.rebuild_ui()
        self.update_background_image()
        self.apply_screen_awake_status()

        Clock.schedule_interval(self.update, 1.0 / 60.0)
        self.next_wall_time = random.uniform(6.0, 12.0)
        self.big_wall_active = False
        self.big_wall_pending_destroy = False
        self.big_wall_destroy_timer = 0.0
        self.wall_timer = 0
        self.big_wall_timer = 0
        self.big_wall_interval = 120.0

        Window.bind(on_resize=self.on_window_resize)
        Window.bind(
            on_key_down=self.on_key_down,
            on_key_up=self.on_key_up,
            on_joy_button_down=self.on_joy_button_down,
            on_joy_button_up=self.on_joy_button_up,
            on_joy_hat=self.on_joy_hat,
            on_joy_axis=self.on_joy_axis
        )

        if ANDROID_AVAILABLE:
            try:
                force_fullscreen()
                self._native_key_listener = AndroidKeyListener(self)

                @run_on_ui_thread
                def _attach_key_listener():
                    decor = activity.getWindow().getDecorView()
                    decor.setFocusable(True)
                    decor.setFocusableInTouchMode(True)
                    decor.requestFocus()
                    decor.setOnKeyListener(self._native_key_listener)
                _attach_key_listener()
            except Exception as e:
                print(f"Native Key Hata: {e}")

        return self.layout

    def update_focus_visual(self):
        self.focus_layer.canvas.clear()
        if not self.ui_visible or not self.focus_items:
            return
        self.focus_index = self.focus_index % len(self.focus_items)
        item = self.focus_items[self.focus_index]
        target = item["widget"] if isinstance(item, dict) else item
        if not target or not target.parent:
            return
        with self.focus_layer.canvas:
            Color(1.0, 0.85, 0.1, 0.95)
            Line(rounded_rectangle=(target.x - 4, target.y - 4, target.width + 8, target.height + 8, 12), width=2.5)

    def _handle_android_native_key(self, keyCode, action):
        if action == 0:
            self.on_key_down(Window, keyCode, 0, '', [])
        elif action == 1:
            self.on_key_up(Window, keyCode, 0)

    def on_joy_button_down(self, window, stickid, buttonid):
        if buttonid == 11:
            self.on_key_down(Window, 273, 0, '', [])
        elif buttonid == 12:
            self.on_key_down(Window, 274, 0, '', [])
        elif buttonid == 13:
            self.on_key_down(Window, 276, 0, '', [])
        elif buttonid == 14:
            self.on_key_down(Window, 275, 0, '', [])
        elif buttonid in (0, 1, 2, 96):
            self.on_key_down(Window, 13, 0, '', [])
        elif buttonid in (3, 4, 97, 111):
            self.on_key_down(Window, 27, 0, '', [])

    def on_joy_button_up(self, window, stickid, buttonid):
        if buttonid in (11, 12):
            self.cursor_vy = 0
        elif buttonid in (13, 14):
            self.cursor_vx = 0
        elif buttonid in (0, 1, 2, 96):
            self.on_key_up(Window, 13, 0)

    def on_joy_hat(self, window, stickid, hatid, value):
        x, y = value
        if y == 1:
            self.on_key_down(Window, 273, 0, '', [])
        elif y == -1:
            self.on_key_down(Window, 274, 0, '', [])
        elif x == -1:
            self.on_key_down(Window, 276, 0, '', [])
        elif x == 1:
            self.on_key_down(Window, 275, 0, '', [])
        elif x == 0 and y == 0:
            self.cursor_vx = 0
            self.cursor_vy = 0

    def on_joy_axis(self, window, stickid, axisid, value):
        if abs(value) > 15000:
            if axisid == 1:
                self.on_key_down(Window, 273 if value < 0 else 274, 0, '', [])
            elif axisid == 0:
                self.on_key_down(Window, 276 if value < 0 else 275, 0, '', [])
        else:
            self.cursor_vx = 0
            self.cursor_vy = 0

    def on_key_down(self, window, key, scancode, codepoint, modifier):
        KEY_UP = (273, 19, 1073741906)
        KEY_DOWN = (274, 20, 1073741905)
        KEY_LEFT = (276, 21, 1073741904)
        KEY_RIGHT = (275, 22, 1073741903)
        KEY_OK = (13, 32, 23, 66, 160, 1073741912)
        KEY_BACK = (27, 4, 1073742094)

        if key in KEY_BACK:
            if self.ui_visible and self.current_view != "main":
                self.switch_view("main")
            else:
                self.toggle_ui_visibility(None)
            return True

        if self.ui_visible and self.focus_items:
            self.focus_index = self.focus_index % len(self.focus_items)
            item = self.focus_items[self.focus_index]

            if key in KEY_UP:
                if isinstance(item, dict) and "tab_name" in item:
                    self.focus_index = len(self.focus_items) - 1
                elif isinstance(item, dict) and item.get("io_row") and self.focus_index > 0 and isinstance(self.focus_items[self.focus_index - 1], dict) and self.focus_items[self.focus_index - 1].get("io_row"):
                    self.focus_index = (self.focus_index - 2) % len(self.focus_items)
                else:
                    self.focus_index = (self.focus_index - 1) % len(self.focus_items)
                self.update_focus_visual()
                return True

            elif key in KEY_DOWN:
                if isinstance(item, dict) and "tab_name" in item:
                    sekme_sayisi = sum(1 for x in self.focus_items if isinstance(x, dict) and "tab_name" in x)
                    self.focus_index = sekme_sayisi % len(self.focus_items)
                elif isinstance(item, dict) and item.get("io_row") and (self.focus_index + 1) < len(self.focus_items) and isinstance(self.focus_items[self.focus_index + 1], dict) and self.focus_items[self.focus_index + 1].get("io_row"):
                    self.focus_index = (self.focus_index + 2) % len(self.focus_items)
                else:
                    self.focus_index = (self.focus_index + 1) % len(self.focus_items)
                self.update_focus_visual()
                return True

            elif key in KEY_LEFT:
                if isinstance(item, dict) and item.get("io_row"):
                    if self.focus_index > 0 and isinstance(self.focus_items[self.focus_index - 1], dict) and self.focus_items[self.focus_index - 1].get("io_row"):
                        self.focus_index -= 1
                        self.update_focus_visual()
                elif isinstance(item, dict) and "left" in item and not item["left"].disabled:
                    item["left"].trigger_action(duration=0.05)
                elif isinstance(item, dict) and "tab_name" in item:
                    sekmeler = ["visual", "types"]
                    yeni_idx = (sekmeler.index(item["tab_name"]) - 1) % len(sekmeler)
                    self.focus_index = yeni_idx
                    self._switch_tab_safe(sekmeler[yeni_idx])
                return True

            elif key in KEY_RIGHT:
                if isinstance(item, dict) and item.get("io_row"):
                    if (self.focus_index + 1) < len(self.focus_items) and isinstance(self.focus_items[self.focus_index + 1], dict) and self.focus_items[self.focus_index + 1].get("io_row"):
                        self.focus_index += 1
                        self.update_focus_visual()
                elif isinstance(item, dict) and "right" in item and not item["right"].disabled:
                    item["right"].trigger_action(duration=0.05)
                elif isinstance(item, dict) and "tab_name" in item:
                    sekmeler = ["visual", "types"]
                    yeni_idx = (sekmeler.index(item["tab_name"]) + 1) % len(sekmeler)
                    self.focus_index = yeni_idx
                    self._switch_tab_safe(sekmeler[yeni_idx])
                return True

            elif key in KEY_OK:
                target = item.get("ok") if isinstance(item, dict) else item
                if target and not getattr(target, "disabled", False):
                    target.trigger_action(duration=0.05)
                return True

        if not self.ui_visible:
            cursor_speed = 450
            if key in KEY_UP:
                self.cursor_vy = cursor_speed
                return True
            elif key in KEY_DOWN:
                self.cursor_vy = -cursor_speed
                return True
            elif key in KEY_LEFT:
                self.cursor_vx = -cursor_speed
                return True
            elif key in KEY_RIGHT:
                self.cursor_vx = cursor_speed
                return True
            elif key in KEY_OK:
                if not getattr(self, "remote_ok_held", False):
                    self.remote_ok_held = True
                    self.trigger_cursor_press()
                return True

        return False
        
    def on_key_up(self, window, key, scancode):
        KEY_UP = (273, 19, 1073741906)
        KEY_DOWN = (274, 20, 1073741905)
        KEY_LEFT = (276, 21, 1073741904)
        KEY_RIGHT = (275, 22, 1073741903)
        KEY_OK = (13, 32, 23, 66, 160, 1073741912)

        if key in KEY_UP or key in KEY_DOWN:
            self.cursor_vy = 0
        elif key in KEY_LEFT or key in KEY_RIGHT:
            self.cursor_vx = 0
        elif key in KEY_OK:
            self.remote_ok_held = False
            self.trigger_cursor_release()
        return False

    def trigger_cursor_press(self):
        for i, wall in enumerate(list(self.walls)):
            r = wall["rect"]
            if r[0] <= self.cursor_x <= r[0] + r[2] and r[1] <= self.cursor_y <= r[1] + r[3]:
                if wall.get("is_big", False):
                    self.big_wall_active = False
                    self.big_wall_pending_destroy = False
                    self.big_wall_timer = 0.0
                    for s in self.spider_list:
                        if s.is_orbiting:
                            s.is_orbiting = False
                            s.angle = random.uniform(0, 2 * math.pi)
                self.particle_emitter.spawn_shattered_wall(r, wall["color"])
                self.walls.pop(i)
                self.redraw_walls()
                return

        for s in list(self.spider_list):
            if s.x <= self.cursor_x <= s.x + s.size and s.y <= self.cursor_y <= s.y + s.size:
                s.is_grabbed = True
                s.grab_timer = 0.0
                s.grab_start_pos = (self.cursor_x, self.cursor_y)
                s.is_orbiting = False
                s.vx = 0
                s.vy = 0
                self.grabbed_by_remote = s
                return

    def trigger_cursor_release(self):
        s = getattr(self, 'grabbed_by_remote', None)
        if s and s in self.spider_list:
            s.is_grabbed = False
            s.grab_timer = 0.0
            if hasattr(s, 'body_color'):
                s.body_color.rgba = (1.0, 1.0, 1.0, 1.0)
            s.finalize_transforms(None)
            s.angle = random.uniform(0, 2 * math.pi)
            s.vx = math.cos(s.angle) * 1200.0
            s.vy = math.sin(s.angle) * 1200.0
            s.is_flung = True
        self.grabbed_by_remote = None

    def get_habitat_folders(self):
        hab_idx = self.settings.get("current_hab_idx1", 0)
        target_hab = self.habitats_list[hab_idx % len(self.habitats_list)]
        filtered = [f for f in self.animation_folders if self.get_folder_habitat(f) == target_hab]
        return filtered if filtered else ["default"]

    def normalize_slots_for_habitat(self):
        hab_folders = self.get_habitat_folders()
        max_avail = min(4, len(hab_folders))
        act_cnt = max(1, min(max_avail, self.settings.get("active_type_count", 2)))
        self.settings["active_type_count"] = act_cnt

        if self.settings.get("selected_config_slot", 0) >= act_cnt:
            self.settings["selected_config_slot"] = 0

        slots = self.settings.setdefault("slot_indices", [0, 1, 2, 3])
        used = []
        for s in range(4):
            idx = slots[s] % len(hab_folders)
            if s < act_cnt and len(hab_folders) >= act_cnt:
                deneme = 0
                while idx in used and deneme < len(hab_folders):
                    idx = (idx + 1) % len(hab_folders)
                    deneme += 1
            slots[s] = idx
            used.append(idx)

    def get_active_slot_folders(self):
        hab_folders = self.get_habitat_folders()
        act_cnt = max(1, min(4, self.settings.get("active_type_count", 1)))
        slots = self.settings.get("slot_indices", [0, 1, 2, 3])
        return [hab_folders[slots[i] % len(hab_folders)] for i in range(act_cnt)]

    def sync_active_folder_settings(self):
        self.normalize_slots_for_habitat()
        active_folders = self.get_active_slot_folders()
        for folder in active_folders:
            if folder not in self.settings["folder_settings"]:
                self.settings["folder_settings"][folder] = {
                    "move_speed": self.settings.get("move_speed", 4),
                    "anim_speed": self.settings.get("anim_speed", 80),
                    "max_creatures": self.settings.get("max_creatures", 3),
                    "image_facing": self.settings.get("image_facing", 0),
                    "visual_offset": self.settings.get("visual_offset", 15),
                    "creature_size": self.settings.get("creature_size", 120),
                    "bg_image_idx": self.settings.get("bg_image_idx", 0),
                    "super_speed_mult": self.settings.get("super_speed_mult", 3.0)
                }

        local = self.settings["folder_settings"][active_folders[0]]
        for key in ["move_speed", "anim_speed", "max_creatures", "image_facing", "visual_offset", "creature_size", "bg_image_idx", "super_speed_mult"]:
            if key in local:
                self.settings[key] = local[key]
    def get_folder_habitat(self, folder_name):
        if folder_name == "default":
            return "DIGER"
        if "/" in folder_name:
            prefix = folder_name.split("/")[0].upper()
            if prefix in ["KARA", "HAVA", "DENIZ", "UZAY", "DIGER"]:
                return prefix
        fn = folder_name.lower()
        if fn.startswith("diger") or "diger" in fn:
            return "DIGER"
        elif fn.startswith("kara") or "orumcek" in fn or "bocek" in fn:
            return "KARA"
        elif fn.startswith("hava") or "kus" in fn or "ucak" in fn:
            return "HAVA"
        elif fn.startswith("deniz") or "balik" in fn or "gemisi" in fn:
            return "DENIZ"
        elif fn.startswith("uzay") or "ufo" in fn or "roket" in fn:
            return "UZAY"
        return "DIGER"

    def clear_all_creatures_on_habitat_change(self):
        for spider in list(self.spider_list):
            try:
                spider.canvas_widget.canvas.clear()
                self.creature_layer.remove_widget(spider.canvas_widget)
            except Exception:
                pass
        self.spider_list.clear()

    def apply_screen_awake_status(self):
        set_screen_awake(self.settings.get("screen_awake", 0) == 1)

    def toggle_screen_awake(self, instance):
        current = self.settings.get("screen_awake", 0)
        self.settings["screen_awake"] = 1 if current == 0 else 0
        self.save_settings()
        self.apply_screen_awake_status()
        self.rebuild_ui()

    def load_settings(self):
        if os.path.exists(self.CONFIG_FILE):
            try:
                with open(self.CONFIG_FILE, "r", encoding="utf-8") as f:
                    self.settings.update(json.load(f))
            except Exception:
                pass

    def save_settings(self):
        try:
            with open(self.CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(self.settings, f)
        except Exception as e:
            print(f"Ayarlar kaydedilirken hata oluştu: {e}")

    def _set_btn_status(self, btn, text, is_ok, orig_text, orig_color):
        if not btn:
            return
        btn.text = text
        if hasattr(btn, "bg_color_inst"):
            btn.bg_color_inst.rgba = (0.13, 0.77, 0.36, 1) if is_ok else (0.93, 0.26, 0.26, 1)

        def _restore(dt):
            try:
                btn.text = orig_text
                if hasattr(btn, "bg_color_inst"):
                    btn.bg_color_inst.rgba = orig_color
            except Exception:
                pass

        Clock.schedule_once(_restore, 2.0)

    def _get_active_backup_path(self):
        if ANDROID_AVAILABLE:
            return "/storage/emulated/0/Download/spider_ayarlar.json"
        try:
            return os.path.join(os.path.abspath(self.user_data_dir), "spider_ayarlar.json")
        except Exception:
            return os.path.abspath("spider_ayarlar.json")

    def export_settings_saf(self, instance):
        orig_color = (0.2, 0.5, 0.7, 1)
        target_path = self._get_active_backup_path()
        try:
            dir_name = os.path.dirname(target_path)
            if dir_name:
                os.makedirs(dir_name, exist_ok=True)
            with open(target_path, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, indent=4, ensure_ascii=False)
            self._set_btn_status(instance, "Kaydedildi!", True, "Dışa Aktar", orig_color)
            if hasattr(self, "path_label") and self.path_label:
                self.path_label.text = f"[color=aaaaaa][b]Kayıt Yeri :[/b][/color]\n[color=ffd700][b]{target_path}[/b][/color]"
        except PermissionError:
            self._set_btn_status(instance, "İzin Gerekli!", False, "Dışa Aktar", orig_color)
            if hasattr(self, "path_label") and self.path_label:
                self.path_label.text = "[color=ff4444][b]Açılan ekrandan Tüm Dosyalara Erişim izni verin![/b][/color]"
            request_all_files_access()
        except Exception as e:
            self._set_btn_status(instance, "Hata!", False, "Dışa Aktar", orig_color)
            if hasattr(self, "path_label") and self.path_label:
                self.path_label.text = f"[color=ff4444][b]Hata: {e}[/b][/color]"

    def import_settings_saf(self, instance):
        orig_color = (0.6, 0.4, 0.2, 1)
        target_path = self._get_active_backup_path()
        try:
            if not os.path.exists(target_path):
                self._set_btn_status(instance, "Dosya Yok!", False, "Yükle", orig_color)
                if hasattr(self, "path_label") and self.path_label:
                    self.path_label.text = f"[color=ff4444][b]Bulunamadı: {target_path}[/b][/color]"
                return
            with open(target_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self.settings.update(data)
                self.animation_folders = self.get_available_animation_folders()
                if "folder_settings" in self.settings and isinstance(self.settings["folder_settings"], dict):
                    valid_folders = set(self.animation_folders)
                    self.settings["folder_settings"] = {
                        k: v for k, v in self.settings["folder_settings"].items() if k in valid_folders
                    }
                self.settings["current_hab_idx1"] = self.settings.get("current_hab_idx1", 0) % len(self.habitats_list)
                self.normalize_slots_for_habitat()
                self.save_settings()
                self.sync_active_folder_settings()
                self.clear_all_creatures_on_habitat_change()
                self.update_background_image()
                self.apply_screen_awake_status()
                self.rebuild_ui()
                self._set_btn_status(instance, "Yüklendi!", True, "Yükle", orig_color)
                if hasattr(self, "path_label") and self.path_label:
                    self.path_label.text = f"[color=45b870][b]Yüklendi: {target_path}[/b][/color]"
        except PermissionError:
            self._set_btn_status(instance, "İzin Gerekli!", False, "Yükle", orig_color)
            if hasattr(self, "path_label") and self.path_label:
                self.path_label.text = "[color=ff4444][b]Açılan ekrandan Tüm Dosyalara Erişim izni verin![/b][/color]"
            request_all_files_access()
        except Exception as e:
            self._set_btn_status(instance, "Hata!", False, "Yükle", orig_color)
            if hasattr(self, "path_label") and self.path_label:
                self.path_label.text = f"[color=ff4444][b]Hata: {e}[/b][/color]"

    def get_available_animation_folders(self):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        app = App.get_running_app()
        if app and hasattr(app, 'directory') and app.directory:
            base_dir = app.directory

        folders = ["default"]
        anims_path = os.path.join(base_dir, "anims")
        if os.path.exists(anims_path):
            for root, dirs, files in os.walk(anims_path):
                if any(f.rsplit('.', 1)[0].isdigit() for f in files if '.' in f):
                    rel_path = os.path.relpath(root, anims_path)
                    if rel_path != ".":
                        normalized_path = rel_path.replace("\\", "/")
                        if normalized_path not in folders:
                            folders.append(normalized_path)
        return folders

    def update_background_image(self):
        try:
            self.bg_layer.canvas.clear()
            base_dir = os.path.dirname(os.path.abspath(__file__))
            app = App.get_running_app()
            if app and hasattr(app, 'directory') and app.directory:
                base_dir = app.directory

            active_folders = self.get_active_slot_folders()
            chosen_folder = active_folders[0]
            anims_root = os.path.join(base_dir, "anims")
            theme_dir = anims_root
            target_hab, target_sf = None, None

            if chosen_folder != "default" and "/" in chosen_folder and os.path.exists(anims_root):
                hab, sf = chosen_folder.split("/")
                real_hab = next((d for d in os.listdir(anims_root) if d.lower() == hab.lower() and os.path.isdir(os.path.join(anims_root, d))), hab)
                hab_path = os.path.join(anims_root, real_hab)
                if os.path.exists(hab_path):
                    real_sf = next((d for d in os.listdir(hab_path) if d.lower() == sf.lower() and os.path.isdir(os.path.join(hab_path, d))), sf)
                    theme_dir = os.path.join(hab_path, real_sf)
                    target_hab, target_sf = real_hab, real_sf

            is_shared_bg = target_hab and target_hab.lower() in ["uzay", "deniz", "hava"]
            if is_shared_bg:
                theme_dir = os.path.join(anims_root, target_hab)
                target_sf = None

            is_portrait = Window.height >= Window.width
            bg_indices = set()
            if os.path.exists(theme_dir):
                for f_name in os.listdir(theme_dir):
                    fn_low = f_name.lower()
                    if fn_low.startswith("bg") and fn_low.endswith((".png", ".jpg", ".jpeg")):
                        clean = fn_low.rsplit(".", 1)[0][2:]
                        num_part = clean.split("_")[0]
                        if num_part == "":
                            bg_indices.add(0)
                        elif num_part.isdigit():
                            bg_indices.add(int(num_part))

            sorted_indices = sorted(bg_indices) if bg_indices else [0]
            local = self.settings["folder_settings"].get(chosen_folder, self.settings)
            raw_idx = local.get("bg_image_idx", 0)
            chosen_num = sorted_indices[raw_idx % len(sorted_indices)]
            suffix = "" if chosen_num == 0 else str(chosen_num)

            candidates = [
                os.path.join(theme_dir, f"bg{suffix}_v.png" if is_portrait else f"bg{suffix}_h.png"),
                os.path.join(theme_dir, f"bg{suffix}.png"),
                os.path.join(theme_dir, "bg.png"),
                os.path.join(base_dir, "anims", "bg.png")
            ]
            bg_path = next((p for p in candidates if os.path.exists(p)), None)
            if bg_path:
                bg_texture = CoreImage(bg_path).texture
                bg_texture.wrap = 'repeat'
                with self.bg_layer.canvas:
                    Color(1, 1, 1, 1)
                    Rectangle(pos=(0, 0), size=(Window.width, Window.height), texture=bg_texture)
        except Exception as e:
            print(f"Arka plan güncellenirken hata oluştu: {e}")

    def on_window_resize(self, window, width, height):
        self.SCREEN_WIDTH = width if width > 100 else 1080
        self.SCREEN_HEIGHT = height if height > 100 else 1920
        self.update_background_image()
        if hasattr(self, 'ui_layer'):
            self.rebuild_ui()
        if hasattr(self, 'toggle_layer'):
            self.rebuild_toggle_button()

    def rebuild_toggle_button(self):
        self.toggle_layer.clear_widgets()
        is_landscape = Window.width > Window.height

        if is_landscape:
            btn_w, btn_h = 0.085, 0.12
            pos_h = {'right': 0.99, 'top': 0.985}
            icon_size = max(44, int(Window.height * 0.08))
        else:
            btn_w, btn_h = 0.15, 0.08
            pos_h = {'x': 0.80, 'y': 0.90}
            icon_size = 110

        self.toggle_btn = Button(
            text="", size_hint=(btn_w, btn_h), pos_hint=pos_h,
            background_color=(0.2, 0.25, 0.33, 1), on_press=self.toggle_ui_visibility
        )
        with self.toggle_btn.canvas.after:
            Color(1, 1, 1, 1)
            icon_path = "eye.png" if self.ui_visible else "close.png"
            if os.path.exists(icon_path):
                self.toggle_btn.icon_rect = Rectangle(
                    texture=CoreImage(icon_path).texture,
                    size=(icon_size, icon_size),
                    pos=(0, 0)
                )

        def _update_toggle_icon(instance, value):
            if hasattr(instance, 'icon_rect'):
                instance.icon_rect.pos = (
                    instance.x + (instance.width - icon_size) / 2,
                    instance.y + (instance.height - icon_size) / 2
                )

        self.toggle_btn.bind(pos=_update_toggle_icon, size=_update_toggle_icon)
        self.toggle_layer.add_widget(self.toggle_btn)

        if getattr(self, 'demo_active', False) and not self.ui_visible:
            hab_colors = {"KARA": "45b870", "HAVA": "4dc3ff", "DENIZ": "00e5ff", "UZAY": "d580ff", "DIGER": "ff9933"}
            current_demo_hab = self.habitats_list[self.demo_hab_idx % len(self.habitats_list)]
            hab_hex = hab_colors.get(current_demo_hab, "ffffff")
            demo_dur = self.settings.get("demo_duration", 20)
            kalan_sure = max(1, int(demo_dur - self.demo_timer) + 1)

            self.mini_demo_label = Label(
                text=f"DEMO : [color={hab_hex}][b]{current_demo_hab}[/b][/color] ({kalan_sure} sn)",
                size_hint=(0.45 if is_landscape else 0.65, 0.08 if is_landscape else 0.06),
                pos_hint={'x': 0.03, 'top': 0.98} if is_landscape else {'x': 0.04, 'y': 0.91},
                font_size='15sp', color=(0.95, 0.75, 0.15, 1), bold=True, markup=True
            )
            with self.mini_demo_label.canvas.before:
                Color(0.05, 0.05, 0.05, 0.65)
                self.mini_demo_label.bg_rect = RoundedRectangle(pos=self.mini_demo_label.pos, size=self.mini_demo_label.size, radius=[12])

            def _update_mini_bg(instance, value):
                instance.bg_rect.pos = instance.pos
                instance.bg_rect.size = instance.size

            self.mini_demo_label.bind(pos=_update_mini_bg, size=_update_mini_bg)
            self.toggle_layer.add_widget(self.mini_demo_label)
        else:
            self.mini_demo_label = None
            
    def rebuild_ui(self):
        self.ui_layer.clear_widgets()
        self.focus_items = []
        if not self.ui_visible:
            Clock.schedule_once(lambda dt: self.update_focus_visual(), 0.05)
            return
        is_landscape = Window.width > Window.height
        btn_h = 0.072 if is_landscape else 0.050

        def create_visual_button(text, bg_color, y_pos, on_press_callback, x_pos=0.2, w_hint=0.6, custom_h=None):
            h_val = custom_h if custom_h is not None else btn_h
            btn = Button(
                text=text, size_hint=(w_hint, h_val), pos_hint={'x': x_pos, 'y': y_pos},
                font_size='14.5sp' if is_landscape else '15sp',
                background_color=(0, 0, 0, 0), markup=True
            )
            with btn.canvas.before:
                Color(*bg_color)
                btn.bg_rect = RoundedRectangle(pos=btn.pos, size=btn.size, radius=[12])

            def _update_rect(instance, value):
                instance.bg_rect.pos = instance.pos
                instance.bg_rect.size = instance.size

            btn.bind(pos=_update_rect, size=_update_rect)

            def _animate_press(instance):
                anim = Animation(size_hint_y=h_val * 0.88, duration=0.06, t='out_quad')

                def _on_anim_complete(*args):
                    anim_back = Animation(size_hint_y=h_val, duration=0.06, t='in_quad')
                    anim_back.bind(on_complete=lambda *x: on_press_callback(instance))
                    anim_back.start(instance)

                anim.bind(on_complete=_on_anim_complete)
                anim.start(instance)

            btn.bind(on_press=_animate_press)
            return btn

        if self.current_view == "main":
            hab_colors = {"KARA": "45b870", "HAVA": "4dc3ff", "DENIZ": "00e5ff", "UZAY": "d580ff", "DIGER": "ff9933"}

            if self.demo_active:
                current_demo_hab = self.habitats_list[self.demo_hab_idx % len(self.habitats_list)]
                hab_hex = hab_colors.get(current_demo_hab, "ffffff")
                demo_dur = self.settings.get("demo_duration", 20)
                kalan_sure = max(1, int(demo_dur - self.demo_timer) + 1)
                title_text = f"DEMO : [color={hab_hex}][b]{current_demo_hab}[/b][/color] ({kalan_sure} sn)"
                title_color = (0.95, 0.75, 0.15, 1)
                status_text = "Hareketi başlat (Demo Açık)"
                status_color = (0.45, 0.45, 0.45, 1)
            else:
                title_text = "Yaratık yürüyor" if self.spider_active else "Yaratık duruyor"
                title_color = (0.13, 0.77, 0.36, 1) if self.spider_active else (1, 1, 1, 1)
                status_text = "Hareketi durdur" if self.spider_active else "Hareketi başlat"
                status_color = (0.93, 0.26, 0.26, 1) if self.spider_active else (0.13, 0.77, 0.36, 1)

            self.title_label = Label(
                text=title_text,
                size_hint=(0.65 if is_landscape else 0.8, 0.09 if is_landscape else 0.06),
                pos_hint={'x': 0.175 if is_landscape else 0.1, 'y': 0.85 if is_landscape else 0.8},
                font_size='19sp', color=title_color, bold=True, markup=True
            )
            with self.title_label.canvas.before:
                Color(0.05, 0.05, 0.05, 0.5)
                self.title_bg = Rectangle(pos=self.title_label.pos, size=self.title_label.size)

            def _update_title_bg(instance, value):
                self.title_bg.pos = instance.pos
                self.title_bg.size = instance.size

            self.title_label.bind(pos=_update_title_bg, size=_update_title_bg)
            self.ui_layer.add_widget(self.title_label)

            if self.spider_active:
                demo_text = "Demo Modu (Hareket Açık)"
                demo_color = (0.45, 0.45, 0.45, 1)
            else:
                demo_text = "Demoyu Durdur" if self.demo_active else "Demo Modu"
                demo_color = (0.9, 0.5, 0.1, 1) if self.demo_active else (0.45, 0.35, 0.85, 1)

            if is_landscape:
                self.status_btn = create_visual_button(status_text, status_color, 0.66, self.toggle_spider, x_pos=0.14, w_hint=0.34, custom_h=0.11)
                self.demo_btn = create_visual_button(demo_text, demo_color, 0.66, self.toggle_demo_mode, x_pos=0.52, w_hint=0.34, custom_h=0.11)
                btn_ayarlar = create_visual_button("Ayarlar", (0.2, 0.25, 0.33, 1), 0.48, lambda x: self.switch_view("settings"), x_pos=0.14, w_hint=0.34, custom_h=0.11)
                btn_hakkinda = create_visual_button("Hakkında", (0.2, 0.5, 0.6, 1), 0.48, lambda x: self.switch_view("about"), x_pos=0.52, w_hint=0.34, custom_h=0.11)
                btn_cikis = create_visual_button("Çıkış", (0.93, 0.26, 0.26, 1), 0.28, lambda x: sys.exit(), x_pos=0.33, w_hint=0.34, custom_h=0.11)
            else:
                self.status_btn = create_visual_button(status_text, status_color, 0.64, self.toggle_spider)
                self.demo_btn = create_visual_button(demo_text, demo_color, 0.55, self.toggle_demo_mode)
                btn_ayarlar = create_visual_button("Ayarlar", (0.2, 0.25, 0.33, 1), 0.46, lambda x: self.switch_view("settings"))
                btn_hakkinda = create_visual_button("Hakkında", (0.2, 0.5, 0.6, 1), 0.37, lambda x: self.switch_view("about"))
                btn_cikis = create_visual_button("Çıkış", (0.93, 0.26, 0.26, 1), 0.28, lambda x: sys.exit())

            self.status_btn.disabled = self.demo_active
            self.status_btn.disabled_color = (0.75, 0.75, 0.75, 1)
            self.ui_layer.add_widget(self.status_btn)

            self.demo_btn.disabled = self.spider_active
            self.demo_btn.disabled_color = (0.75, 0.75, 0.75, 1)
            self.ui_layer.add_widget(self.demo_btn)

            self.ui_layer.add_widget(btn_ayarlar)
            self.ui_layer.add_widget(btn_hakkinda)
            self.ui_layer.add_widget(btn_cikis)
            self.focus_items = [self.status_btn, self.demo_btn, btn_ayarlar, btn_hakkinda, btn_cikis]

        elif self.current_view == "settings":
            self.normalize_slots_for_habitat()
            hab_folders = self.get_habitat_folders()
            active_folders = self.get_active_slot_folders()
            act_cnt = len(active_folders)
            sel_slot = self.settings.get("selected_config_slot", 0) % act_cnt
            target_folder = active_folders[sel_slot]

            local_cfg = self.settings["folder_settings"].setdefault(target_folder, {
                "move_speed": 4, "anim_speed": 80, "max_creatures": 3,
                "image_facing": 0, "visual_offset": 15, "creature_size": 120,
                "bg_image_idx": 0, "super_speed_mult": 3.0
            })

            tab_y = 0.855 if is_landscape else 0.83
            tab_h = 0.075 if is_landscape else 0.05
            tab1_x = 0.04 if is_landscape else 0.07
            tab2_x = 0.455 if is_landscape else 0.52
            tab_w = 0.405 if is_landscape else 0.41

            btn_tab1 = Button(text="Genel / Çevre", size_hint=(tab_w, tab_h), pos_hint={'x': tab1_x, 'y': tab_y}, font_size='15sp', bold=True, background_color=(0, 0, 0, 0))
            with btn_tab1.canvas.before:
                Color(*(0.13, 0.77, 0.36, 1) if self.active_settings_tab == "visual" else (0.2, 0.25, 0.33, 1))
                btn_tab1.bg_rect = RoundedRectangle(pos=btn_tab1.pos, size=btn_tab1.size, radius=[10])

            btn_tab2 = Button(text="Tür Ayarları (1-4)", size_hint=(tab_w, tab_h), pos_hint={'x': tab2_x, 'y': tab_y}, font_size='15sp', bold=True, background_color=(0, 0, 0, 0))
            with btn_tab2.canvas.before:
                Color(*(0.13, 0.77, 0.36, 1) if self.active_settings_tab == "types" else (0.2, 0.25, 0.33, 1))
                btn_tab2.bg_rect = RoundedRectangle(pos=btn_tab2.pos, size=btn_tab2.size, radius=[10])

            def _update_tab_rect(inst, val):
                inst.bg_rect.pos = inst.pos
                inst.bg_rect.size = inst.size

            btn_tab1.bind(pos=_update_tab_rect, size=_update_tab_rect)
            btn_tab2.bind(pos=_update_tab_rect, size=_update_tab_rect)
            btn_tab1.bind(on_press=lambda x: Clock.schedule_once(lambda dt: self._switch_tab_safe("visual")))
            btn_tab2.bind(on_press=lambda x: Clock.schedule_once(lambda dt: self._switch_tab_safe("types")))
            self.ui_layer.add_widget(btn_tab1)
            self.ui_layer.add_widget(btn_tab2)

            self.focus_items.append({"widget": btn_tab1, "ok": btn_tab1, "tab_name": "visual"})
            self.focus_items.append({"widget": btn_tab2, "ok": btn_tab2, "tab_name": "types"})

            def _setup_setting_row(label, btn_m, btn_p, y_pos, bg_m_color=(0.2, 0.25, 0.33, 1), bg_p_color=(0.2, 0.25, 0.33, 1), row_h=None, col=0):
                rh = row_h if row_h is not None else (0.084 if is_landscape else 0.046)
                if is_landscape and col in (1, 2):
                    base_x = 0.04 if col == 1 else 0.51
                    lbl_w = 0.27
                    bm_x = base_x + lbl_w + 0.01
                    bp_x = bm_x + 0.085
                    bw = 0.075
                elif is_landscape:
                    base_x = 0.04
                    lbl_w = 0.65
                    bm_x = 0.71
                    bp_x = 0.84
                    bw = 0.12
                else:
                    base_x = 0.07
                    lbl_w = 0.58
                    bm_x = 0.67
                    bp_x = 0.81
                    bw = 0.12

                btn_m.size_hint = (bw, rh)
                btn_m.pos_hint = {'x': bm_x, 'y': y_pos}
                btn_m.font_size = '17sp'
                btn_m.background_color = (0, 0, 0, 0)

                btn_p.size_hint = (bw, rh)
                btn_p.pos_hint = {'x': bp_x, 'y': y_pos}
                btn_p.font_size = '17sp'
                btn_p.background_color = (0, 0, 0, 0)

                label.size_hint = (lbl_w, rh)

                label.pos_hint = {'x': base_x, 'y': y_pos}
                label.font_size = '13sp' if is_landscape else '13.5sp'
                label.halign = 'center'
                label.valign = 'middle'
                label.bind(size=lambda s, w: setattr(s, 'text_size', s.size))

                with label.canvas.before:
                    Color(0.05, 0.05, 0.05, 0.80)
                    label.bg_rect = RoundedRectangle(pos=label.pos, size=label.size, radius=[10])
                with btn_m.canvas.before:
                    Color(*bg_m_color)
                    btn_m.bg_rect = RoundedRectangle(pos=btn_m.pos, size=btn_m.size, radius=[10])
                with btn_p.canvas.before:
                    Color(*bg_p_color)
                    btn_p.bg_rect = RoundedRectangle(pos=btn_p.pos, size=btn_p.size, radius=[10])

                def _update_bg(inst, val):
                    inst.bg_rect.pos = inst.pos
                    inst.bg_rect.size = inst.size

                label.bind(pos=_update_bg, size=_update_bg)
                btn_m.bind(pos=_update_bg, size=_update_bg)
                btn_p.bind(pos=_update_bg, size=_update_bg)
                self.focus_items.append({"widget": label, "left": btn_m, "right": btn_p})

            if self.active_settings_tab == "visual":
                if is_landscape:
                    r_h = 0.084
                    step = 0.098
                    y_sol = 0.745

                    hab_idx1 = self.settings.get("current_hab_idx1", 0) % len(self.habitats_list)
                    current_hab1 = self.habitats_list[hab_idx1]
                    hab_lbl = Label(text=f"Sınıf: [color=45b870][b]{current_hab1}[/b][/color] ({len(hab_folders)})", markup=True)
                    h_m, h_p = Button(text="<"), Button(text=">")
                    _setup_setting_row(hab_lbl, h_m, h_p, y_sol, row_h=r_h, col=1)
                    h_m.bind(on_press=lambda x: self.change_habitat_class_step(-1))
                    h_p.bind(on_press=lambda x: self.change_habitat_class_step(1))
                    self.ui_layer.add_widget(hab_lbl); self.ui_layer.add_widget(h_m); self.ui_layer.add_widget(h_p)
                    y_sol -= step

                    for s_idx in range(act_cnt):
                        f_name = active_folders[s_idx].split("/")[-1].upper()
                        t_lbl = Label(text=f"{s_idx + 1}. Tür: [b]{f_name}[/b]", markup=True)
                        tm, tp = Button(text="<"), Button(text=">")
                        _setup_setting_row(t_lbl, tm, tp, y_sol, row_h=r_h, col=1)
                        tm.bind(on_press=lambda x, si=s_idx: self.change_slot_folder_step(si, -1))
                        tp.bind(on_press=lambda x, si=s_idx: self.change_slot_folder_step(si, 1))
                        self.ui_layer.add_widget(t_lbl); self.ui_layer.add_widget(tm); self.ui_layer.add_widget(tp)
                        y_sol -= step

                    y_sag = 0.745
                    max_avail = min(4, len(hab_folders))
                    cnt_lbl = Label(text=f"Tür Sayısı: [color=4dc3ff][b]{act_cnt}/{max_avail}[/b][/color]", markup=True)
                    cnt_m, cnt_p = Button(text="-"), Button(text="+")
                    _setup_setting_row(cnt_lbl, cnt_m, cnt_p, y_sag, row_h=r_h, col=2)
                    cnt_m.bind(on_press=lambda x: self.change_active_type_count(-1))
                    cnt_p.bind(on_press=lambda x: self.change_active_type_count(1))
                    self.ui_layer.add_widget(cnt_lbl); self.ui_layer.add_widget(cnt_m); self.ui_layer.add_widget(cnt_p)
                    y_sag -= step

                    bg_display_text = "bg" if self.settings.get("bg_image_idx", 0) == 0 else f"Tema {self.settings.get('bg_image_idx', 0)}"
                    bg_lbl = Label(text=f"Arka Plan: [color=e0a040][b]{bg_display_text}[/b][/color]", markup=True)
                    bgm, bgp = Button(text="<"), Button(text=">")
                    _setup_setting_row(bg_lbl, bgm, bgp, y_sag, (0.7, 0.5, 0.2, 1), (0.7, 0.5, 0.2, 1), row_h=r_h, col=2)
                    bgm.bind(on_press=lambda x: self.change_bg_image_step(-1))
                    bgp.bind(on_press=lambda x: self.change_bg_image_step(1))
                    self.ui_layer.add_widget(bg_lbl); self.ui_layer.add_widget(bgm); self.ui_layer.add_widget(bgp)
                    y_sag -= step

                    demo_dur = self.settings.get("demo_duration", 20)
                    dd_lbl = Label(text=f"Demo: [color=4dc3ff][b]{demo_dur} sn[/b][/color]", markup=True)
                    ddm, ddp = Button(text="<"), Button(text=">")
                    _setup_setting_row(dd_lbl, ddm, ddp, y_sag, (0.28, 0.22, 0.55, 1), (0.28, 0.22, 0.55, 1), row_h=r_h, col=2)
                    ddm.bind(on_press=lambda x: self.change_demo_duration_step(-1))
                    ddp.bind(on_press=lambda x: self.change_demo_duration_step(1))
                    self.ui_layer.add_widget(dd_lbl); self.ui_layer.add_widget(ddm); self.ui_layer.add_widget(ddp)
                    y_sag -= step

                    btn_export = Button(text="Dışa Aktar", size_hint=(0.215, r_h), pos_hint={'x': 0.51, 'y': y_sag}, font_size='13.5sp', bold=True, background_color=(0, 0, 0, 0))
                    btn_import = Button(text="Yükle", size_hint=(0.215, r_h), pos_hint={'x': 0.745, 'y': y_sag}, font_size='13.5sp', bold=True, background_color=(0, 0, 0, 0))
                    with btn_export.canvas.before:
                        btn_export.bg_color_inst = Color(0.2, 0.5, 0.7, 1)
                        btn_export.bg_rect = RoundedRectangle(pos=btn_export.pos, size=btn_export.size, radius=(10,))
                    with btn_import.canvas.before:
                        btn_import.bg_color_inst = Color(0.6, 0.4, 0.2, 1)
                        btn_import.bg_rect = RoundedRectangle(pos=btn_import.pos, size=btn_import.size, radius=(10,))

                    def _upd_io(inst, val):
                        inst.bg_rect.pos = inst.pos
                        inst.bg_rect.size = inst.size

                    btn_export.bind(pos=_upd_io, size=_upd_io, on_press=self.export_settings_saf)
                    btn_import.bind(pos=_upd_io, size=_upd_io, on_press=self.import_settings_saf)
                    self.ui_layer.add_widget(btn_export); self.ui_layer.add_widget(btn_import)

                    self.focus_items.append({"widget": btn_export, "ok": btn_export, "io_row": True})
                    self.focus_items.append({"widget": btn_import, "ok": btn_import, "io_row": True})

                    self.path_label = Label(
                        text=f"[color=ffd700][b]{self._get_active_backup_path()}[/b][/color]",
                        size_hint=(0.92, 0.075),
                        pos_hint={'x': 0.04, 'y': 0.145},
                        font_size='11.5sp',
                        halign='center',
                        valign='middle',
                        markup=True
                    )
                    self.path_label.bind(size=lambda s, w: setattr(s, 'text_size', (s.width - 12, s.height)))

                    def _ciz_path_arkaplan(*args):
                        if not getattr(self, 'path_label', None):
                            return
                        self.path_label.canvas.before.clear()
                        with self.path_label.canvas.before:
                            Color(0.05, 0.05, 0.05, 0.85)
                            RoundedRectangle(pos=self.path_label.pos, size=self.path_label.size, radius=[10])

                    self.path_label.bind(pos=_ciz_path_arkaplan, size=_ciz_path_arkaplan)
                    self.ui_layer.add_widget(self.path_label)
                    Clock.schedule_once(_ciz_path_arkaplan, 0.05)
                else:
                    cur_y = 0.765
                    step_y = 0.056

                    hab_idx1 = self.settings.get("current_hab_idx1", 0) % len(self.habitats_list)
                    current_hab1 = self.habitats_list[hab_idx1]
                    hab_lbl = Label(text=f"Sınıf: [color=45b870][b]{current_hab1}[/b][/color] ({len(hab_folders)} Tür)", markup=True)
                    h_m, h_p = Button(text="<"), Button(text=">")
                    _setup_setting_row(hab_lbl, h_m, h_p, cur_y, row_h=0.046)
                    h_m.bind(on_press=lambda x: self.change_habitat_class_step(-1))
                    h_p.bind(on_press=lambda x: self.change_habitat_class_step(1))
                    self.ui_layer.add_widget(hab_lbl); self.ui_layer.add_widget(h_m); self.ui_layer.add_widget(h_p)
                    cur_y -= step_y

                    max_avail = min(4, len(hab_folders))
                    cnt_lbl = Label(text=f"Aynı Anda Tür Sayısı: [color=4dc3ff][b]{act_cnt} / {max_avail}[/b][/color]", markup=True)
                    cnt_m, cnt_p = Button(text="-"), Button(text="+")
                    _setup_setting_row(cnt_lbl, cnt_m, cnt_p, cur_y, row_h=0.046)
                    cnt_m.bind(on_press=lambda x: self.change_active_type_count(-1))
                    cnt_p.bind(on_press=lambda x: self.change_active_type_count(1))
                    self.ui_layer.add_widget(cnt_lbl); self.ui_layer.add_widget(cnt_m); self.ui_layer.add_widget(cnt_p)
                    cur_y -= step_y

                    for s_idx in range(act_cnt):
                        f_name = active_folders[s_idx].split("/")[-1].upper()
                        t_lbl = Label(text=f"{s_idx + 1}. Tür: [b]{f_name}[/b]", markup=True)
                        tm, tp = Button(text="<"), Button(text=">")
                        _setup_setting_row(t_lbl, tm, tp, cur_y, row_h=0.046)
                        tm.bind(on_press=lambda x, si=s_idx: self.change_slot_folder_step(si, -1))
                        tp.bind(on_press=lambda x, si=s_idx: self.change_slot_folder_step(si, 1))
                        self.ui_layer.add_widget(t_lbl); self.ui_layer.add_widget(tm); self.ui_layer.add_widget(tp)
                        cur_y -= step_y

                    bg_display_text = "Varsayılan (bg)" if self.settings.get("bg_image_idx", 0) == 0 else f"Tema {self.settings.get('bg_image_idx', 0)}"
                    bg_lbl = Label(text=f"Arka Plan: [color=e0a040][b]{bg_display_text}[/b][/color]", markup=True)
                    bgm, bgp = Button(text="<"), Button(text=">")
                    _setup_setting_row(bg_lbl, bgm, bgp, cur_y, (0.7, 0.5, 0.2, 1), (0.7, 0.5, 0.2, 1), row_h=0.046)
                    bgm.bind(on_press=lambda x: self.change_bg_image_step(-1))
                    bgp.bind(on_press=lambda x: self.change_bg_image_step(1))
                    self.ui_layer.add_widget(bg_lbl); self.ui_layer.add_widget(bgm); self.ui_layer.add_widget(bgp)
                    cur_y -= step_y

                    demo_dur = self.settings.get("demo_duration", 20)
                    dd_lbl = Label(text=f"Demo Süresi: [color=4dc3ff][b]{demo_dur} sn[/b][/color]", markup=True)
                    ddm, ddp = Button(text="<"), Button(text=">")
                    _setup_setting_row(dd_lbl, ddm, ddp, cur_y, (0.28, 0.22, 0.55, 1), (0.28, 0.22, 0.55, 1), row_h=0.046)
                    ddm.bind(on_press=lambda x: self.change_demo_duration_step(-1))
                    ddp.bind(on_press=lambda x: self.change_demo_duration_step(1))
                    self.ui_layer.add_widget(dd_lbl); self.ui_layer.add_widget(ddm); self.ui_layer.add_widget(ddp)
                    cur_y -= step_y

                    btn_export = Button(text="Dışa Aktar", size_hint=(0.41, 0.044), pos_hint={'x': 0.07, 'y': cur_y}, font_size='14sp', bold=True, background_color=(0, 0, 0, 0))
                    btn_import = Button(text="Yükle", size_hint=(0.41, 0.044), pos_hint={'x': 0.52, 'y': cur_y}, font_size='14sp', bold=True, background_color=(0, 0, 0, 0))
                    with btn_export.canvas.before:
                        btn_export.bg_color_inst = Color(0.2, 0.5, 0.7, 1)
                        btn_export.bg_rect = RoundedRectangle(pos=btn_export.pos, size=btn_export.size, radius=(12,))
                    with btn_import.canvas.before:
                        btn_import.bg_color_inst = Color(0.6, 0.4, 0.2, 1)
                        btn_import.bg_rect = RoundedRectangle(pos=btn_import.pos, size=btn_import.size, radius=(12,))

                    def _upd_io(inst, val):
                        inst.bg_rect.pos = inst.pos
                        inst.bg_rect.size = inst.size

                    btn_export.bind(pos=_upd_io, size=_upd_io, on_press=self.export_settings_saf)
                    btn_import.bind(pos=_upd_io, size=_upd_io, on_press=self.import_settings_saf)
                    self.ui_layer.add_widget(btn_export); self.ui_layer.add_widget(btn_import)

                    self.focus_items.append({"widget": btn_export, "ok": btn_export, "io_row": True})
                    self.focus_items.append({"widget": btn_import, "ok": btn_import, "io_row": True})

                    self.path_label = Label(
                        text=f"[color=aaaaaa][b]Kayıt Yeri :[/b][/color]\n[color=ffd700][b]{self._get_active_backup_path()}[/b][/color]",
                        size_hint=(0.86, 0.050), pos_hint={'x': 0.07, 'y': cur_y - 0.056},
                        font_size='11sp', halign='center', valign='middle', markup=True
                    )
                    self.path_label.bind(size=lambda s, w: setattr(s, 'text_size', (s.width - 16, s.height)))

                    def _ciz_path_arkaplan_v(*args):
                        if not getattr(self, 'path_label', None):
                            return
                        self.path_label.canvas.before.clear()
                        with self.path_label.canvas.before:
                            Color(0.05, 0.05, 0.05, 0.88)
                            RoundedRectangle(pos=self.path_label.pos, size=self.path_label.size, radius=[10])

                    self.path_label.bind(pos=_ciz_path_arkaplan_v, size=_ciz_path_arkaplan_v)
                    self.ui_layer.add_widget(self.path_label)
                    Clock.schedule_once(_ciz_path_arkaplan_v, 0.05)

            elif self.active_settings_tab == "types":
                kisa_ad = target_folder.split("/")[-1].upper()
                r_h = 0.084 if is_landscape else 0.050
                ys = [0.745, 0.647, 0.549, 0.451] if is_landscape else [0.75, 0.675, 0.60, 0.525, 0.45, 0.375, 0.30, 0.225]

                slot_lbl = Label(text=f"[color=45b870][b]{sel_slot + 1}. Tür: {kisa_ad}[/b][/color]", markup=True)
                sl_m, sl_p = Button(text="<"), Button(text=">")
                _setup_setting_row(slot_lbl, sl_m, sl_p, ys[0], (0.18, 0.48, 0.35, 1), (0.18, 0.48, 0.35, 1), row_h=r_h, col=1 if is_landscape else 0)
                sl_m.bind(on_press=lambda x: self.change_selected_config_slot(-1))
                sl_p.bind(on_press=lambda x: self.change_selected_config_slot(1))
                self.ui_layer.add_widget(slot_lbl); self.ui_layer.add_widget(sl_m); self.ui_layer.add_widget(sl_p)

                sz_lbl = Label(text=f"Boyut: {local_cfg.get('creature_size', 120)} px")
                szm, szp = Button(text="-"), Button(text="+")
                _setup_setting_row(sz_lbl, szm, szp, ys[1], row_h=r_h, col=1 if is_landscape else 0)
                self._check_button_edge_colors_v2("creature_size", 40, 400, szm, szp, local_cfg)
                szm.bind(on_press=lambda x: self.update_stat_live("creature_size", -10, 40, 400, sz_lbl, "Boyut: ", " px", szm, szp))
                szp.bind(on_press=lambda x: self.update_stat_live("creature_size", 10, 40, 400, sz_lbl, "Boyut: ", " px", szm, szp))
                self.ui_layer.add_widget(sz_lbl); self.ui_layer.add_widget(szm); self.ui_layer.add_widget(szp)

                sp_lbl = Label(text=f"Hız: {local_cfg.get('move_speed', 4)}")
                spm, spp = Button(text="-"), Button(text="+")
                _setup_setting_row(sp_lbl, spm, spp, ys[2], row_h=r_h, col=1 if is_landscape else 0)
                self._check_button_edge_colors_v2("move_speed", 1, 15, spm, spp, local_cfg)
                spm.bind(on_press=lambda x: self.update_stat_live("move_speed", -1, 1, 15, sp_lbl, "Hız: ", "", spm, spp))
                spp.bind(on_press=lambda x: self.update_stat_live("move_speed", 1, 1, 15, sp_lbl, "Hız: ", "", spm, spp))
                self.ui_layer.add_widget(sp_lbl); self.ui_layer.add_widget(spm); self.ui_layer.add_widget(spp)

                an_lbl = Label(text=f"Anim Hızı: {local_cfg.get('anim_speed', 80)} ms")
                anm, anp = Button(text="-"), Button(text="+")
                _setup_setting_row(an_lbl, anm, anp, ys[3], row_h=r_h, col=1 if is_landscape else 0)
                self._check_button_edge_colors_v2("anim_speed", 20, 300, anm, anp, local_cfg)
                anm.bind(on_press=lambda x: self.update_stat_live("anim_speed", -10, 20, 300, an_lbl, "Anim Hızı: ", " ms", anm, anp))
                anp.bind(on_press=lambda x: self.update_stat_live("anim_speed", 10, 20, 300, an_lbl, "Anim Hızı: ", " ms", anm, anp))
                self.ui_layer.add_widget(an_lbl); self.ui_layer.add_widget(anm); self.ui_layer.add_widget(anp)

                cnt_lbl = Label(text=f"Toplam Sayı: {local_cfg.get('max_creatures', 3)}")
                cm, cp = Button(text="-"), Button(text="+")
                _setup_setting_row(cnt_lbl, cm, cp, ys[0] if is_landscape else ys[4], row_h=r_h, col=2 if is_landscape else 0)
                self._check_button_edge_colors_v2("max_creatures", 1, 30, cm, cp, local_cfg)
                cm.bind(on_press=lambda x: self.update_stat_live("max_creatures", -1, 1, 30, cnt_lbl, "Toplam Sayı: ", "", cm, cp))
                cp.bind(on_press=lambda x: self.update_stat_live("max_creatures", 1, 1, 30, cnt_lbl, "Toplam Sayı: ", "", cm, cp))
                self.ui_layer.add_widget(cnt_lbl); self.ui_layer.add_widget(cm); self.ui_layer.add_widget(cp)

                of_lbl = Label(text=f"Ofset: {local_cfg.get('visual_offset', 15)} px")
                ofm, ofp = Button(text="-"), Button(text="+")
                _setup_setting_row(of_lbl, ofm, ofp, ys[1] if is_landscape else ys[5], row_h=r_h, col=2 if is_landscape else 0)
                self._check_button_edge_colors_v2("visual_offset", 0, 50, ofm, ofp, local_cfg)
                ofm.bind(on_press=lambda x: self.update_stat_live("visual_offset", -5, 0, 50, of_lbl, "Ofset: ", " px", ofm, ofp))
                ofp.bind(on_press=lambda x: self.update_stat_live("visual_offset", 5, 0, 50, of_lbl, "Ofset: ", " px", ofm, ofp))
                self.ui_layer.add_widget(of_lbl); self.ui_layer.add_widget(ofm); self.ui_layer.add_widget(ofp)

                face_deg = local_cfg.get("image_facing", 0) * 90
                fc_lbl = Label(text=f"Görsel Açısı: {face_deg}°")
                fcm, fcp = Button(text="<"), Button(text=">")
                _setup_setting_row(fc_lbl, fcm, fcp, ys[2] if is_landscape else ys[6], row_h=r_h, col=2 if is_landscape else 0)
                fcm.bind(on_press=lambda x: self.change_slot_face_step(-1))
                fcp.bind(on_press=lambda x: self.change_slot_face_step(1))
                self.ui_layer.add_widget(fc_lbl); self.ui_layer.add_widget(fcm); self.ui_layer.add_widget(fcp)

                sup_lbl = Label(text=f"Süper Hız: {local_cfg.get('super_speed_mult', 3.0):.1f}x")
                supm, supp = Button(text="-"), Button(text="+")
                _setup_setting_row(sup_lbl, supm, supp, ys[3] if is_landscape else ys[7], row_h=r_h, col=2 if is_landscape else 0)
                self._check_button_edge_colors_v2("super_speed_mult", 1.5, 6.0, supm, supp, local_cfg)
                supm.bind(on_press=lambda x: self.update_stat_live("super_speed_mult", -0.5, 1.5, 6.0, sup_lbl, "Süper Hız: ", "x", supm, supp))
                supp.bind(on_press=lambda x: self.update_stat_live("super_speed_mult", 0.5, 1.5, 6.0, sup_lbl, "Süper Hız: ", "x", supm, supp))
                self.ui_layer.add_widget(sup_lbl); self.ui_layer.add_widget(supm); self.ui_layer.add_widget(supp)

            is_awake = self.settings.get("screen_awake", 0) == 1
            if is_landscape:
                self.awake_btn = create_visual_button("", (0.18, 0.68, 0.38, 1) if is_awake else (0.7, 0.4, 0.2, 1), 0.03, self.toggle_screen_awake, x_pos=0.04, w_hint=0.45, custom_h=0.095)
                btn_ana_menu = create_visual_button("Ana Menü", (0.13, 0.77, 0.36, 1), 0.03, lambda x: self.switch_view("main"), x_pos=0.51, w_hint=0.45, custom_h=0.095)
            else:
                self.awake_btn = create_visual_button("", (0.18, 0.68, 0.38, 1) if is_awake else (0.7, 0.4, 0.2, 1), 0.11, self.toggle_screen_awake)
                btn_ana_menu = create_visual_button("Ana Menü", (0.13, 0.77, 0.36, 1), 0.04, lambda x: self.switch_view("main"))

            metin_str = "Uyanık Tut" if is_awake else "Normal Uyku"
            from kivy.uix.label import Label as CoreLabel
            lbl_obj = CoreLabel(text=metin_str, font_size='15sp', markup=True, bold=True)
            lbl_obj.texture_update()

            awake_icon_sz = max(44, int(Window.height * 0.075)) if is_landscape else 110

            def _align_custom_elements(instance, value):
                icon_x = instance.x + instance.width - (awake_icon_sz + 24)
                if hasattr(instance, 'icon_rect'):
                    instance.icon_rect.pos = (icon_x, instance.y + (instance.height - awake_icon_sz) / 2)
                sol_bosluk_genislik = icon_x - instance.x
                yazi_w, yazi_h = lbl_obj.texture.size
                if hasattr(instance, 'text_rect'):
                    instance.text_rect.pos = (instance.x + (sol_bosluk_genislik - yazi_w) / 2, instance.y + (instance.height - yazi_h) / 2)
                    instance.text_rect.size = (yazi_w, yazi_h)

            with self.awake_btn.canvas.after:
                Color(1, 1, 1, 1)
                self.awake_btn.text_rect = Rectangle(texture=lbl_obj.texture, pos=(0, 0), size=(1, 1))
                icon_path = "awake.png" if is_awake else "sleep.png"
                if os.path.exists(icon_path):
                    self.awake_btn.icon_rect = Rectangle(texture=CoreImage(icon_path).texture, size=(awake_icon_sz, awake_icon_sz), pos=(0, 0))

            self.awake_btn.bind(pos=_align_custom_elements, size=_align_custom_elements)
            self.ui_layer.add_widget(self.awake_btn)
            self.ui_layer.add_widget(btn_ana_menu)

            self.focus_items.append({"widget": self.awake_btn, "ok": self.awake_btn})
            self.focus_items.append({"widget": btn_ana_menu, "ok": btn_ana_menu})

        elif self.current_view == "about":
            self.about_sparkles.clear()
            self.sparkle_spawn_timer = 0.0
            sc_x = 0.085 if is_landscape else 0.07
            sc_w = 0.80 if is_landscape else 0.86
            sc_y = 0.16 if is_landscape else 0.20
            sc_h = 0.69 if is_landscape else 0.65
            scroll_container = ScrollView(size_hint=(sc_w, sc_h), pos_hint={'x': sc_x, 'y': sc_y}, do_scroll_x=False, do_scroll_y=True)
            with scroll_container.canvas.before:
                Color(0.05, 0.05, 0.05, 0.85)
                scroll_container.bg_rect = RoundedRectangle(pos=scroll_container.pos, size=scroll_container.size, radius=[15])

            def _update_scroll_bg(inst, val):
                inst.bg_rect.pos = inst.pos
                inst.bg_rect.size = inst.size

            scroll_container.bind(pos=_update_scroll_bg, size=_update_scroll_bg)
            self.about_label = Label(
                text="[color=45b870][b]SPIDER ANDROID[/b][/color]\n\n"
                     "[b]Sürüm:[/b] v1.4.4\n"
                     "[b]Geliştiren:[/b] Sabri Erkin\n"
                     "[b]Altyapı:[/b] Kivy Saf OpenGL\n\n"
                     "Orijinali [b]Desperado[/b]'nun [b]Spider v0.9.5[/b] adlı symbian uygulamasıdır. Ben biraz geliştirmeye çalıştım ve androidde çalışacak hale getirdim.\n\n"
                     "Bu uygulama, ekran üzerinde rastgele gezinen yaratıklar, parçalanabilir dinamik duvarlar ve özel güçler içeren interaktif bir simülasyondur.\n\n"
                     "[b]Özellikler:[/b]\n"
                     "• Altın kürelere dokunarak süper hıza ulaşın.\n"
                     "• Süper modda engelleri ve diğer yaratıkları yok edin.\n"
                     "• Ayarlar menüsünden tüm fiziksel sınırları canlı olarak yönetin.",
                markup=True, font_size='15sp', halign='center', valign='top', padding=(40, 40), size_hint_y=None
            )
            self.about_label.bind(
                width=lambda inst, val: setattr(inst, 'text_size', (inst.width, None)),
                texture_size=lambda inst, val: setattr(inst, 'height', max(scroll_container.height, inst.texture_size[1] + 80))
            )
            scroll_container.add_widget(self.about_label)
            self.ui_layer.add_widget(scroll_container)

            if getattr(self, 'sparkle_layer', None) is not None and self.sparkle_layer in self.ui_layer.children:
                self.ui_layer.remove_widget(self.sparkle_layer)
            self.sparkle_layer = Widget(size_hint=(sc_w, sc_h), pos_hint={'x': sc_x, 'y': sc_y})
            self.ui_layer.add_widget(self.sparkle_layer)

            btn_about_back = create_visual_button(
                "Ana Menü", (0.13, 0.77, 0.36, 1),
                0.04 if is_landscape else 0.06,
                lambda x: self.switch_view("main"),
                x_pos=0.185 if is_landscape else 0.2,
                w_hint=0.6,
                custom_h=0.095 if is_landscape else None
            )
            self.ui_layer.add_widget(btn_about_back)
            self.focus_items.append({"widget": btn_about_back, "ok": btn_about_back})

        Clock.schedule_once(lambda dt: self.update_focus_visual(), 0.05)

    def switch_view(self, view_name):
        self.about_sparkles.clear()
        self.sparkle_spawn_timer = 0.0
        if getattr(self, 'sparkle_layer', None) is not None:
            self.sparkle_layer.canvas.clear()
        self.current_view = view_name
        self.focus_index = 0
        self.rebuild_ui()

    def _switch_tab_safe(self, tab_name):
        self.active_settings_tab = tab_name
        self.rebuild_ui()

    def change_habitat_class_step(self, direction):
        idx = self.settings.get("current_hab_idx1", 0)
        self.settings["current_hab_idx1"] = (idx + direction + len(self.habitats_list)) % len(self.habitats_list)
        self.settings["slot_indices"] = [0, 1, 2, 3]
        self.settings["selected_config_slot"] = 0
        self.clear_all_creatures_on_habitat_change()
        self.sync_active_folder_settings()
        self.save_settings()
        self.update_background_image()
        self.rebuild_ui()

    def change_active_type_count(self, delta):
        hab_folders = self.get_habitat_folders()
        max_avail = min(4, len(hab_folders))
        cur = self.settings.get("active_type_count", 1)
        new_cnt = max(1, min(max_avail, cur + delta))
        if new_cnt == cur:
            return
        self.settings["active_type_count"] = new_cnt
        self.sync_active_folder_settings()
        self.save_settings()
        self.rebuild_ui()

    def change_slot_folder_step(self, slot_idx, direction):
        hab_folders = self.get_habitat_folders()
        if len(hab_folders) <= 1:
            return
        act_cnt = self.settings.get("active_type_count", 1)
        slots = self.settings.setdefault("slot_indices", [0, 1, 2, 3])
        other_used = {slots[i] % len(hab_folders) for i in range(act_cnt) if i != slot_idx}

        cur = slots[slot_idx] % len(hab_folders)
        for _ in range(len(hab_folders)):
            cur = (cur + direction + len(hab_folders)) % len(hab_folders)
            if cur not in other_used or len(hab_folders) <= act_cnt:
                break

        slots[slot_idx] = cur
        self.sync_active_folder_settings()
        self.save_settings()
        if slot_idx == 0:
            self.update_background_image()
        self.rebuild_ui()

    def change_selected_config_slot(self, direction):
        act_cnt = max(1, self.settings.get("active_type_count", 1))
        cur = self.settings.get("selected_config_slot", 0)
        self.settings["selected_config_slot"] = (cur + direction + act_cnt) % act_cnt
        self.rebuild_ui()

    def change_slot_face_step(self, direction):
        active_folders = self.get_active_slot_folders()
        sel_slot = self.settings.get("selected_config_slot", 0) % len(active_folders)
        target_folder = active_folders[sel_slot]
        local = self.settings["folder_settings"].setdefault(target_folder, {})
        local["image_facing"] = (local.get("image_facing", 0) + direction + 4) % 4
        self.save_settings()
        self.rebuild_ui()

    def update_stat_live(self, key, amount, min_v, max_v, label_obj, prefix, suffix="", btn_m=None, btn_p=None):
        active_folders = self.get_active_slot_folders()
        sel_slot = self.settings.get("selected_config_slot", 0) % len(active_folders)
        chosen_folder = active_folders[sel_slot]
        local = self.settings["folder_settings"].setdefault(chosen_folder, {})

        local[key] = round(max(min_v, min(local.get(key, min_v) + amount, max_v)), 1)
        self.save_settings()

        label_obj.text = f"{prefix}{local[key]}{suffix}"
        if btn_m and btn_p:
            self._check_button_edge_colors_v2(key, min_v, max_v, btn_m, btn_p, local)

        if key == "max_creatures":
            slot_spiders = [s for s in self.spider_list if s.assigned_folder == chosen_folder]
            while len(slot_spiders) > local[key]:
                rem = slot_spiders.pop()
                if rem in self.spider_list:
                    self.spider_list.remove(rem)
                try:
                    rem.canvas_widget.canvas.clear()
                    self.creature_layer.remove_widget(rem.canvas_widget)
                except Exception:
                    pass
        elif key == "visual_offset":
            for spider in self.spider_list:
                if spider.assigned_folder == chosen_folder:
                    spider.visual_offset = local[key]
        elif key == "creature_size":
            for spider in self.spider_list:
                if spider.assigned_folder == chosen_folder:
                    spider.update_size(local[key])
        self.rebuild_ui()

    def _check_button_edge_colors_v2(self, key, min_v, max_v, btn_m, btn_p, local_dict):
        current_value = local_dict.get(key, min_v)
        if btn_m.canvas.before and btn_m.canvas.before.children:
            try:
                btn_m.canvas.before.children[0].rgba = (0.93, 0.26, 0.26, 1) if current_value <= min_v else (0.2, 0.25, 0.33, 1)
            except Exception:
                pass
        if btn_p.canvas.before and btn_p.canvas.before.children:
            try:
                btn_p.canvas.before.children[0].rgba = (0.13, 0.77, 0.36, 1) if current_value >= max_v else (0.2, 0.25, 0.33, 1)
            except Exception:
                pass

    def toggle_ui_visibility(self, instance):
        self.ui_visible = not self.ui_visible
        self.rebuild_toggle_button()
        self.rebuild_ui()

    def toggle_spider(self, instance):
        if self.demo_active:
            return
        self.spider_active = not self.spider_active
        self.clear_all_creatures_on_habitat_change()
        self.walls.clear()
        self.gold_orb = None
        try:
            self.wall_layer.canvas.clear()
            self.gold_orb_layer.canvas.clear()
        except Exception:
            pass
        if self.spider_active:
            self.update_background_image()
        self.rebuild_ui()

    def toggle_demo_mode(self, instance):
        if self.spider_active:
            return
        self.demo_active = not self.demo_active
        if self.demo_active:
            self._saved_hab_idx1 = self.settings.get("current_hab_idx1", 0)
            self._saved_slots = list(self.settings.get("slot_indices", [0, 1, 2, 3]))
            self._saved_act_cnt = self.settings.get("active_type_count", 2)
            self._saved_bg_idx = self.settings.get("bg_image_idx", 0)
            self.spider_active = False
            self.demo_hab_idx = 0
            self.demo_timer = 0.0
            self._apply_demo_habitat(self.demo_hab_idx)
        else:
            self.demo_active = False
            self.spider_active = False
            self.demo_timer = 0.0
            if hasattr(self, '_saved_hab_idx1'):
                self.settings["current_hab_idx1"] = self._saved_hab_idx1
                self.settings["slot_indices"] = self._saved_slots
                self.settings["active_type_count"] = self._saved_act_cnt
                self.settings["bg_image_idx"] = getattr(self, '_saved_bg_idx', 0)
                self.sync_active_folder_settings()

            self.clear_all_creatures_on_habitat_change()
            self.creature_layer.clear_widgets()
            self.creature_layer.canvas.clear()
            self.walls.clear()
            self.gold_orb = None
            self.big_wall_active = False
            self.big_wall_pending_destroy = False
            self.big_wall_timer = 0.0
            self.wall_timer = 0.0
            try:
                self.wall_layer.canvas.clear()
                self.gold_orb_layer.canvas.clear()
                self.particle_layer.canvas.clear()
            except Exception:
                pass
            self.update_background_image()

        self.rebuild_toggle_button()
        self.rebuild_ui()

    def _apply_demo_habitat(self, hab_idx):
        self.clear_all_creatures_on_habitat_change()
        target_hab = self.habitats_list[hab_idx % len(self.habitats_list)]
        self.settings["current_hab_idx1"] = hab_idx % len(self.habitats_list)
        hab_folders = [f for f in self.animation_folders if self.get_folder_habitat(f) == target_hab] or ["default"]
        random.shuffle(hab_folders)
        self.current_demo_folders = hab_folders
        hab_list = self.get_habitat_folders()
        self.settings["slot_indices"][0] = hab_list.index(hab_folders[0]) if hab_folders[0] in hab_list else 0
        self.update_background_image()
        if self.current_view == "main" and self.ui_visible:
            self.rebuild_ui()

    def change_bg_image_step(self, direction):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        app = App.get_running_app()
        if app and hasattr(app, 'directory') and app.directory:
            base_dir = app.directory

        active_folders = self.get_active_slot_folders()
        current_folder = active_folders[0]
        anims_root = os.path.join(base_dir, "anims")
        theme_dir = anims_root
        if current_folder != "default" and "/" in current_folder and os.path.exists(anims_root):
            hab, sf = current_folder.split("/")
            real_hab = next((d for d in os.listdir(anims_root) if d.lower() == hab.lower() and os.path.isdir(os.path.join(anims_root, d))), hab)
            if real_hab.lower() in ["uzay", "hava", "deniz"]:
                theme_dir = os.path.join(anims_root, real_hab)
            else:
                hab_path = os.path.join(anims_root, real_hab)
                if os.path.exists(hab_path):
                    real_sf = next((d for d in os.listdir(hab_path) if d.lower() == sf.lower() and os.path.isdir(os.path.join(hab_path, d))), sf)
                    theme_dir = os.path.join(hab_path, real_sf)

        bg_indices = set()
        if os.path.exists(theme_dir):
            for f_name in os.listdir(theme_dir):
                fn_low = f_name.lower()
                if fn_low.startswith("bg") and fn_low.endswith((".png", ".jpg", ".jpeg")):
                    clean = fn_low.rsplit(".", 1)[0][2:]
                    num_part = clean.split("_")[0]
                    if num_part == "":
                        bg_indices.add(0)
                    elif num_part.isdigit():
                        bg_indices.add(int(num_part))

        valid_bg_count = max(1, len(bg_indices))
        new_idx = (self.settings.get("bg_image_idx", 0) + direction + valid_bg_count) % valid_bg_count
        self.settings["bg_image_idx"] = new_idx
        self.settings["folder_settings"].setdefault(current_folder, {})["bg_image_idx"] = new_idx
        self.save_settings()
        self.update_background_image()
        self.rebuild_ui()

    def change_demo_duration_step(self, direction):
        durations = [20, 30, 45, 60]
        cur = self.settings.get("demo_duration", 20)
        idx = durations.index(cur) if cur in durations else 0
        self.settings["demo_duration"] = durations[(idx + direction + len(durations)) % len(durations)]
        self.save_settings()
        self.rebuild_ui()

    def on_start(self):
        self.SCREEN_WIDTH = Window.width if (Window.width and Window.width > 100) else 1080
        self.SCREEN_HEIGHT = Window.height if (Window.height and Window.height > 100) else 1920
        if ANDROID_AVAILABLE:
            try:
                from android.permissions import request_permissions, Permission
                request_permissions(
                    [Permission.READ_EXTERNAL_STORAGE, Permission.WRITE_EXTERNAL_STORAGE],
                    lambda p, g: Clock.schedule_once(lambda dt: self.rebuild_ui())
                )
            except Exception as e:
                print(f"İzin hatası: {e}")

    def on_wall_touch(self, widget, touch):
        if self.ui_visible and touch.y < self.SCREEN_HEIGHT * 0.90:
            if self.SCREEN_WIDTH * 0.1 < touch.x < self.SCREEN_WIDTH * 0.9:
                if self.current_view == "main" and touch.y > self.SCREEN_HEIGHT * 0.30:
                    return
                if self.current_view == "settings" and touch.y > self.SCREEN_HEIGHT * 0.02:
                    return
                if self.current_view == "about" and touch.y > self.SCREEN_HEIGHT * 0.15:
                    return

        for i, wall in enumerate(list(self.walls)):
            if not wall or "rect" not in wall or len(wall["rect"]) < 4:
                continue
            r = wall["rect"]
            if r[0] <= touch.x <= r[0] + r[2] and r[1] <= touch.y <= r[1] + r[3]:
                if wall.get("is_big", False):
                    for s in self.spider_list:
                        if s.is_orbiting:
                            s.is_orbiting = False
                            s.angle = random.uniform(0, 2 * math.pi)
                    self.big_wall_active = False
                    self.big_wall_pending_destroy = False
                    self.big_wall_timer = 0.0

                self.particle_emitter.spawn_shattered_wall(r, wall["color"])
                self.walls.pop(i)
                self.redraw_walls()
                return True
        return False

    def spawn_random_wall(self):
        if len(self.walls) >= 2:
            return
        is_hz = random.choice([True, False])
        w = random.randint(200, 450) if is_hz else random.randint(40, 90)
        h = random.randint(40, 90) if is_hz else random.randint(200, 450)
        x = random.randint(50, max(51, self.SCREEN_WIDTH - w - 50))
        y = random.randint(120, max(121, self.SCREEN_HEIGHT - h - 120))

        for wall in list(self.walls):
            if not wall or "rect" not in wall:
                continue
            r = wall["rect"]
            if x - 120 < r[0] + r[2] and x + w + 120 > r[0] and y - 120 < r[1] + r[3] and y + h + 120 > r[1]:
                return
        self.walls.append({"rect": [x, y, w, h], "color": (random.random(), random.random(), random.random(), 1.0), "life": 0.0, "is_big": False})
        self.redraw_walls()

    def spawn_gold_orb(self):
        w_size = 70
        x = random.randint(80, max(81, self.SCREEN_WIDTH - w_size - 80))
        y = random.randint(150, max(151, self.SCREEN_HEIGHT - w_size - 150))
        self.gold_orb = {"x": x, "y": y, "size": w_size, "pulse": 0.0}
        self.redraw_gold_orb()

    def redraw_gold_orb(self):
        self.gold_orb_layer.canvas.clear()
        if not self.gold_orb:
            return
        with self.gold_orb_layer.canvas:
            Color(1, 0.84, 0, 1)
            p_size = self.gold_orb["size"] + math.sin(self.gold_orb["pulse"]) * 8
            offset = (p_size - self.gold_orb["size"]) / 2
            Ellipse(pos=(self.gold_orb["x"] - offset, self.gold_orb["y"] - offset), size=(p_size, p_size))

    def redraw_walls(self):
        self.wall_layer.canvas.clear()
        with self.wall_layer.canvas:
            for wall in self.walls:
                Color(*wall["color"])
                Rectangle(pos=(wall["rect"][0], wall["rect"][1]), size=(wall["rect"][2], wall["rect"][3]))

    def update(self, dt):
        if self.spider_active or self.demo_active:
            if self.demo_active:
                prev_sec = int(self.demo_timer)
                self.demo_timer += dt
                demo_dur = self.settings.get("demo_duration", 20)

                if int(self.demo_timer) != prev_sec:
                    hab_colors = {"KARA": "45b870", "HAVA": "4dc3ff", "DENIZ": "00e5ff", "UZAY": "d580ff", "DIGER": "ff9933"}
                    current_demo_hab = self.habitats_list[self.demo_hab_idx % len(self.habitats_list)]
                    hab_hex = hab_colors.get(current_demo_hab, "ffffff")
                    kalan_sure = max(1, int(demo_dur - self.demo_timer) + 1)
                    yeni_metin = f"DEMO : [color={hab_hex}][b]{current_demo_hab}[/b][/color] ({kalan_sure} sn)"

                    if self.current_view == "main" and self.ui_visible and hasattr(self, 'title_label'):
                        self.title_label.text = yeni_metin
                    elif not self.ui_visible and getattr(self, 'mini_demo_label', None) is not None:
                        self.mini_demo_label.text = yeni_metin

                if self.demo_timer >= float(demo_dur):
                    self.demo_timer = 0.0
                    self.demo_hab_idx = (self.demo_hab_idx + 1) % len(self.habitats_list)
                    self._apply_demo_habitat(self.demo_hab_idx)

                if len(self.spider_list) < 6:
                    if not self.demo_active:
                        return
                    hab_folders = getattr(self, 'current_demo_folders', None) or ["default"]
                    chosen_f = hab_folders[len(self.spider_list) % len(hab_folders)]
                    new_spider = KivySpiderEntity(self.settings, self.SCREEN_WIDTH, self.SCREEN_HEIGHT, self.animation_folders, zorunlu_klasor=chosen_f)
                    self.spider_list.append(new_spider)
                    self.creature_layer.add_widget(new_spider.canvas_widget)

            else:
                active_folders = self.get_active_slot_folders()

                for spider in list(self.spider_list):
                    if spider.assigned_folder not in active_folders:
                        try:
                            spider.canvas_widget.canvas.clear()
                            self.creature_layer.remove_widget(spider.canvas_widget)
                            self.spider_list.remove(spider)
                        except Exception:
                            pass

                chosen_f = None
                en_az_oran = 999.0
                for folder in active_folders:
                    local_f = self.settings["folder_settings"].get(folder, self.settings)
                    limit_f = local_f.get("max_creatures", 3)
                    mevcut_f = sum(1 for s in self.spider_list if s.assigned_folder == folder)
                    if mevcut_f < limit_f:
                        oran = mevcut_f / float(max(1, limit_f))
                        if oran < en_az_oran:
                            en_az_oran = oran
                            chosen_f = folder

                if chosen_f:
                    new_spider = KivySpiderEntity(self.settings, self.SCREEN_WIDTH, self.SCREEN_HEIGHT, self.animation_folders, zorunlu_klasor=chosen_f)
                    self.spider_list.append(new_spider)
                    self.creature_layer.add_widget(new_spider.canvas_widget)
                    return

            self.wall_timer += dt
            if self.wall_timer >= self.next_wall_time:
                self.wall_timer = 0
                self.next_wall_time = random.uniform(8.0, 15.0)
                self.spawn_random_wall()

            current_creature_count = len(self.spider_list)
            any_super_creature = any(s.is_super for s in self.spider_list)
            if current_creature_count >= 6 and not any_super_creature:
                if not self.gold_orb:
                    self.gold_orb_timer += dt
                    if self.gold_orb_timer >= self.gold_orb_spawn_time:
                        self.gold_orb_timer = 0.0
                        self.spawn_gold_orb()
                else:
                    self.gold_orb_timer = 0.0
                    self.gold_orb["pulse"] += dt * 4.0
                    self.redraw_gold_orb()
            else:
                self.gold_orb_timer = 0.0
                if self.gold_orb:
                    self.gold_orb = None
                    self.gold_orb_layer.canvas.clear()

            if not self.big_wall_active:
                self.big_wall_timer += dt
                if self.big_wall_timer >= self.big_wall_interval and len(self.walls) == 0:
                    boyut = random.randint(300, 400)
                    x = (self.SCREEN_WIDTH - boyut) / 2
                    y = (self.SCREEN_HEIGHT - boyut) / 2
                    hab_rgba = {
                        "KARA": (0.27, 0.72, 0.44, 1.0), "HAVA": (0.30, 0.76, 1.00, 1.0),
                        "DENIZ": (0.00, 0.90, 1.00, 1.0), "UZAY": (0.84, 0.50, 1.00, 1.0),
                        "DIGER": (1.00, 0.60, 0.20, 1.0)
                    }
                    active_hab = self.habitats_list[(self.demo_hab_idx if self.demo_active else self.settings.get("current_hab_idx1", 0)) % len(self.habitats_list)]
                    self.walls.append({"rect": [x, y, boyut, boyut], "color": hab_rgba.get(active_hab, (0.8, 0.2, 0.2, 1.0)), "life": 0.0, "is_big": True})
                    self.big_wall_active = True
                    self.big_wall_timer = 0.0
                    self.redraw_walls()
                    for s in self.spider_list:
                        s.start_orbiting(x, y, boyut, boyut)

            if self.big_wall_active and not self.big_wall_pending_destroy:
                if not any(s.is_orbiting for s in self.spider_list):
                    for wall in self.walls:
                        if wall.get("is_big", False):
                            wx, wy, ww, wh = wall["rect"]
                            for s in self.spider_list:
                                if not s.is_grabbed and not s.is_flung and not s.is_orbiting:
                                    s.start_orbiting(wx, wy, ww, wh)
                                    break

            if self.big_wall_pending_destroy:
                self.big_wall_destroy_timer -= dt
                if 0 > self.big_wall_destroy_timer:
                    self.big_wall_pending_destroy = False
                    self.big_wall_active = False
                    if hasattr(self, 'particle_emitter'):
                        for wall in self.walls:
                            if wall.get("is_big", False):
                                r = wall["rect"]
                                self.particle_emitter.spawn_shattered_wall(r, wall["color"], creature_size=r[2])
                    self.walls = [w for w in self.walls if not w.get("is_big", False)]
                    self.redraw_walls()

            for spider in list(self.spider_list):
                spider.update_entity(dt, self.SCREEN_WIDTH, self.SCREEN_HEIGHT, self.settings, self.walls, self.spider_list)

        if hasattr(self, 'particle_emitter'):
            self.particle_emitter.update_particles(dt)

        if self.current_view == "about" and getattr(self, 'sparkle_layer', None) is not None:
            self.sparkle_spawn_timer += dt
            if 0.15 < self.sparkle_spawn_timer and len(self.about_sparkles) < 35:
                self.sparkle_spawn_timer = 0.0
                sx = random.uniform(self.sparkle_layer.x + 15, self.sparkle_layer.right - 15)
                sy = random.uniform(self.sparkle_layer.y + 15, self.sparkle_layer.top - 15)
                self.about_sparkles.append({
                    "x": sx, "y": sy, "size": random.uniform(14, 32), "alpha": 0.0,
                    "state": "fade_in", "speed": random.uniform(1.2, 2.5),
                    "form": random.choice(["plus", "star"]),
                    "base_color": random.choice([(1.0, 0.9, 0.3), (0.3, 0.9, 0.6), (0.4, 0.8, 1.0), (1.0, 1.0, 1.0)])
                })

            self.sparkle_layer.canvas.clear()
            with self.sparkle_layer.canvas:
                for sp in list(self.about_sparkles):
                    if sp["state"] == "fade_in":
                        sp["alpha"] += dt * sp["speed"]
                        if sp["alpha"] >= 1.0:
                            sp["alpha"] = 1.0
                            sp["state"] = "fade_out"
                    elif sp["state"] == "fade_out":
                        sp["alpha"] -= dt * sp["speed"]
                        if sp["alpha"] <= 0.0:
                            self.about_sparkles.remove(sp)
                            continue

                    Color(*sp["base_color"], sp["alpha"])
                    sz = sp["size"]
                    thick = sz / 10.0
                    if sp["form"] == "plus":
                        PushMatrix()
                        Rotate(angle=45, origin=(sp["x"], sp["y"]), axis=(0, 0, 1))
                        Rectangle(pos=(sp["x"] - sz / 2, sp["y"] - thick / 2), size=(sz, thick))
                        Rectangle(pos=(sp["x"] - thick / 2, sp["y"] - sz / 2), size=(thick, sz))
                        PopMatrix()
                    elif sp["form"] == "star":
                        Rectangle(pos=(sp["x"] - sz / 2, sp["y"] - thick / 2), size=(sz, thick))
                        Rectangle(pos=(sp["x"] - thick / 2, sp["y"] - sz / 2), size=(thick, sz))
                        PushMatrix()
                        Rotate(angle=45, origin=(sp["x"], sp["y"]), axis=(0, 0, 1))
                        Rectangle(pos=(sp["x"] - sz / 2, sp["y"] - thick / 2), size=(sz, thick))
                        Rectangle(pos=(sp["x"] - thick / 2, sp["y"] - sz / 2), size=(thick, sz))
                        PopMatrix()

        # --- SANAL KUMANDA EL İMLECİ (PNG EL & YUMRUK DESTEKLİ) ---
        self.cursor_layer.canvas.clear()
        if not self.ui_visible:
            s = max(1.4, min(self.SCREEN_WIDTH, self.SCREEN_HEIGHT) / 600.0)
            spd_mult = max(0.8, min(self.SCREEN_WIDTH, self.SCREEN_HEIGHT) / 1080.0)
            self.cursor_x = max(15 * s, min(self.SCREEN_WIDTH - 15 * s, self.cursor_x + self.cursor_vx * spd_mult * dt))
            self.cursor_y = max(48 * s, min(self.SCREEN_HEIGHT - 15 * s, self.cursor_y + self.cursor_vy * spd_mult * dt))

            grabbed_s = getattr(self, 'grabbed_by_remote', None)
            is_holding = grabbed_s and grabbed_s in self.spider_list and grabbed_s.is_grabbed

            if is_holding:
                if abs(self.cursor_vx) > 0 or abs(self.cursor_vy) > 0:
                    grabbed_s.grab_timer = 0.0
                    if hasattr(grabbed_s, 'body_color'):
                        grabbed_s.body_color.rgba = (1.0, 1.0, 1.0, 1.0)
                grabbed_s.x = self.cursor_x - grabbed_s.size / 2
                grabbed_s.y = self.cursor_y - grabbed_s.size / 2
                grabbed_s.finalize_transforms(None)

            # Dokuları bir kez belleğe yükle
            if not hasattr(self, '_cursor_textures_loaded'):
                self._cursor_textures_loaded = True
                base_dir = os.path.dirname(os.path.abspath(__file__))
                el_yol = os.path.join(base_dir, "el.png")
                yumruk_yol = os.path.join(base_dir, "yumruk.png")
                self._tex_el = CoreImage(el_yol).texture if os.path.exists(el_yol) else None
                self._tex_yumruk = CoreImage(yumruk_yol).texture if os.path.exists(yumruk_yol) else None

            cx, cy = self.cursor_x, self.cursor_y
            aktif_tex = self._tex_yumruk if is_holding else self._tex_el

            with self.cursor_layer.canvas:
                if aktif_tex is not None:
                    # İmleç boyutu ve oran korumalı çizim (İşaret parmağı ucu tam cx, cy noktasına denk gelir)
                    imlec_h = (52 if is_holding else 68) * s
                    oran = aktif_tex.width / float(max(1, aktif_tex.height))
                    imlec_w = imlec_h * oran
                    Color(1.0, 1.0, 1.0, 1.0)
                    Rectangle(
                        pos=(cx - imlec_w * 0.42, cy - imlec_h * (0.55 if is_holding else 0.85)),
                        size=(imlec_w, imlec_h),
                        texture=aktif_tex
                    )
                else:
                    # Yedek vektör el çizimi
                    Color(0.05, 0.05, 0.05, 0.95)
                    RoundedRectangle(pos=(cx - 11 * s, cy - 44 * s), size=(21 * s, 11 * s), radius=[4 * s])
                    RoundedRectangle(pos=(cx - 15.5 * s, cy - 37 * s), size=(29.5 * s, 29 * s), radius=[7 * s])
                    Color(1.0, 1.0, 1.0, 1.0)
                    RoundedRectangle(pos=(cx - 9 * s, cy - 42 * s), size=(17 * s, 9 * s), radius=[3 * s])
                    RoundedRectangle(pos=(cx - 13.5 * s, cy - 35 * s), size=(25.5 * s, 25 * s), radius=[6 * s])

if __name__ == '__main__':
    CreatureOverlayApp().run()
