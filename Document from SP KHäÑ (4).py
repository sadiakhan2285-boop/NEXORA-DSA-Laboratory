# main.py
# NEXORA — Data Structures & Algorithms Laboratory
#
# Files that must sit in the SAME folder as this main.py:
#   theme_visualizer.py   (your colours: APP_NAME, APP_SUBTITLE, COLORS, DARK_COLORS, FONT)
#   sound_effects.py      (NEW: the sound engine, nothing to install on Windows)
#   list_visualizer.py, linkedlist_visualizer.py (or linked_list.py), stack_visualizer.py,
#   queue_visualizer.py, tree_visualizer.py, graph_visualizer.py,
#   searching.py (or search_visualizer.py), sorting.py (or sort_visualizer.py)
#
# Everything marked "NEW" below was added to your code; the rest is unchanged.

import math
import time
import customtkinter as ctk
import importlib
import importlib.util
import inspect
import tkinter as tk
from tkinter import messagebox

# NEW: the theme is read from theme_visualizer.py (as before). If that file is
# missing, theme.py is tried, and finally built-in colours are used.
try:
    from theme_visualizer import (
        APP_NAME,
        APP_SUBTITLE,
        COLORS,
        DARK_COLORS,
        FONT
    )
except ImportError:
    try:
        from theme import (
            APP_NAME,
            APP_SUBTITLE,
            COLORS,
            DARK_COLORS,
            FONT
        )
    except ImportError:
        APP_NAME = "NEXORA"
        APP_SUBTITLE = "DATA STRUCTURES & ALGORITHMS LABORATORY"
        FONT = "Segoe UI"
        DARK_COLORS = {
            "background": "#050A12", "sidebar": "#08111D", "sidebar_hover": "#142B46",
            "surface": "#0B1624", "border": "#1B2A40", "text": "#EAF1FB",
            "muted": "#8EA0B9", "danger": "#FF6B81"
        }
        COLORS = {
            "background": "#EDF2F8", "sidebar": "#08111D", "sidebar_hover": "#142B46",
            "surface": "#FFFFFF", "border": "#D2DDEA", "text": "#0E1A2B",
            "muted": "#5B6F8C", "danger": "#DD4458"
        }

# NEW: sound module (sound_effects.py). If the file is missing the app simply
# stays silent instead of crashing.
try:
    from sound_effects import SoundManager
except ImportError:
    SoundManager = None


class _SilentSound:
    """Used only when sound_effects.py cannot be found."""
    enabled = False
    backend = "none"

    def set_enabled(self, enabled):
        self.enabled = False

    def play(self, name, throttle=0.0):
        pass

    def stop(self):
        pass

    def describe(self):
        return "sound_effects.py was not found next to main.py."


# NEW: branding constants
BRAND_NAME = "NEXORA"
DEVELOPER_NAME = "SADIA PERVEEN"
DEVELOPER_ROLE = "Developer & Designer"
ACCENT = "#22D3EE"


# -------------------------------------------------
# APPLICATION SETTINGS
# -------------------------------------------------

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


# NEW: a module can have several possible file names; the first file that
# exists in the folder is used (your names first, then the generated ones).
MODULES = {
    "List / Array": ("list_visualizer", [
        "ArrayVisualizer", "ListVisualizer"
    ]),
    "Linked List": (("linkedlist_visualizer", "linked_list"), [
        "LinkedListVisualizer"
    ]),
    "Stack": ("stack_visualizer", [
        "StackVisualizer"
    ]),
    "Queue": ("queue_visualizer", [
        "QueueVisualizer"
    ]),
    "Tree": ("tree_visualizer", [
        "TreeVisualizer"
    ]),
    "Graph": ("graph_visualizer", [
        "GraphVisualizer"
    ]),
    "Searching": (("searching", "search_visualizer"), [
        "SearchingVisualizer", "SearchVisualizer"
    ]),
    "Sorting": (("sorting", "sort_visualizer"), [
        "SortingVisualizer", "SortVisualizer"
    ]),
}


# -------------------------------------------------
# NEW: SMALL COLOUR HELPERS
# -------------------------------------------------

def to_hex(color, fallback="#0B1624"):
    """Make sure a colour is a plain '#rrggbb' string (tk.Canvas needs that)."""
    if isinstance(color, (tuple, list)) and color:
        color = color[-1]
    if isinstance(color, str) and len(color) == 7 and color.startswith("#"):
        return color
    return fallback


