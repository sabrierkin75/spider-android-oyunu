# -*- coding: utf-8 -*-
import random
import math
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle, PushMatrix, PopMatrix, Rotate, Mesh, Ellipse

try:
    from jnius import autoclass, PythonJavaClass, java_method
    from android.runnable import run_on_ui_thread
    activity = autoclass('org.kivy.android.PythonActivity').mActivity
    WindowManager = autoclass('android.view.WindowManager$LayoutParams')
    View = autoclass('android.view.View')
    Intent = autoclass('android.content.Intent')

    @run_on_ui_thread
    def force_fullscreen():
        window = activity.getWindow()
        decor = window.getDecorView()
        decor.setSystemUiVisibility(
            View.SYSTEM_UI_FLAG_LAYOUT_STABLE |
            View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION |
            View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN |
            View.SYSTEM_UI_FLAG_HIDE_NAVIGATION |
            View.SYSTEM_UI_FLAG_FULLSCREEN |
            View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
        )
        decor.setFocusable(True)
        decor.setFocusableInTouchMode(True)
        decor.requestFocus()

    class AndroidKeyListener(PythonJavaClass):
        __javainterfaces__ = ['android/view/View$OnKeyListener']
        __javacontext__ = 'app'

        def __init__(self, app_ref):
            super().__init__()
            self.app = app_ref

        @java_method('(Landroid/view/View;ILandroid/view/KeyEvent;)Z')
        def onKey(self, view, keyCode, event):
            action = event.getAction()
            repeat_count = event.getRepeatCount()
            if action == 0 and repeat_count > 0:
                return True
            Clock.schedule_once(lambda dt: self.app._handle_android_native_key(keyCode, action))
            if keyCode not in (24, 25, 164):
                return True
            return False

    ANDROID_AVAILABLE = True
except ImportError:
    activity = None
    WindowManager = None
    View = None
    Intent = None
    ANDROID_AVAILABLE = False

    def force_fullscreen():
        pass

    def run_on_ui_thread(func):
        return func

    class AndroidKeyListener:
        def __init__(self, app_ref):
            pass

def set_screen_awake(aktif=False):
    if not ANDROID_AVAILABLE:
        return

    @run_on_ui_thread
    def _set_flag():
        if aktif:
            activity.getWindow().addFlags(WindowManager.FLAG_KEEP_SCREEN_ON)
        else:
            activity.getWindow().clearFlags(WindowManager.FLAG_KEEP_SCREEN_ON)

    try:
        _set_flag()
    except Exception:
        pass

def request_all_files_access():
    if not ANDROID_AVAILABLE:
        return
    try:
        Build = autoclass('android.os.Build$VERSION')
        if Build.SDK_INT >= 30:
            Environment = autoclass('android.os.Environment')
            if not Environment.isExternalStorageManager():
                Uri = autoclass('android.net.Uri')
                Settings = autoclass('android.provider.Settings')
                intent = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION)
                pkg_uri = Uri.parse(f"package:{activity.getPackageName()}")
                intent.setData(pkg_uri)
                activity.startActivity(intent)
    except Exception as e:
        print(f"İzin yönlendirme hatası: {e}")

