# -*- coding: utf-8 -*-
import os
import random
import math
import time
from kivy.app import App
from kivy.uix.widget import Widget
from kivy.core.image import Image as CoreImage
from kivy.graphics import Color, Rectangle, PushMatrix, PopMatrix, Scale, Rotate, Ellipse


class KivySpiderEntity:
    _id_counter = 0

    def __init__(self, settings, sw, sh, animation_folders, zorunlu_klasor=None):
        KivySpiderEntity._id_counter += 1
        self.id = KivySpiderEntity._id_counter
        app = App.get_running_app()

        if zorunlu_klasor:
            self.assigned_folder = zorunlu_klasor
        else:
            active_folders = app.get_active_slot_folders() if app else ["default"]
            self.assigned_folder = active_folders[self.id % len(active_folders)]

        local = settings.get("folder_settings", {}).get(self.assigned_folder, settings)
        self.size = local.get("creature_size", 120)
        self.canvas_widget = Widget(size_hint=(None, None), size=(self.size, self.size))

        spawn_edge = random.randint(0, 3)
        if spawn_edge == 0:
            self.x = -self.size - 20
            self.y = random.randint(0, max(1, sh - self.size))
            self.angle = random.uniform(-math.pi / 4, math.pi / 4) % (2 * math.pi)
        elif spawn_edge == 1:
            self.x = sw + 20
            self.y = random.randint(0, max(1, sh - self.size))
            self.angle = random.uniform(3 * math.pi / 4, 5 * math.pi / 4) % (2 * math.pi)
        elif spawn_edge == 2:
            self.x = random.randint(0, max(1, sw - self.size))
            self.y = -self.size - 20
            self.angle = random.uniform(math.pi / 4, 3 * math.pi / 4) % (2 * math.pi)
        else:
            self.x = random.randint(0, max(1, sw - self.size))
            self.y = sh + 20
            self.angle = random.uniform(5 * math.pi / 4, 7 * math.pi / 4) % (2 * math.pi)

        self.canvas_widget.pos = (self.x, self.y)
        self.vx = self.vy = 0.0
        self.is_grabbed = False
        self.grab_timer = 0.0
        self.grab_start_pos = (0.0, 0.0)

        self.last_touch_x = self.last_touch_y = 0.0
        self.current_frame = self.anim_time = 0
        self.is_orbiting = False
        self.visual_offset = local.get("visual_offset", 15)
        self.is_super = False
        self.super_timer = 0.0
        self.textures = {}
        self.reload_textures(settings, animation_folders)
        self.is_flung = False
        self.touch_history = []
        self.roll_angle = 0.0
        self.roll_speed = 0.0
        self.setup_canvas()

    def start_orbiting(self, wx, wy, ww, wh):
        if self.is_grabbed or self.is_orbiting:
            return
        app = App.get_running_app()
        if app and hasattr(app, 'spider_list'):
            if any(s.is_orbiting for s in app.spider_list if s.id != self.id):
                return

        self.is_orbiting = True
        self.orbit_wx, self.orbit_wy, self.orbit_ww, self.orbit_wh = wx, wy, ww, wh
        self.orbit_direction = random.choice([1, -1])
        self.orbit_phase = random.randint(0, 3)
        self.orbit_start_phase = self.orbit_phase
        self.orbit_counter = 0

        x_m = self.orbit_wx - self.size + 15 + self.visual_offset
        x_mx = self.orbit_wx + self.orbit_ww - 15 - self.visual_offset
        y_m = self.orbit_wy - self.size + 15 + self.visual_offset
        y_mx = self.orbit_wy + self.orbit_wh - 15 - self.visual_offset

        if self.orbit_phase == 0:
            self.x, self.y = x_mx, y_m
        elif self.orbit_phase == 1:
            self.x, self.y = x_m, y_m
        elif self.orbit_phase == 2:
            self.x, self.y = x_m, y_mx
        elif self.orbit_phase == 3:
            self.x, self.y = x_mx, y_mx

    def reload_textures(self, settings, animation_folders):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        app = App.get_running_app()
        if app and hasattr(app, 'directory') and app.directory:
            base_dir = app.directory

        self.total_frames = 0
        self.textures = {}
        local = settings.get("folder_settings", {}).get(self.assigned_folder, settings)

        target_dir = os.path.join(base_dir, "anims")
        if "/" in self.assigned_folder:
            hab, sf = self.assigned_folder.split("/")
            target_dir = os.path.join(target_dir, hab, sf)
        elif self.assigned_folder != "default":
            target_dir = os.path.join(target_dir, self.assigned_folder)

        if os.path.exists(target_dir):
            bg_v = f"bg{local.get('bg_image_idx', 0)}_v.png"
            bg_h = f"bg{local.get('bg_image_idx', 0)}_h.png"
            valid_files = []
            try:
                for f_name in os.listdir(target_dir):
                    full_file_path = os.path.join(target_dir, f_name)
                    if os.path.isfile(full_file_path) and '.' in f_name:
                        name_part = f_name.rsplit('.', 1)[0]
                        if name_part.isdigit() and f_name.lower() not in [bg_v.lower(), bg_h.lower(), 'bg.png']:
                            valid_files.append((int(name_part), full_file_path))
            except Exception as walk_e:
                print(f"Klasör listeleme hatası: {walk_e}")

            valid_files.sort(key=lambda item: item[0])
            for num, p in valid_files:
                try:
                    core_img = CoreImage(p)
                    if core_img and core_img.texture:
                        self.textures[self.total_frames] = core_img.texture
                        self.total_frames += 1
                except Exception as img_e:
                    print(f"Doku Yükleme Hatası ({p}): {img_e}")

        if self.total_frames == 0:
            anims_dir = os.path.join(base_dir, "anims")
            if os.path.exists(anims_dir):
                try:
                    valid_idx = []
                    for f_name in os.listdir(anims_dir):
                        full_file_path = os.path.join(anims_dir, f_name)
                        if os.path.isfile(full_file_path) and f_name.lower().endswith('.png'):
                            name_part = f_name.rsplit('.', 1)[0]
                            if name_part.isdigit():
                                valid_idx.append(int(name_part))
                    valid_idx.sort()
                    for num in valid_idx:
                        p = os.path.join(anims_dir, f"{num}.png")
                        if os.path.exists(p):
                            core_img = CoreImage(p)
                            if core_img and core_img.texture:
                                self.textures[self.total_frames] = core_img.texture
                                self.total_frames += 1
                except Exception as e:
                    print(f"Anims klasörü tarama hatası: {e}")

        self.current_frame = 0
        self.visual_offset = local.get("visual_offset", 15)

    def setup_canvas(self):
        self.canvas_widget.canvas.clear()
        self.rect_w = self.size
        self.rect_h = self.size

        has_texture = False
        if self.textures and self.textures.get(self.current_frame):
            tex = self.textures.get(self.current_frame)
            oran = tex.width / tex.height
            if oran > 1.3:
                self.rect_h = self.size
                self.rect_w = self.size * oran
            elif oran < 0.7:
                self.rect_w = self.size
                self.rect_h = self.size / oran
            else:
                if oran > 1:
                    self.rect_w = self.size
                    self.rect_h = self.size / oran
                else:
                    self.rect_h = self.size
                    self.rect_w = self.size * oran
            has_texture = True

        with self.canvas_widget.canvas:
            PushMatrix()
            self.rot_transform = Rotate(angle=0, axis=(0, 0, 1), origin=self.canvas_widget.center)
            self.scale_transform = Scale(1, 1, 1, origin=self.canvas_widget.center)

            if self.is_super:
                glow_factor = 1.25 if self.size <= 150 else (1.1 + 22.5 / self.size)
                glow_w = self.rect_w * glow_factor
                glow_h = self.rect_h * glow_factor
                Color(1.0, 0.84, 0.0, 0.25)
                self.super_glow = Ellipse(pos=(self.x + (self.size - glow_w) / 2, self.y + (self.size - glow_h) / 2), size=(glow_w, glow_h))

            if has_texture:
                self.body_color = Color(1.0, 1.0, 1.0, 1.0)
                self.rect_mesh = Rectangle(texture=self.textures[0], pos=(self.x + (self.size - self.rect_w) / 2, self.y + (self.size - self.rect_h) / 2), size=(self.rect_w, self.rect_h))
            else:
                self.body_color = Color(0.2, 0.7, 0.3, 1.0)
                self.rect_mesh = Ellipse(pos=(self.x + (self.size - self.rect_w) / 2, self.y + (self.size - self.rect_h) / 2), size=(self.rect_w, self.rect_h))
            PopMatrix()

        self.canvas_widget.unbind(on_touch_down=self.on_touch_down, on_touch_move=self.on_touch_move, on_touch_up=self.on_touch_up)
        self.canvas_widget.bind(on_touch_down=self.on_touch_down, on_touch_move=self.on_touch_move, on_touch_up=self.on_touch_up)

    def activate_super_power(self, duration=15.0):
        self.is_super = True
        self.super_timer = duration
        self.setup_canvas()

    def update_size(self, new_size):
        self.size = new_size
        self.canvas_widget.size = (self.size, self.size)
        self.setup_canvas()

    def on_touch_down(self, widget, touch):
        app = App.get_running_app()
        if app and app.ui_visible and touch.y > app.SCREEN_HEIGHT * 0.10 and touch.y < app.SCREEN_HEIGHT * 0.85 and touch.x > app.SCREEN_WIDTH * 0.15 and touch.x < app.SCREEN_WIDTH * 0.85:
            return False
        if widget.collide_point(*touch.pos):
            self.touch_history.clear()
            self.is_grabbed = True
            self.grab_timer = 0.0
            self.grab_start_pos = (touch.x, touch.y)

            if self.is_orbiting:
                self.is_orbiting = False
                if hasattr(self, 'orbit_counter'):
                    self.orbit_counter = 0

            self.vx = self.vy = 0
            self.last_touch_x = touch.x
            self.last_touch_y = touch.y
            return True
        return False

    def on_touch_move(self, widget, touch):
        if self.is_grabbed:
            dist_moved = math.hypot(touch.x - self.grab_start_pos[0], touch.y - self.grab_start_pos[1])
            if dist_moved > 35:
                self.grab_timer = 0.0
                self.grab_start_pos = (touch.x, touch.y)
                if hasattr(self, 'body_color'):
                    self.body_color.rgba = (1.0, 1.0, 1.0, 1.0)

            self.touch_history.append((time.time(), touch.x, touch.y))
            if len(self.touch_history) > 4:
                self.touch_history.pop(0)
            self.x, self.y = touch.x - self.size / 2, touch.y - self.size / 2
            self.last_touch_x, self.last_touch_y = touch.x, touch.y
            self.finalize_transforms(None)
            return True
        return False

    def on_touch_up(self, widget, touch):
        if self.is_grabbed:
            self.is_grabbed = False
            self.grab_timer = 0.0
            if hasattr(self, 'body_color'):
                self.body_color.rgba = (1.0, 1.0, 1.0, 1.0)
            self.finalize_transforms(None)
            if len(self.touch_history) >= 2:
                t1, x1, y1 = self.touch_history[0]
                t2, x2, y2 = self.touch_history[-1]
                dt = t2 - t1
                if dt > 0:
                    self.vx = ((x2 - x1) / dt) * 1.5
                    self.vy = ((y2 - y1) / dt) * 1.5
                    spd = math.sqrt(self.vx ** 2 + self.vy ** 2)
                    if spd > 4000.0:
                        self.vx = (self.vx / spd) * 4000.0
                        self.vy = (self.vy / spd) * 4000.0
                    if spd > 100:
                        self.angle = math.atan2(self.vy, self.vx) % (2 * math.pi)
                        self.is_flung = True
            self.touch_history.clear()
            return True
        return False

    def update_entity(self, dt, sw, sh, settings, walls, spider_list):
        if self.is_grabbed:
            self.grab_timer += dt
            oran = min(1.0, self.grab_timer / 3.0)
            scale_mult = 1.0 + (oran * 0.65)
            if hasattr(self, 'scale_transform'):
                fx = -1 if self.scale_transform.x < 0 else 1
                fy = -1 if self.scale_transform.y < 0 else 1
                self.scale_transform.origin = self.canvas_widget.center
                self.scale_transform.x = fx * scale_mult
                self.scale_transform.y = fy * scale_mult

            if hasattr(self, 'body_color'):
                self.body_color.rgba = (1.0, 1.0 - (oran * 0.85), 1.0 - (oran * 0.85), 1.0)

            # Titreme (Shake) efekti: Tutulma süresi arttıkça şiddetlenir
            titreme_gucu = (oran ** 1.5) * (self.size * 0.14)
            titreme_x = random.uniform(-titreme_gucu, titreme_gucu)
            titreme_y = random.uniform(-titreme_gucu, titreme_gucu)
            self.canvas_widget.pos = (self.x + titreme_x, self.y + titreme_y)

            if hasattr(self, 'rect_mesh') and hasattr(self, 'rect_w'):
                self.rect_mesh.pos = (
                    self.x + titreme_x + (self.size - self.rect_w) / 2,
                    self.y + titreme_y + (self.size - self.rect_h) / 2
                )
            if hasattr(self, 'super_glow') and hasattr(self, 'rect_w'):
                glow_factor = 1.25 if self.size <= 150 else (1.1 + 22.5 / self.size)
                glow_w, glow_h = self.rect_w * glow_factor, self.rect_h * glow_factor
                self.super_glow.pos = (
                    self.x + titreme_x + (self.size - glow_w) / 2,
                    self.y + titreme_y + (self.size - glow_h) / 2
                )
            if hasattr(self, 'rot_transform'):
                self.rot_transform.origin = self.canvas_widget.center

            if self.grab_timer >= 3.0:
                app = App.get_running_app()
                if app and hasattr(app, 'particle_emitter'):
                    kirmizi_ton = [1.0, random.uniform(0.0, 0.3), random.uniform(0.0, 0.2), 1.0]
                    app.particle_emitter.spawn_shattered_wall([self.x, self.y, self.size, self.size], kirmizi_ton, self.size * 1.5)
                try:
                    self.canvas_widget.canvas.clear()
                    if app and hasattr(app, 'creature_layer'):
                        app.creature_layer.remove_widget(self.canvas_widget)
                    if self in spider_list:
                        spider_list.remove(self)
                except Exception:
                    pass
            return

        self.anim_time += dt
        if abs(self.roll_speed) > 0.1:
            self.roll_angle += self.roll_speed * dt
            self.roll_speed *= 0.5
        else:
            self.roll_speed = 0.0

        if self.is_super:
            self.super_timer -= dt
            if self.super_timer <= 0:
                self.is_super = False
                self.setup_canvas()

        app = App.get_running_app()
        local = settings.get("folder_settings", {}).get(self.assigned_folder, settings)
        if self.is_super:
            mult = local.get("super_speed_mult", 3.0)
            base_spd = local.get("move_speed", 4) * 30 * mult
        else:
            base_spd = local.get("move_speed", 4) * 30

        if self.is_flung:
            current_speed = math.sqrt(self.vx ** 2 + self.vy ** 2)
            if current_speed > base_spd:
                self.vx *= 0.975
                self.vy *= 0.975
                self.angle = math.atan2(self.vy, self.vx) % (2 * math.pi)
            else:
                self.is_flung = False
        else:
            self.vx = math.cos(self.angle) * base_spd
            self.vy = math.sin(self.angle) * base_spd

        if self.is_orbiting:
            big_wall_exists = any(w.get("is_big", False) for w in walls)
            if not big_wall_exists:
                self.is_orbiting = False
                self.angle = random.uniform(0, 2 * math.pi)

            x_m = self.orbit_wx - self.size + 15 + self.visual_offset
            x_mx = self.orbit_wx + self.orbit_ww - 15 - self.visual_offset
            y_m = self.orbit_wy - self.size + 15 + self.visual_offset
            y_mx = self.orbit_wy + self.orbit_wh - 15 - self.visual_offset

            d_mult = 1.0 if self.orbit_direction == 1 else -1.0
            t_ang = math.pi if self.orbit_phase == 0 else (math.pi * 0.5 if self.orbit_phase == 1 else (0.0 if self.orbit_phase == 2 else math.pi * 1.5))
            if self.orbit_direction == -1:
                t_ang = (t_ang + math.pi) % (2 * math.pi)

            c_spd = base_spd
            if self.orbit_phase == 0:
                self.y = y_m
                self.x -= c_spd * dt * d_mult
                if self.orbit_direction == 1 and self.x <= x_m:
                    self.x = x_m; self.orbit_phase = 1; self.orbit_counter += 1
                elif self.orbit_direction == -1 and self.x >= x_mx:
                    self.x = x_mx; self.orbit_phase = 3; self.orbit_counter += 1
            elif self.orbit_phase == 1:
                self.x = x_m
                self.y += c_spd * dt * d_mult
                if self.orbit_direction == 1 and self.y >= y_mx:
                    self.y = y_mx; self.orbit_phase = 2; self.orbit_counter += 1
                elif self.orbit_direction == -1 and self.y <= y_m:
                    self.y = y_m; self.orbit_phase = 0; self.orbit_counter += 1
            elif self.orbit_phase == 2:
                self.y = y_mx
                self.x += c_spd * dt * d_mult
                if self.orbit_direction == 1 and self.x >= x_mx:
                    self.x = x_mx; self.orbit_phase = 3; self.orbit_counter += 1
                elif self.orbit_direction == -1 and self.x <= x_m:
                    self.x = x_m; self.orbit_phase = 1; self.orbit_counter += 1
            elif self.orbit_phase == 3:
                self.x = x_mx
                self.y -= c_spd * dt * d_mult
                if self.orbit_direction == 1 and self.y <= y_m:
                    self.y = y_m; self.orbit_phase = 0; self.orbit_counter += 1
                elif self.orbit_direction == -1 and self.y >= y_mx:
                    self.y = y_mx; self.orbit_phase = 2; self.orbit_counter += 1

            if hasattr(self, 'orbit_counter') and self.orbit_counter >= 4 and self.orbit_phase == self.orbit_start_phase:
                self.is_orbiting = False
                self.angle = random.uniform(0, 2 * math.pi)
                self.vx, self.vy = math.cos(self.angle) * base_spd, math.sin(self.angle) * base_spd
                if app and app.big_wall_active and not app.big_wall_pending_destroy:
                    app.big_wall_pending_destroy = True
                    app.big_wall_destroy_timer = 5.0
                self.finalize_transforms(settings)
                return

            self.angle = (self.angle + ((t_ang - self.angle + math.pi) % (2 * math.pi) - math.pi) * (dt * 12.0)) % (2 * math.pi)
            self.vx, self.vy = math.cos(self.angle) * c_spd, math.sin(self.angle) * c_spd
            self.finalize_transforms(settings)
            return

        n_x = self.x + (self.vx * dt)
        n_y = self.y + (self.vy * dt)
        r_sz = self.size - (self.visual_offset * 2)

        if walls:
            for i in range(len(walls) - 1, -1, -1):
                r = walls[i]["rect"]
                if (n_x + self.visual_offset < r[0] + r[2] and n_x + self.visual_offset + r_sz > r[0] and n_y + self.visual_offset < r[1] + r[3] and n_y + self.visual_offset + r_sz > r[1]):
                    if self.is_super:
                        if walls[i].get("is_big", False) and app:
                            app.big_wall_active = False
                            app.big_wall_pending_destroy = False
                            app.big_wall_timer = 0.0
                            for s in spider_list:
                                if s.is_orbiting:
                                    s.is_orbiting = False
                                    s.angle = random.uniform(0, 2 * math.pi)

                        if app and hasattr(app, 'particle_emitter'):
                            app.particle_emitter.spawn_shattered_wall(r, walls[i]["color"], self.size)

                        walls.pop(i)
                        if app and hasattr(app, 'redraw_walls'):
                            app.redraw_walls()
                        continue

                    if min(self.x + self.visual_offset + r_sz - r[0], r[0] + r[2] - (self.x + self.visual_offset)) < min(self.y + self.visual_offset + r_sz - r[1], r[1] + r[3] - (self.y + self.visual_offset)):
                        self.vx = -self.vx
                        n_x = r[0] - self.size + self.visual_offset - 2 if self.x + self.size / 2 < r[0] + r[2] / 2 else r[0] + r[2] - self.visual_offset + 2
                    else:
                        self.vy = -self.vy
                        n_y = r[1] - self.size + self.visual_offset - 2 if self.y + self.size / 2 < r[1] + r[3] / 2 else r[1] + r[3] - self.visual_offset + 2
                    self.angle = (math.atan2(self.vy, self.vx) + random.uniform(-0.1, 0.1)) % (2 * math.pi)
                    bounce_speed = max(base_spd, math.sqrt(self.vx ** 2 + self.vy ** 2) * 0.85)
                    self.vx = math.cos(self.angle) * bounce_speed
                    self.vy = math.sin(self.angle) * bounce_speed
                    self.x, self.y = n_x, n_y
                    self.finalize_transforms(settings)
                    return

        if self.is_super and app and hasattr(app, 'particle_emitter'):
            glow_sz = getattr(self, 'super_glow_size', self.size * 1.25)
            app.particle_emitter.spawn_super_trail(self.x, self.y, self.size, [1.0, 0.84, 0.0], glow_size=glow_sz)

        if app and app.gold_orb:
            orb_dist = math.sqrt(((app.gold_orb["x"] + app.gold_orb["size"] / 2) - (n_x + self.size / 2)) ** 2 + ((app.gold_orb["y"] + app.gold_orb["size"] / 2) - (n_y + self.size / 2)) ** 2)
            if orb_dist < ((self.size * 0.35) + (app.gold_orb["size"] / 2)):
                self.activate_super_power(15.0)
                app.gold_orb = None
                app.gold_orb_timer = 0.0
                app.gold_orb_spawn_time = random.uniform(20.0, 40.0)
                app.gold_orb_layer.canvas.clear()

        if spider_list:
            for other in list(spider_list):
                if not other or other.id == self.id or other.is_orbiting or other.is_grabbed:
                    continue
                dx = (other.x + other.size / 2) - (n_x + self.size / 2)
                dy = (other.y + other.size / 2) - (n_y + self.size / 2)
                distance = math.sqrt(dx ** 2 + dy ** 2)
                min_distance = (self.size * 0.35 + other.size * 0.35) - (self.visual_offset * 0.5 + other.visual_offset * 0.5)

                if not hasattr(self, '_active_passings'):
                    self._active_passings = set()
                if not hasattr(other, '_active_passings'):
                    other._active_passings = set()

                if distance < min_distance and distance > 0:
                    if self.is_super and not other.is_super:
                        try:
                            if app and hasattr(app, 'particle_emitter'):
                                app.particle_emitter.spawn_shattered_wall([other.x, other.y, other.size, other.size], [random.random(), random.random(), random.random(), 1.0], self.size)
                            other.canvas_widget.canvas.clear()
                            app.creature_layer.remove_widget(other.canvas_widget)
                            if other in spider_list:
                                spider_list.remove(other)
                        except Exception:
                            pass
                        continue
                    elif not self.is_super and other.is_super:
                        try:
                            if app and hasattr(app, 'particle_emitter'):
                                app.particle_emitter.spawn_shattered_wall([self.x, self.y, self.size, self.size], [random.random(), random.random(), random.random(), 1.0], other.size)
                            self.canvas_widget.canvas.clear()
                            app.creature_layer.remove_widget(self.canvas_widget)
                            if self in spider_list:
                                spider_list.remove(self)
                        except Exception:
                            pass
                        return

                    if other.id in self._active_passings or self.id in other._active_passings:
                        self.roll_speed = self.roll_angle = other.roll_speed = other.roll_angle = 0.0
                        continue
                    if random.random() < 0.50:
                        self._active_passings.add(other.id)
                        other._active_passings.add(self.id)
                        if app and hasattr(app, 'creature_layer'):
                            try:
                                app.creature_layer.remove_widget(self.canvas_widget)
                                app.creature_layer.add_widget(self.canvas_widget)
                            except Exception:
                                pass
                        continue

                    nx_vec, ny_vec = dx / distance, dy / distance
                    tx_vec, ty_vec = -ny_vec, nx_vec
                    v1n = self.vx * nx_vec + self.vy * ny_vec
                    v1t = self.vx * tx_vec + self.vy * ty_vec
                    v2n = other.vx * nx_vec + other.vy * ny_vec
                    v2t = other.vx * tx_vec + other.vy * ty_vec

                    if self.is_flung:
                        other.is_flung = True
                    elif other.is_flung:
                        self.is_flung = True

                    self.vx, self.vy = v2n * nx_vec + v1t * tx_vec, v2n * ny_vec + v1t * ty_vec
                    other.vx, other.vy = v1n * nx_vec + v2t * tx_vec, v1n * ny_vec + v2t * ty_vec
                    self.angle = math.atan2(self.vy, self.vx) % (2 * math.pi)
                    other.angle = math.atan2(other.vy, other.vx) % (2 * math.pi)

                    rel_vel_n = v1n - v2n
                    roll_intensity = max(20.0, abs(rel_vel_n) * 3.0)
                    self.roll_speed = -roll_intensity if rel_vel_n > 0 else roll_intensity
                    other.roll_speed = roll_intensity if rel_vel_n > 0 else -roll_intensity

                    overlap = min_distance - distance
                    n_x -= (overlap / 2) * nx_vec
                    n_y -= (overlap / 2) * ny_vec
                    other.x += (overlap / 2) * nx_vec
                    other.y += (overlap / 2) * ny_vec
                    self.x, self.y = n_x, n_y
                    self.finalize_transforms(settings)
                    return
                else:
                    if hasattr(self, '_active_passings') and other.id in self._active_passings:
                        self._active_passings.remove(other.id)
                    if hasattr(other, '_active_passings') and self.id in other._active_passings:
                        other._active_passings.remove(self.id)

        self.x, self.y = n_x, n_y
        sf_w = sw if sw > 100 else 1080
        sf_h = sh if sh > 100 else 1920
        if self.x + self.size < -50 or self.x > sf_w + 50 or self.y + self.size < -50 or self.y > sf_h + 50:
            edge = random.randint(0, 3)
            if edge == 0:
                self.x = -self.size + 10; self.y = random.randint(0, max(1, sf_h - self.size))
            elif edge == 1:
                self.x = sf_w - 10; self.y = random.randint(0, max(1, sf_h - self.size))
            elif edge == 2:
                self.x = random.randint(0, max(1, sf_w - self.size)); self.y = -self.size + 10
            elif edge == 3:
                self.x = random.randint(0, max(1, sf_w - self.size)); self.y = sf_h - 10
            self.angle = random.uniform(0, 2 * math.pi)
            self.vx, self.vy = math.cos(self.angle) * base_spd, math.sin(self.angle) * base_spd

        if abs(self.roll_speed) > 1.0:
            self.roll_angle += self.roll_speed * dt
            self.roll_speed *= 0.5
        else:
            self.roll_speed = 0.0
            if abs(self.roll_angle) > 0.1:
                self.roll_angle += (0.0 - self.roll_angle) * (dt * 8.0)
            else:
                self.roll_angle = 0.0
        self.finalize_transforms(settings)

    def finalize_transforms(self, settings=None):
        app = App.get_running_app()
        st = settings if (settings and isinstance(settings, dict)) else (app.settings if app else {})
        local = st.get("folder_settings", {}).get(self.assigned_folder, st)

        titreme_x = titreme_y = 0.0
        if self.is_grabbed and self.grab_timer > 0.15:
            oran = min(1.0, self.grab_timer / 3.0)
            titreme_gucu = (oran ** 1.3) * (self.size * 0.16)
            titreme_x = random.uniform(-titreme_gucu, titreme_gucu)
            titreme_y = random.uniform(-titreme_gucu, titreme_gucu)

        self.canvas_widget.pos = (self.x + titreme_x, self.y + titreme_y)

        if hasattr(self, 'rect_mesh') and hasattr(self, 'rect_w'):
            self.rect_mesh.pos = (
                self.x + titreme_x + (self.size - self.rect_w) / 2,
                self.y + titreme_y + (self.size - self.rect_h) / 2
            )
        if hasattr(self, 'super_glow') and hasattr(self, 'rect_w'):
            glow_factor = 1.25 if self.size <= 150 else (1.1 + 22.5 / self.size)
            glow_w, glow_h = self.rect_w * glow_factor, self.rect_h * glow_factor
            self.super_glow.pos = (
                self.x + titreme_x + (self.size - glow_w) / 2,
                self.y + titreme_y + (self.size - glow_h) / 2
            )

        self.rot_transform.origin = self.scale_transform.origin = self.canvas_widget.center
        move_deg = math.degrees(self.angle) % 360
        facing_mode = local.get("image_facing", 0) % 4
        fx, fy = 1, 1

        if self.is_orbiting:
            base_offset = facing_mode * 90
            if facing_mode == 1:
                t_ang = 90 if self.orbit_phase == 0 else (0 if self.orbit_phase == 1 else (270 if self.orbit_phase == 2 else 180))
            elif facing_mode == 2:
                if self.orbit_phase == 0: t_ang = 180; fx, fy = -1, 1
                elif self.orbit_phase == 1: t_ang = 270; fx, fy = 1, -1
                elif self.orbit_phase == 2: t_ang = 0; fx, fy = -1, 1
                else: t_ang = 90; fx, fy = 1, -1
            elif facing_mode == 3:
                t_ang = 270 if self.orbit_phase == 0 else (180 if self.orbit_phase == 1 else (90 if self.orbit_phase == 2 else 0))
            else:
                deg = 180 if self.orbit_phase == 0 else (90 if self.orbit_phase == 1 else (0 if self.orbit_phase == 2 else 270))
                t_ang = deg - base_offset

            if hasattr(self, 'orbit_direction') and self.orbit_direction == -1:
                fx = -fx
        else:
            if facing_mode == 0:
                t_ang = move_deg
                if 90 < (t_ang % 360) <= 270:
                    t_ang = t_ang - 180
                    fx = -1
            elif facing_mode == 1:
                t_ang = move_deg - 90
                if 90 < (move_deg % 360) <= 270:
                    fx = -1
            elif facing_mode == 2:
                t_ang = move_deg - 180
                if not (90 < (move_deg % 360) <= 270):
                    t_ang = t_ang - 180
                    fx = -1
            elif facing_mode == 3:
                t_ang = move_deg - 270
                if 90 < (move_deg % 360) <= 270:
                    fx = -1

        self.rot_transform.angle = t_ang + (self.roll_angle * fx)
        grab_scale = 1.0 + (min(1.0, self.grab_timer / 3.0) * 0.65) if self.is_grabbed else 1.0
        self.scale_transform.x, self.scale_transform.y = fx * grab_scale, fy * grab_scale

        if self.textures and self.anim_time > (local.get("anim_speed", 80) / 1000.0) and self.total_frames > 0:
            if self.is_grabbed or math.sqrt(self.vx ** 2 + self.vy ** 2) > 5:
                self.current_frame = (self.current_frame + 1) % self.total_frames
                if hasattr(self, 'rect_mesh') and self.textures.get(self.current_frame):
                    self.rect_mesh.texture = self.textures.get(self.current_frame)
                self.anim_time = 0