def _rgb(color):
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def blend(first, second, amount):
    """Mix two '#rrggbb' colours. amount 0 = first, 1 = second."""
    r1, g1, b1 = _rgb(first)
    r2, g2, b2 = _rgb(second)
    return "#%02x%02x%02x" % (round(r1 + (r2 - r1) * amount),
                              round(g1 + (g2 - g1) * amount),
                              round(b1 + (b2 - b1) * amount))


def import_first_available(file_names):
    """Import the first module that exists. Returns (module, file_name)."""
    names = file_names if isinstance(file_names, (list, tuple)) else (file_names,)
    for name in names:
        try:
            found = importlib.util.find_spec(name)
        except (ImportError, ValueError):
            found = None
        if found is not None:
            return importlib.import_module(name), name
    raise ImportError(
        "File not found. Put "
        + " or ".join(f"{name}.py" for name in names)
        + " in the same folder as main.py."
    )


# -------------------------------------------------
# NEW: MOVING 3D LOGO (pure maths, no tkinter inside)
# -------------------------------------------------

class LogoScene:
    """Describes one frame of the animated logo: three tilted rings that spin
    in 3D, glowing nodes travelling on them, a pulsing core and (optionally) a
    twinkling starfield. frame(t) returns plain numbers so the drawing code can
    be tkinter, matplotlib or anything else."""

    RING_COLORS = ("#22D3EE", "#3B82F6", "#A78BFA")
    MAX_LINKS = 24

    def __init__(self, size, bg, stars=0, points=56, seed=11):
        self.size = size
        self.bg = to_hex(bg)
        self.points = points
        self.star_data = []
        state = seed
        for _ in range(stars):
            values = []
            for _ in range(5):
                state = (state * 1103515245 + 12345) & 0x7FFFFFFF
                values.append(state / 0x7FFFFFFF)
            x, y, speed, phase, radius = values
            self.star_data.append((x * size, y * size, 0.4 + speed * 1.6,
                                   phase * 6.28, 0.7 + radius * 1.1))

    @staticmethod
    def _rotate(x, y, z, ax, ay, az):
        cos_a, sin_a = math.cos(ax), math.sin(ax)
        y, z = y * cos_a - z * sin_a, y * sin_a + z * cos_a
        cos_b, sin_b = math.cos(ay), math.sin(ay)
        x, z = x * cos_b + z * sin_b, -x * sin_b + z * cos_b
        cos_c, sin_c = math.cos(az), math.sin(az)
        x, y = x * cos_c - y * sin_c, x * sin_c + y * cos_c
        return x, y, z

    def _project(self, x, y, z, scale):
        perspective = 1.0 + 0.18 * z
        center = self.size / 2
        return center + scale * x * perspective, center - scale * y * perspective

    def frame(self, t):
        size, bg = self.size, self.bg
        radius = size * 0.42
        rings, nodes = [], []
        for k, color in enumerate(self.RING_COLORS):
            ax = t * (0.55 + 0.22 * k) + k * 2.1
            ay = t * (0.80 - 0.17 * k) + k * 1.3
            az = k * 1.05 + 0.3 * math.sin(t * 0.4 + k)
            scale = radius * (1.0 - 0.19 * k)
            pts = []
            for i in range(self.points):
                u = 2 * math.pi * i / self.points
                x, y, z = self._rotate(math.cos(u), math.sin(u), 0.0, ax, ay, az)
                px, py = self._project(x, y, z, scale)
                pts.append((px, py, z))
            start = 0
            for i in range(self.points):
                if pts[i - 1][2] < 0 <= pts[i][2]:
                    start = i
                    break
            ordered = [pts[(start + i) % self.points] for i in range(self.points)]
            front, back, in_front = [], [], True
            for point in ordered:
                if in_front and point[2] >= 0:
                    front.append((point[0], point[1]))
                else:
                    in_front = False
                    back.append((point[0], point[1]))
            if back and front:
                back.insert(0, front[-1])
                front.append(back[1])
                back.append(front[0])
            rings.append({"front": front, "back": back, "color": color,
                          "front_color": color, "back_color": blend(color, bg, 0.62)})
            speed = (1.1 - 0.25 * k) * (1 if k % 2 == 0 else -1)
            for j in range(3):
                u = t * speed + j * 2 * math.pi / 3 + k
                x, y, z = self._rotate(math.cos(u), math.sin(u), 0.0, ax, ay, az)
                px, py = self._project(x, y, z, scale)
                depth = (z + 1) / 2
                node_radius = size * 0.030 * (0.75 + 0.35 * depth)
                nodes.append({
                    "x": px, "y": py, "r": node_radius, "z": z,
                    "color": blend(color, bg, 0.45 * (1 - depth)),
                    "glow_r": node_radius * 1.9,
                    "glow_color": blend(color, bg, 0.78),
                    "ring": k})
        links = []
        limit = radius * 0.62
        for a in range(len(nodes)):
            for b in range(a + 1, len(nodes)):
                if nodes[a]["ring"] == nodes[b]["ring"]:
                    continue
                dist = math.hypot(nodes[a]["x"] - nodes[b]["x"], nodes[a]["y"] - nodes[b]["y"])
                if dist < limit and len(links) < self.MAX_LINKS:
                    strength = 1 - dist / limit
                    links.append((nodes[a]["x"], nodes[a]["y"], nodes[b]["x"], nodes[b]["y"],
                                  blend(bg, "#7DE8F7", 0.2 + 0.6 * strength)))
        pulse = 1 + 0.07 * math.sin(2.4 * t)
        center = size / 2
        core = [(size * 0.115 * pulse, blend(bg, "#22D3EE", 0.10))]
        shades = ("#0E7490", "#14A5BD", "#22D3EE", "#7DF2FF", "#D8FBFF", "#FFFFFF")
        for i, shade in enumerate(shades):
            core.append((size * 0.062 * pulse * (1 - 0.17 * i), shade))
        spark, spin = [], t * 0.9
        for i in range(8):
            r = size * (0.052 if i % 2 == 0 else 0.017)
            angle = spin + i * math.pi / 4
            spark.append((center + r * math.cos(angle), center + r * math.sin(angle)))
        stars = []
        for x0, y0, speed, phase, star_r in self.star_data:
            x = (x0 - speed * t * size * 0.02) % size
            y = y0 + 2 * math.sin(t * 0.5 + phase)
            brightness = 0.25 + 0.55 * (0.5 + 0.5 * math.sin(phase + t * 1.6))
            stars.append((x, y, star_r, blend(bg, "#BFEFFF", brightness)))
        return {"stars": stars, "rings": rings, "links": links, "nodes": nodes,
                "core": core, "spark": spark, "center": (center, center)}