class ParticleEmitter:
    """Yok olan duvarların, süper mod efektlerinin ve yıldız parçacıklarının yöneticisi."""
    def __init__(self, canvas):
        self.canvas = canvas
        self.particles = []

    def spawn_shattered_wall(self, rect, color, creature_size=120):
        x, y, w, h = rect
        effect_type = random.choice([0, 1, 2])
        num_particles = random.randint(30, 50)
        size_factor = max(1.0, creature_size / 120.0)

        for _ in range(num_particles):
            p_x = random.uniform(x, x + w)
            p_y = random.uniform(y, y + h)
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(50, 250) * size_factor
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed

            r = min(1.0, max(0.0, color[0] + random.uniform(-0.15, 0.15)))
            g = min(1.0, max(0.0, color[1] + random.uniform(-0.15, 0.15)))
            b = min(1.0, max(0.0, color[2] + random.uniform(-0.15, 0.15)))

            self.particles.append({
                "type": effect_type,
                "x": p_x, "y": p_y,
                "vx": vx, "vy": vy,
                "size": random.uniform(8, 20) * (1.0 + (size_factor - 1.0) * 0.4),
                "color": [r, g, b, 1.0],
                "life": 1.5,
                "decay": random.uniform(1.0, 2.0),
                "rot": random.uniform(0, 360),
                "rot_speed": random.uniform(-180, 180)
            })

    def spawn_super_trail(self, x, y, size, color, glow_size=150.0):
        num_particles = random.randint(4, 7)
        cx = x + size / 2
        cy = y + size / 2
        for _ in range(num_particles):
            p_x = cx + random.uniform(-glow_size / 2, glow_size / 2)
            p_y = cy + random.uniform(-glow_size / 2, glow_size / 2)
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(25, 60)

            r_neon = random.uniform(0.3, 1.0)
            g_neon = random.uniform(0.3, 1.0)
            b_neon = random.uniform(0.3, 1.0)
            max_channel = max(r_neon, g_neon, b_neon)
            if max_channel > 0:
                r_neon /= max_channel
                g_neon /= max_channel
                b_neon /= max_channel

            self.particles.append({
                "type": 2,
                "sub_type": random.choice(["orb", "star"]),
                "x": p_x, "y": p_y,
                "vx": math.cos(angle) * speed,
                "vy": math.sin(angle) * speed,
                "size": random.uniform(14, 26) * (size / 120.0),
                "glow_size": glow_size,
                "life": 0.95,
                "decay": random.uniform(1.2, 2.0),
                "neon_color": [r_neon, g_neon, b_neon],
                "rot": random.uniform(0, 360),
                "rot_speed": random.uniform(-150, 150)
            })

    def update_particles(self, dt):
        self.canvas.clear()
        valid_particles = []
        for p in self.particles:
            if p and isinstance(p, dict) and "life" in p and "type" in p:
                p["life"] -= dt * p.get("decay", 1.0)
                if 0 < p["life"]:
                    valid_particles.append(p)
        self.particles = valid_particles

        with self.canvas:
            for p in self.particles:
                alpha = min(1.0, max(0.0, p["life"]))
                if p["type"] == 2:
                    p["x"] += p["vx"] * dt
                    p["y"] += p["vy"] * dt
                    p["vx"] *= 0.92
                    p["vy"] *= 0.92
                    p["size"] += dt * 9.0
                    p["rot"] += p["rot_speed"] * dt

                    nc = p.get("neon_color", [1.0, 0.9, 0.0])
                    if p.get("sub_type", "orb") == "orb":
                        Color(nc[0], nc[1], nc[2], alpha * 0.35)
                        Ellipse(pos=(p["x"] - p["size"] / 2, p["y"] - p["size"] / 2), size=(p["size"], p["size"]))
                        Color(1.0, 1.0, 1.0, alpha * 0.85)
                        Ellipse(pos=(p["x"] - p["size"] / 4, p["y"] - p["size"] / 4), size=(p["size"] / 2, p["size"] / 2))
                    else:
                        PushMatrix()
                        Rotate(angle=p["rot"], origin=(p["x"], p["y"]), axis=(0, 0, 1))
                        Color(nc[0], nc[1], nc[2], alpha * 0.4)
                        Ellipse(pos=(p["x"] - p["size"] / 2, p["y"] - p["size"] / 6), size=(p["size"], p["size"] / 3))
                        Ellipse(pos=(p["x"] - p["size"] / 6, p["y"] - p["size"] / 2), size=(p["size"] / 3, p["size"]))
                        Color(1.0, 1.0, 1.0, alpha * 0.85)
                        Ellipse(pos=(p["x"] - p["size"] / 2.5, p["y"] - p["size"] / 12), size=(p["size"] / 1.25, p["size"] / 6))
                        Ellipse(pos=(p["x"] - p["size"] / 12, p["y"] - p["size"] / 2.5), size=(p["size"] / 6, p["size"] / 1.25))
                        PopMatrix()
                elif p["type"] == 0:
                    p["x"] += p["vx"] * dt
                    p["y"] += p["vy"] * dt
                    p["rot"] += p["rot_speed"] * dt
                    c = p.get("color", [1, 1, 1, 1])
                    Color(c[0], c[1], c[2], alpha)
                    PushMatrix()
                    Rotate(angle=p["rot"], origin=(p["x"], p["y"]), axis=(0, 0, 1))
                    Rectangle(pos=(p["x"] - p["size"] / 2, p["y"] - p["size"] / 2), size=(p["size"], p["size"]))
                    PopMatrix()
                elif p["type"] == 1:
                    p["x"] += p["vx"] * dt
                    p["y"] += p["vy"] * dt
                    p["rot"] += p["rot_speed"] * dt
                    c = p.get("color", [1, 1, 1, 1])
                    Color(c[0], c[1], c[2], alpha)
                    PushMatrix()
                    Rotate(angle=p["rot"], origin=(p["x"], p["y"]), axis=(0, 0, 1))
                    s = p["size"] / 2
                    v1 = [p["x"], p["y"] + s, 0, 0, p["x"] - s, p["y"] - s / 2, 0, 0, p["x"] + s, p["y"] - s / 2, 0, 0]
                    v2 = [p["x"], p["y"] - s, 0, 0, p["x"] - s, p["y"] + s / 2, 0, 0, p["x"] + s, p["y"] + s / 2, 0, 0]
                    Mesh(vertices=v1, indices=[0, 1, 2], mode='triangles')
                    Mesh(vertices=v2, indices=[0, 1, 2], mode='triangles')
                    PopMatrix()