class AnimatedLogo(tk.Canvas):
    """tkinter canvas that plays a LogoScene. start() / stop() / set_fps()."""

    def __init__(self, parent, size=120, bg="#0B1624", stars=0, points=56, fps=30):
        bg = to_hex(bg)
        super().__init__(parent, width=size, height=size, bg=bg,
                         highlightthickness=0, bd=0)
        self.size = size
        self.scene = LogoScene(size, bg, stars=stars, points=points)
        self.fps = fps
        self._job = None
        self._begin = time.monotonic()
        self._count = 0
        self._build_items(stars)

    def _build_items(self, stars):
        bg = self.scene.bg
        create_oval, create_line = self.create_oval, self.create_line
        thin = max(1, round(self.size / 150))
        thick = max(2, round(self.size / 95))
        self._star_items = [create_oval(0, 0, 1, 1, fill=bg, outline="") for _ in range(stars)]
        self._link_items = [create_line(0, 0, 1, 1, fill=bg, width=1, state="hidden")
                            for _ in range(LogoScene.MAX_LINKS)]
        self._ring_items = []
        for _ in range(3):
            back = create_line(0, 0, 1, 1, 2, 2, fill=bg, width=thin, smooth=True,
                               capstyle="round", state="hidden")
            front = create_line(0, 0, 1, 1, 2, 2, fill=bg, width=thick, smooth=True,
                                capstyle="round", state="hidden")
            self._ring_items.append((back, front))
        self._glow_items = [create_oval(0, 0, 1, 1, fill=bg, outline="") for _ in range(9)]
        self._node_items = [create_oval(0, 0, 1, 1, fill=bg, outline="") for _ in range(9)]
        self._core_items = [create_oval(0, 0, 1, 1, fill=bg, outline="") for _ in range(7)]
        self._spark_item = self.create_polygon(0, 0, 1, 1, 2, 2, fill="#FFFFFF", outline="")

    # ------------------------------------------------------------ control
    def start(self):
        if self._job is None:
            self._tick()

    def stop(self):
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:
                pass
        self._job = None

    def set_fps(self, fps):
        self.fps = max(1, fps)

    def set_background(self, color):
        color = to_hex(color)
        self.scene.bg = color
        try:
            self.configure(bg=color)
        except tk.TclError:
            pass

    def destroy(self):
        self.stop()
        super().destroy()

    # ------------------------------------------------------------- drawing
    def _tick(self):
        self._job = None
        try:
            if not self.winfo_exists():
                return
            self._apply(self.scene.frame(time.monotonic() - self._begin))
            self._count += 1
            self._job = self.after(int(1000 / self.fps), self._tick)
        except tk.TclError:
            self._job = None

    def _set_line(self, item, points, color):
        if len(points) < 2:
            self.itemconfigure(item, state="hidden")
            return
        flat = [value for point in points for value in point]
        self.coords(item, *flat)
        self.itemconfigure(item, fill=color, state="normal")

    def _apply(self, frame):
        coords, configure = self.coords, self.itemconfigure
        twinkle = self._count % 4 == 0
        for item, (x, y, r, color) in zip(self._star_items, frame["stars"]):
            coords(item, x - r, y - r, x + r, y + r)
            if twinkle:
                configure(item, fill=color)
        for index, item in enumerate(self._link_items):
            if index < len(frame["links"]):
                x1, y1, x2, y2, color = frame["links"][index]
                coords(item, x1, y1, x2, y2)
                configure(item, fill=color, state="normal")
            else:
                configure(item, state="hidden")
        for (back, front), ring in zip(self._ring_items, frame["rings"]):
            self._set_line(back, ring["back"], ring["back_color"])
            self._set_line(front, ring["front"], ring["front_color"])
        for glow, node, data in zip(self._glow_items, self._node_items, frame["nodes"]):
            x, y = data["x"], data["y"]
            r, g = data["r"], data["glow_r"]
            coords(glow, x - g, y - g, x + g, y + g)
            configure(glow, fill=data["glow_color"])
            coords(node, x - r, y - r, x + r, y + r)
            configure(node, fill=data["color"])
        cx, cy = frame["center"]
        for item, (r, color) in zip(self._core_items, frame["core"]):
            coords(item, cx - r, cy - r, cx + r, cy + r)
            configure(item, fill=color)
        flat = [value for point in frame["spark"] for value in point]
        coords(self._spark_item, *flat)


class NexoraApp(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.title("NEXORA | Data Structures & Algorithms Laboratory")
        self.geometry("1450x900")
        self.minsize(1100, 700)

        self.dark_mode = True
        self.current_page = None
        self.current_module = None

        self.colors = DARK_COLORS

        # NEW: sound engine + moving logos
        self.sound = SoundManager(enabled=True) if SoundManager else _SilentSound()
        self.sidebar_logo = None
        self.hero_logo = None
        self.shimmer_job = None
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        self.configure(fg_color=self.colors["background"])

        self.create_layout()
        self.show_dashboard(play_sound=False)

        # NEW: startup sound once the window is visible
        self.after(450, lambda: self.sound.play("startup"))

    # -------------------------------------------------
    # MAIN LAYOUT
    # -------------------------------------------------

    def create_layout(self):

        self.sidebar = ctk.CTkFrame(
            self,
            width=245,
            corner_radius=0,
            fg_color=self.colors["sidebar"]
        )
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        self.main_area = ctk.CTkFrame(
            self,
            corner_radius=0,
            fg_color=self.colors["background"]
        )
        self.main_area.pack(
            side="right",
            fill="both",
            expand=True
        )

        self.create_sidebar()
        self.create_header()

        self.content = ctk.CTkFrame(
            self.main_area,
            corner_radius=0,
            fg_color="transparent"
        )
        self.content.pack(
            fill="both",
            expand=True,
            padx=25,
            pady=20
        )

    # -------------------------------------------------
    # SIDEBAR
    # -------------------------------------------------

    def create_sidebar(self):

        # NEW: developer card is packed first so it never gets cut off
        card = ctk.CTkFrame(
            self.sidebar,
            corner_radius=14,
            fg_color=self.colors["sidebar_hover"]
        )
        card.pack(side="bottom", fill="x", padx=14, pady=(0, 16))
        initials = "".join(word[0] for word in DEVELOPER_NAME.split()[:2])
        ctk.CTkLabel(
            card,
            text=initials,
            width=40,
            height=40,
            corner_radius=20,
            fg_color=ACCENT,
            text_color="#04131A",
            font=(FONT, 14, "bold")
        ).pack(side="left", padx=(12, 10), pady=12)
        info = ctk.CTkFrame(card, fg_color="transparent")
        info.pack(side="left", pady=10)
        ctk.CTkLabel(
            info,
            text=DEVELOPER_NAME,
            font=(FONT, 12, "bold"),
            text_color=ACCENT
        ).pack(anchor="w")
        ctk.CTkLabel(
            info,
            text=DEVELOPER_ROLE,
            font=(FONT, 10),
            text_color="#94A3B8"
        ).pack(anchor="w")

        # NEW: moving 3D logo above the name
        self.sidebar_logo = AnimatedLogo(
            self.sidebar,
            size=84,
            bg=self.colors["sidebar"],
            points=40,
            fps=26
        )
        self.sidebar_logo.pack(pady=(20, 0))
        self.sidebar_logo.start()

        self.logo_text = ctk.CTkLabel(
            self.sidebar,
            text=BRAND_NAME,
            font=(FONT, 29, "bold"),
            text_color=ACCENT
        )
        self.logo_text.pack(pady=(2, 0))
        self.start_shimmer()

        subtitle = ctk.CTkLabel(
            self.sidebar,
            text="DSA LABORATORY",
            font=(FONT, 10, "bold"),
            text_color="#94A3B8"
        )
        subtitle.pack(pady=(0, 14))

        navigation = [
            ("⌂", "Dashboard", self.show_dashboard),
            ("▤", "List / Array", lambda: self.open_module("List / Array")),
            ("↔", "Linked List", lambda: self.open_module("Linked List")),
            ("▥", "Stack", lambda: self.open_module("Stack")),
            ("⇄", "Queue", lambda: self.open_module("Queue")),
            ("◇", "Tree", lambda: self.open_module("Tree")),
            ("◎", "Graph", lambda: self.open_module("Graph")),
            ("⌕", "Searching", lambda: self.open_module("Searching")),
            ("⇅", "Sorting", lambda: self.open_module("Sorting")),
        ]

        for symbol, title, command in navigation:

            button = ctk.CTkButton(
                self.sidebar,
                text=f"  {symbol}     {title}",
                anchor="w",
                height=40,
                corner_radius=9,
                font=(FONT, 13),
                fg_color="transparent",
                hover_color=self.colors["sidebar_hover"],
                text_color=self.colors["text"],
                command=command
            )
            button.pack(fill="x", padx=15, pady=2)
            self.add_hover_sound(button)

        separator = ctk.CTkFrame(
            self.sidebar,
            height=1,
            fg_color=self.colors["border"]
        )
        separator.pack(fill="x", padx=18, pady=10)

        code_lab = ctk.CTkButton(
            self.sidebar,
            text="  ◈     Code Lab",
            anchor="w",
            height=40,
            corner_radius=9,
            fg_color="transparent",
            hover_color=self.colors["sidebar_hover"],
            text_color=self.colors["text"],
            command=lambda: self.open_optional("code_lab")
        )
        code_lab.pack(fill="x", padx=15, pady=2)
        self.add_hover_sound(code_lab)

        performance = ctk.CTkButton(
            self.sidebar,
            text="  ◷     Performance",
            anchor="w",
            height=40,
            corner_radius=9,
            fg_color="transparent",
            hover_color=self.colors["sidebar_hover"],
            text_color=self.colors["text"],
            command=lambda: self.open_optional("performance")
        )
        performance.pack(fill="x", padx=15, pady=2)
        self.add_hover_sound(performance)

    # -------------------------------------------------
    # NEW: SOUND HELPERS
    # -------------------------------------------------

    def add_hover_sound(self, button):
        """Soft tick when the mouse moves over a button."""
        try:
            button.bind(
                "<Enter>",
                lambda _event: self.sound.play("hover", 0.18),
                add="+"
            )
        except Exception:
            pass

    def sound_label(self):
        return "♪  Sound ON" if self.sound.enabled else "♪  Sound OFF"

    def toggle_sound(self):

        enabling = not self.sound.enabled
        self.sound.set_enabled(enabling)
        self.sound_button.configure(text=self.sound_label())

        if enabling:
            if self.sound.backend == "none":
                messagebox.showinfo(
                    "Sound",
                    self.sound.describe()
                    + "\n\nWindows: nothing to install.\n"
                    "macOS / Linux: run   python -m pip install pygame"
                )
                return
            self.sound.play("toggle_on")

    # -------------------------------------------------
    # NEW: SHIMMERING LOGO TEXT
    # -------------------------------------------------

    def start_shimmer(self):

        begin = time.monotonic()

        def step():
            try:
                if not self.logo_text.winfo_exists():
                    return
                wave = 0.5 + 0.5 * math.sin((time.monotonic() - begin) * 1.9)
                self.logo_text.configure(
                    text_color=blend("#1BB6D0", "#E6FCFF", wave)
                )
                self.shimmer_job = self.after(70, step)
            except Exception:
                self.shimmer_job = None

        step()

    # -------------------------------------------------
    # HEADER
    # -------------------------------------------------

    def create_header(self):

        self.header = ctk.CTkFrame(
            self.main_area,
            height=65,
            corner_radius=0,
            fg_color=self.colors["surface"]
        )
        self.header.pack(fill="x")
        self.header.pack_propagate(False)

        self.page_title = ctk.CTkLabel(
            self.header,
            text="Dashboard",
            font=(FONT, 21, "bold"),
            text_color=self.colors["text"]
        )
        self.page_title.pack(side="left", padx=28)

        self.theme_button = ctk.CTkButton(
            self.header,
            text="☀ / ☾",
            width=90,
            height=35,
            command=self.toggle_theme
        )
        self.theme_button.pack(side="right", padx=25)
        self.add_hover_sound(self.theme_button)

        # NEW: sound on / off button
        self.sound_button = ctk.CTkButton(
            self.header,
            text=self.sound_label(),
            width=120,
            height=35,
            command=self.toggle_sound
        )
        self.sound_button.pack(side="right", padx=(0, 0))

    # -------------------------------------------------
    # CLEAR CONTENT
    # -------------------------------------------------

    def clear_content(self):

        # NEW: stop the logo of the page that is being removed
        if self.hero_logo is not None:
            self.hero_logo.stop()
            self.hero_logo = None

        # NEW: stop animations of the visualizer that is being left
        self.stop_current_visualizer()

        for widget in self.content.winfo_children():
            widget.destroy()

        self.current_module = None

    def stop_current_visualizer(self):

        for widget in self.content.winfo_children():
            for method in ("stop_animation", "_pause"):
                action = getattr(widget, method, None)
                if callable(action):
                    try:
                        action()
                    except Exception:
                        pass

    # -------------------------------------------------
    # DASHBOARD
    # -------------------------------------------------

    def show_dashboard(self, play_sound=True):

        if play_sound:
            self.sound.play("back")

        self.clear_content()
        self.page_title.configure(text="Dashboard")
        self.sidebar_logo.set_fps(26)

        hero = ctk.CTkFrame(
            self.content,
            corner_radius=18,
            fg_color="#142B46",
            height=190
        )
        hero.pack(fill="x", pady=(0, 22))
        hero.pack_propagate(False)

        # NEW: big moving logo on the right side of the banner
        self.hero_logo = AnimatedLogo(
            hero,
            size=176,
            bg="#142B46",
            stars=22,
            points=60,
            fps=30
        )
        self.hero_logo.pack(side="right", padx=(10, 26), pady=7)
        self.hero_logo.start()

        ctk.CTkLabel(
            hero,
            text="Welcome to NEXORA",
            font=(FONT, 31, "bold"),
            text_color="#FFFFFF"
        ).pack(anchor="w", padx=28, pady=(26, 4))

        ctk.CTkLabel(
            hero,
            text="DATA STRUCTURES & ALGORITHMS LABORATORY",
            font=(FONT, 12, "bold"),
            text_color="#22D3EE"
        ).pack(anchor="w", padx=30)

        ctk.CTkLabel(
            hero,
            text="Explore, visualize and understand data structures and algorithms.",
            font=(FONT, 13),
            text_color="#CBD5E1"
        ).pack(anchor="w", padx=30, pady=(10, 4))

        # NEW: developer credit inside the banner
        ctk.CTkLabel(
            hero,
            text=f"Designed & Developed by  {DEVELOPER_NAME}",
            font=(FONT, 11, "bold"),
            text_color="#7DE8F7"
        ).pack(anchor="w", padx=30, pady=(4, 0))

        ctk.CTkLabel(
            self.content,
            text="Data Structures",
            font=(FONT, 21, "bold"),
            text_color=self.colors["text"]
        ).pack(anchor="w", pady=(0, 12))

        grid = ctk.CTkFrame(
            self.content,
            fg_color="transparent"
        )
        grid.pack(fill="x")

        cards = [
            ("List / Array", "Manage and visualize arrays"),
            ("Linked List", "Explore linked list operations"),
            ("Stack", "Visualize stack operations"),
            ("Queue", "Explore queue operations"),
            ("Tree", "Understand tree structures"),
            ("Graph", "Explore graph structures"),
        ]

        for index, (name, description) in enumerate(cards):

            row = index // 3
            column = index % 3

            card = ctk.CTkFrame(
                grid,
                corner_radius=14,
                height=130,
                fg_color=self.colors["surface"],
                border_width=1,
                border_color=self.colors["border"]
            )
            card.grid(
                row=row,
                column=column,
                padx=7,
                pady=7,
                sticky="nsew"
            )
            card.grid_propagate(False)

            ctk.CTkLabel(
                card,
                text=name,
                font=(FONT, 17, "bold"),
                text_color=self.colors["text"]
            ).pack(anchor="w", padx=17, pady=(18, 5))

            ctk.CTkLabel(
                card,
                text=description,
                font=(FONT, 11),
                text_color=self.colors["muted"]
            ).pack(anchor="w", padx=17)

            open_button = ctk.CTkButton(
                card,
                text="Open Module  →",
                height=29,
                width=125,
                command=lambda n=name: self.open_module(n)
            )
            open_button.pack(anchor="w", padx=17, pady=10)
            self.add_hover_sound(open_button)

        for column in range(3):
            grid.grid_columnconfigure(column, weight=1)

        ctk.CTkLabel(
            self.content,
            text="Algorithms",
            font=(FONT, 21, "bold"),
            text_color=self.colors["text"]
        ).pack(anchor="w", pady=(18, 8))

        algorithm_frame = ctk.CTkFrame(
            self.content,
            fg_color="transparent"
        )
        algorithm_frame.pack(fill="x")

        searching_button = ctk.CTkButton(
            algorithm_frame,
            text="⌕   Searching",
            height=45,
            command=lambda: self.open_module("Searching")
        )
        searching_button.pack(side="left", expand=True, fill="x", padx=7)
        self.add_hover_sound(searching_button)

        sorting_button = ctk.CTkButton(
            algorithm_frame,
            text="⇅   Sorting",
            height=45,
            command=lambda: self.open_module("Sorting")
        )
        sorting_button.pack(side="left", expand=True, fill="x", padx=7)
        self.add_hover_sound(sorting_button)

    # -------------------------------------------------
    # LOAD MODULE CLASS
    # -------------------------------------------------

    def find_module_class(self, module, possible_names):

        for name in possible_names:
            cls = getattr(module, name, None)

            if inspect.isclass(cls):
                return cls

        # Fallback: find a suitable Tkinter frame class
        for name, cls in inspect.getmembers(module, inspect.isclass):

            if cls.__module__ != module.__name__:
                continue

            try:
                if issubclass(cls, (ctk.CTkFrame, tk.Frame)):
                    return cls
            except TypeError:
                pass

        return None

    # -------------------------------------------------
    # OPEN MODULE
    # -------------------------------------------------

    def open_module(self, module_name):

        self.sound.play("click")
        self.clear_content()
        self.page_title.configure(text=module_name)

        file_name, class_names = MODULES[module_name]

        try:
            # NEW: the first existing file name is used
            module, file_name = import_first_available(file_name)

            visualizer_class = self.find_module_class(
                module,
                class_names
            )

            if visualizer_class is None:
                raise ImportError(
                    f"No visualizer class found in {file_name}.py"
                )

            self.current_module = visualizer_class

            self.mount_visualizer(visualizer_class)

            # NEW: slower logo while a visualizer is open (saves CPU)
            self.sidebar_logo.set_fps(12)
            self.sound.play("open")

        except Exception as error:

            self.show_module_error(
                module_name,
                file_name if isinstance(file_name, str) else " / ".join(file_name),
                error
            )

    # -------------------------------------------------
    # MOUNT MODULE
    # -------------------------------------------------

    def mount_visualizer(self, visualizer_class):

        try:
            frame = visualizer_class(self.content)

            if isinstance(frame, (ctk.CTkFrame, tk.Frame)):
                frame.pack(fill="both", expand=True)
                return

            if isinstance(frame, tk.Toplevel):
                self.content.destroy()
                self.content = ctk.CTkFrame(
                    self.main_area,
                    fg_color="transparent"
                )
                self.content.pack(
                    fill="both",
                    expand=True,
                    padx=25,
                    pady=20
                )
                return

            raise TypeError(
                "Visualizer must inherit from CTkFrame or Frame."
            )

        except Exception:
            raise

    # -------------------------------------------------
    # OPTIONAL MODULES
    # -------------------------------------------------

    def open_optional(self, file_name):

        self.sound.play("click")
        self.clear_content()
        self.page_title.configure(text=file_name.replace("_", " ").title())

        try:
            module = importlib.import_module(file_name)

            classes = [
                cls for name, cls in inspect.getmembers(
                    module, inspect.isclass
                )
                if cls.__module__ == module.__name__
            ]

            if not classes:
                raise ImportError("No visualizer class found.")

            self.mount_visualizer(classes[0])
            self.sidebar_logo.set_fps(12)
            self.sound.play("open")

        except Exception as error:
            self.show_module_error(
                file_name.replace("_", " ").title(),
                file_name,
                error
            )

    # -------------------------------------------------
    # ERROR SCREEN
    # -------------------------------------------------

    def show_module_error(self, module_name, file_name, error):

        # NEW: warning sound
        self.sound.play("error")

        self.clear_content()

        ctk.CTkLabel(
            self.content,
            text=f"{module_name} could not be opened",
            font=(FONT, 24, "bold"),
            text_color=self.colors["danger"]
        ).pack(pady=(70, 15))

        ctk.CTkLabel(
            self.content,
            text=f"Check {file_name}.py and its visualizer class.",
            font=(FONT, 14),
            text_color=self.colors["text"]
        ).pack(pady=5)

        ctk.CTkLabel(
            self.content,
            text=str(error),
            font=(FONT, 11),
            text_color=self.colors["muted"],
            wraplength=750
        ).pack(pady=15)

        ctk.CTkButton(
            self.content,
            text="Back to Dashboard",
            command=self.show_dashboard
        ).pack(pady=15)

    # -------------------------------------------------
    # THEME
    # -------------------------------------------------

    def toggle_theme(self):

        self.sound.play("toggle_on")
        self.dark_mode = not self.dark_mode

        if self.dark_mode:
            self.colors = DARK_COLORS
            ctk.set_appearance_mode("dark")
        else:
            self.colors = COLORS
            ctk.set_appearance_mode("light")

        self.configure(fg_color=self.colors["background"])

        self.sidebar.configure(
            fg_color=self.colors["sidebar"]
        )

        # NEW: the logo background follows the sidebar colour
        self.sidebar_logo.set_background(self.colors["sidebar"])

        self.main_area.configure(
            fg_color=self.colors["background"]
        )

        self.header.configure(
            fg_color=self.colors["surface"]
        )

        self.page_title.configure(
            text_color=self.colors["text"]
        )

        self.show_dashboard(play_sound=False)

    # -------------------------------------------------
    # NEW: CLOSE WINDOW
    # -------------------------------------------------

    def on_close(self):

        for logo in (self.sidebar_logo, self.hero_logo):
            if logo is not None:
                logo.stop()

        self.stop_current_visualizer()
        self.sound.stop()
        self.destroy()


# -------------------------------------------------
# RUN APPLICATION
# -------------------------------------------------

if __name__ == "__main__":

    app = NexoraApp()
    app.mainloop()
