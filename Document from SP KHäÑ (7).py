"""AlgoVision - Tree Visualizer module.

Interactive Binary Search Tree / AVL Tree learning lab built with
customtkinter and matplotlib.

Features
--------
* Two engines in one: plain BST (unbalanced) and AVL (self-balancing with
  LL / RR / LR / RL rotations that are reported in the log).
* Insert, delete (leaf / one child / two children with in-order successor),
  search with depth, minimum, maximum and Lowest Common Ancestor (LCA).
* Step-by-step animated traversals: in-order, pre-order, post-order and
  level-order, with visit-order badges and a result sequence.
* Live statistics: size, height, leaves, min -> max and balance status,
  plus balance factors drawn on every node.
* "Balance Tree" (rebuild a perfectly balanced tree), random tree, balanced
  and skewed examples, undo / redo (mode aware), adjustable animation speed.
* Optional voice announcements (pyttsx3).

NOTE: the drawing methods are called `_render_tree` / `_refresh_view` on
purpose. Never rename them to `_draw` / `_refresh` because customtkinter's
CTkFrame already uses `_draw` internally and would crash.
"""

import queue
import random
import threading
from collections import deque
from tkinter import messagebox

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

try:
    import pyttsx3
except Exception:  # pyttsx3 is optional
    pyttsx3 = None


DEFAULT_COLORS = {
    "surface": "#111C2E", "surface_alt": "#18263B",
    "primary": "#5B8DEF", "secondary": "#22C7A9",
    "accent": "#8B7CF6",
    "text": "#F3F6FC", "muted": "#9AA9BD",
    "border": "#26364D", "danger": "#F06B78",
    "warning": "#F4B860",
}


# =========================================================================
#                              DATA STRUCTURE
# =========================================================================
class TreeNode:
    """A single node of the binary tree."""

    __slots__ = ("key", "left", "right", "height")

    def __init__(self, key):
        self.key = key
        self.left = None
        self.right = None
        self.height = 1


class BinaryTree:
    """Binary Search Tree that can optionally self-balance as an AVL tree.

    The class is pure Python (no GUI) so it can be unit-tested on its own.
    """

    def __init__(self, balanced=False):
        self.root = None
        self.balanced = balanced

    # ---------------------------- helpers -------------------------------
    @staticmethod
    def _height(node):
        return node.height if node else 0

    @classmethod
    def _update(cls, node):
        node.height = 1 + max(cls._height(node.left), cls._height(node.right))
        return node

    @classmethod
    def _balance_factor(cls, node):
        return cls._height(node.left) - cls._height(node.right) if node else 0

    @classmethod
    def _rotate_right(cls, y):
        x = y.left
        y.left = x.right
        x.right = y
        cls._update(y)
        cls._update(x)
        return x

    @classmethod
    def _rotate_left(cls, x):
        y = x.right
        x.right = y.left
        y.left = x
        cls._update(x)
        cls._update(y)
        return y

    def _fix(self, node, rotations):
        """Update the height and, in AVL mode, rebalance the node."""
        self._update(node)
        if not self.balanced:
            return node
        factor = self._balance_factor(node)
        key = node.key
        if factor > 1:
            if self._balance_factor(node.left) < 0:
                node.left = self._rotate_left(node.left)
                rotations.append(f"Left-Right rotation at {key}")
            else:
                rotations.append(f"Right rotation at {key}")
            return self._rotate_right(node)
        if factor < -1:
            if self._balance_factor(node.right) > 0:
                node.right = self._rotate_right(node.right)
                rotations.append(f"Right-Left rotation at {key}")
            else:
                rotations.append(f"Left rotation at {key}")
            return self._rotate_left(node)
        return node

    # --------------------------- mutations ------------------------------
    def insert(self, key):
        """Insert key. Returns {'ok': bool, 'rotations': [str]}."""
        rotations = []
        inserted = [False]

        def rec(node):
            if node is None:
                inserted[0] = True
                return TreeNode(key)
            if key < node.key:
                node.left = rec(node.left)
            elif key > node.key:
                node.right = rec(node.right)
            else:
                return node
            return self._fix(node, rotations)

        self.root = rec(self.root)
        return {"ok": inserted[0], "rotations": rotations}

    def _remove_min(self, node, rotations):
        if node.left is None:
            return node.right, node.key
        node.left, smallest = self._remove_min(node.left, rotations)
        return self._fix(node, rotations), smallest

    def delete(self, key):
        """Delete key. Returns {'ok': bool, 'rotations': [str], 'note': str}."""
        rotations = []
        note = [""]
        deleted = [False]

        def rec(node):
            if node is None:
                return None
            if key < node.key:
                node.left = rec(node.left)
            elif key > node.key:
                node.right = rec(node.right)
            else:
                deleted[0] = True
                if node.left is None:
                    note[0] = "Node had no left child: its right subtree moved up."
                    return node.right
                if node.right is None:
                    note[0] = "Node had no right child: its left subtree moved up."
                    return node.left
                node.right, successor = self._remove_min(node.right, rotations)
                note[0] = f"Node had two children: replaced by in-order successor {successor}."
                node.key = successor
            return self._fix(node, rotations)

        self.root = rec(self.root)
        return {"ok": deleted[0], "rotations": rotations, "note": note[0]}

    def clear(self):
        self.root = None

    def rebuild_balanced(self):
        """Rebuild the tree as a perfectly balanced BST from its sorted keys."""
        keys = self.inorder()

        def build(low, high):
            if low > high:
                return None
            mid = (low + high) // 2
            node = TreeNode(keys[mid])
            node.left = build(low, mid - 1)
            node.right = build(mid + 1, high)
            return self._update(node)

        self.root = build(0, len(keys) - 1)

    # ---------------------------- queries -------------------------------
    def trace(self, key):
        """Keys visited while searching for `key` (ends at the match or leaf)."""
        path, node = [], self.root
        while node:
            path.append(node.key)
            if key == node.key:
                break
            node = node.left if key < node.key else node.right
        return path

    def contains(self, key):
        path = self.trace(key)
        return bool(path) and path[-1] == key

    def spine(self, side):
        """Keys along the far-left (min) or far-right (max) edge."""
        path, node = [], self.root
        while node:
            path.append(node.key)
            node = node.left if side == "left" else node.right
        return path

    def lca_path(self, a, b):
        """Path from the root to the Lowest Common Ancestor of keys a and b."""
        low, high = min(a, b), max(a, b)
        path, node = [], self.root
        while node:
            path.append(node.key)
            if high < node.key:
                node = node.left
            elif low > node.key:
                node = node.right
            else:
                break
        return path

    def inorder(self):
        out = []

        def rec(node):
            if node:
                rec(node.left)
                out.append(node.key)
                rec(node.right)

        rec(self.root)
        return out

    def preorder(self):
        out = []

        def rec(node):
            if node:
                out.append(node.key)
                rec(node.left)
                rec(node.right)

        rec(self.root)
        return out

    def postorder(self):
        out = []

        def rec(node):
            if node:
                rec(node.left)
                rec(node.right)
                out.append(node.key)

        rec(self.root)
        return out

    def levelorder(self):
        out, pending = [], deque([self.root] if self.root else [])
        while pending:
            node = pending.popleft()
            out.append(node.key)
            if node.left:
                pending.append(node.left)
            if node.right:
                pending.append(node.right)
        return out

    def size(self):
        return len(self.inorder())

    def height(self):
        return self._height(self.root)

    def leaf_count(self):
        def rec(node):
            if node is None:
                return 0
            if node.left is None and node.right is None:
                return 1
            return rec(node.left) + rec(node.right)

        return rec(self.root)

    def is_balanced(self):
        def rec(node):
            if node is None:
                return True
            return (abs(self._balance_factor(node)) <= 1
                    and rec(node.left) and rec(node.right))

        return rec(self.root)

    def min_key(self):
        spine = self.spine("left")
        return spine[-1] if spine else None

    def max_key(self):
        spine = self.spine("right")
        return spine[-1] if spine else None

    # ------------------------- snapshot / layout ------------------------
    def snapshot(self):
        """Immutable nested-tuple copy of the structure: (key, left, right)."""
        def rec(node):
            return None if node is None else (node.key, rec(node.left), rec(node.right))

        return rec(self.root)

    def restore(self, structure):
        def rec(data):
            if data is None:
                return None
            node = TreeNode(data[0])
            node.left = rec(data[1])
            node.right = rec(data[2])
            return self._update(node)

        self.root = rec(structure)

    def layout(self):
        """Return (nodes, edges) for drawing. x = in-order rank, y = depth."""
        nodes, edges, counter = [], [], [0]

        def walk(node, depth, parent):
            if node is None:
                return
            if parent is not None:
                edges.append((parent.key, node.key))
            walk(node.left, depth + 1, node)
            nodes.append({
                "key": node.key, "x": counter[0], "depth": depth,
                "bf": self._balance_factor(node),
                "leaf": node.left is None and node.right is None,
            })
            counter[0] += 1
            walk(node.right, depth + 1, node)

        walk(self.root, 0, None)
        return nodes, edges


# =========================================================================
#                                  GUI
# =========================================================================
class TreeVisualizer(ctk.CTkFrame):
    """Professional Tree module for AlgoVision (BST + AVL)."""

    MAX_NODES = 31        # <-- yahan tree ke nodes ki limit badlo
    MAX_HISTORY = 50
    MAX_LOG = 40
    KEY_LIMIT = 9999
    EXAMPLE = (50, 30, 70, 20, 40, 60, 80)
    SKEWED_EXAMPLE = (10, 20, 30, 40, 50, 60, 70)

    def __init__(self, parent, colors=None, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        # Merge with defaults so a partial theme dict can never raise KeyError.
        self.colors = {**DEFAULT_COLORS, **(colors or {})}
        self.tree = BinaryTree(balanced=False)
        self.history, self.redo_history, self.log = [], [], []
        self.animation_job = None
        self.anim_frames = []
        self.anim_index = 0
        self.pending_commit = None
        self.voice_available = pyttsx3 is not None
        self.voice_enabled = False
        self.voice_queue = queue.Queue()
        self.voice_thread = None
        self.voice_stop = threading.Event()
        self._build_ui()
        self._refresh_view()

    # ------------------------------ UI ---------------------------------
    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        header = ctk.CTkFrame(self, fg_color=self.colors["surface"],
                              corner_radius=18, border_width=1,
                              border_color=self.colors["border"])
        header.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 10))
        header.grid_columnconfigure(0, weight=1)
        left = ctk.CTkFrame(header, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w", padx=20, pady=15)
        ctk.CTkLabel(left, text="ALGOVISION  /  DATA STRUCTURES",
                     font=("Inter", 10, "bold"),
                     text_color=self.colors["secondary"]).pack(anchor="w")
        ctk.CTkLabel(left, text="Tree Visualizer",
                     font=("Inter", 25, "bold"),
                     text_color=self.colors["text"]).pack(anchor="w", pady=(3, 2))
        ctk.CTkLabel(left, text="Binary Search Tree  •  AVL rotations  •  Traversals  •  Interactive learning lab",
                     font=("Inter", 11),
                     text_color=self.colors["muted"]).pack(anchor="w")
        ctk.CTkLabel(header, text=f"MAX NODES  {self.MAX_NODES}",
                     font=("Inter", 11, "bold"),
                     text_color=self.colors["warning"]).grid(
                         row=0, column=1, padx=22, pady=18)

        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 8))
        toolbar.grid_columnconfigure(0, weight=1)
        self.stats = ctk.CTkLabel(toolbar, text="", font=("Inter", 11, "bold"),
                                  text_color=self.colors["muted"])
        self.stats.grid(row=0, column=0, sticky="w", padx=3)
        self._small_button(toolbar, "↶ Undo", self.undo).grid(row=0, column=1, padx=3)
        self._small_button(toolbar, "↷ Redo", self.redo).grid(row=0, column=2, padx=3)
        self._small_button(toolbar, "Clear", self.clear_tree,
                           self.colors["danger"]).grid(row=0, column=3, padx=3)

        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=2, column=0, sticky="nsew", padx=18, pady=(4, 14))
        self.content.grid_columnconfigure(0, weight=3)
        self.content.grid_columnconfigure(1, weight=2)
        self.content.grid_rowconfigure(0, weight=1)
        self._build_visual()
        self._build_console()

    def _build_visual(self):
        panel = ctk.CTkFrame(self.content, fg_color=self.colors["surface"],
                             corner_radius=18, border_width=1,
                             border_color=self.colors["border"])
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=1)
        top = ctk.CTkFrame(panel, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=18, pady=(15, 6))
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text="Live Tree Visualization",
                     font=("Inter", 16, "bold"),
                     text_color=self.colors["text"]).grid(row=0, column=0, sticky="w")
        self.mode_text = ctk.CTkLabel(top, text="", font=("Inter", 10, "bold"),
                                      text_color=self.colors["secondary"])
        self.mode_text.grid(row=0, column=1, sticky="e")

        self.fig = Figure(figsize=(8.4, 5.2), dpi=100)
        self.fig.patch.set_facecolor(self.colors["surface"])
        self.ax = self.fig.add_subplot(111)
        self.fig.subplots_adjust(left=0.02, right=0.98, top=0.98, bottom=0.02)
        self.canvas = FigureCanvasTkAgg(self.fig, master=panel)
        canvas_widget = self.canvas.get_tk_widget()
        # Match the Tk widget background to the theme (default is white).
        canvas_widget.configure(bg=self.colors["surface"], highlightthickness=0)
        canvas_widget.grid(row=1, column=0, sticky="nsew", padx=10, pady=5)

        self.sequence_label = ctk.CTkLabel(
            panel, text="", font=("Consolas", 11, "bold"),
            text_color=self.colors["warning"], wraplength=640, justify="left")
        self.sequence_label.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 4))

        footer = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=12)
        footer.grid(row=3, column=0, sticky="ew", padx=14, pady=(5, 14))
        for i in range(5):
            footer.grid_columnconfigure(i, weight=1)
        self.size_value = self._metric(footer, "NODES", "0", 0)
        self.height_value = self._metric(footer, "HEIGHT", "0", 1)
        self.leaf_value = self._metric(footer, "LEAVES", "0", 2)
        self.range_value = self._metric(footer, "MIN → MAX", "—", 3)
        self.balance_value = self._metric(footer, "BALANCED", "YES", 4)

    def _metric(self, parent, title, value, col):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=0, column=col, sticky="ew", padx=8, pady=8)
        ctk.CTkLabel(box, text=title, font=("Inter", 9, "bold"),
                     text_color=self.colors["muted"]).pack()
        label = ctk.CTkLabel(box, text=value, font=("Inter", 14, "bold"),
                             text_color=self.colors["text"])
        label.pack(pady=(2, 0))
        return label

    def _build_console(self):
        panel = ctk.CTkScrollableFrame(
            self.content, fg_color=self.colors["surface"], corner_radius=18,
            border_width=1, border_color=self.colors["border"])
        panel.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        panel.grid_columnconfigure(0, weight=1)
        self._console_row = 0

        def place(widget, padx=(14, 14), pady=(3, 3)):
            widget.grid(row=self._console_row, column=0, sticky="ew", padx=padx, pady=pady)
            self._console_row += 1

        place(ctk.CTkLabel(panel, text="Operations Console", anchor="w",
                           font=("Inter", 16, "bold"), text_color=self.colors["text"]),
              padx=(17, 14), pady=(12, 2))
        place(ctk.CTkLabel(panel, text="Choose a mode, type a number, then operate", anchor="w",
                           font=("Inter", 10), text_color=self.colors["muted"]),
              padx=(17, 14), pady=(0, 8))

        self._section(panel, "TREE MODE", place)
        self.mode_selector = ctk.CTkSegmentedButton(
            panel, values=["BST", "AVL"], command=self.change_mode,
            font=("Inter", 11, "bold"), height=34,
            fg_color=self.colors["surface_alt"],
            selected_color=self.colors["primary"],
            selected_hover_color=self.colors["primary"],
            unselected_color=self.colors["surface_alt"],
            unselected_hover_color=self.colors["border"],
            text_color="#FFFFFF")
        self.mode_selector.set("BST")
        place(self.mode_selector)

        self.entry = ctk.CTkEntry(
            panel, placeholder_text="Value (e.g. 45)   •   LCA: two values 20,40",
            height=40, border_color=self.colors["border"])
        place(self.entry, pady=(8, 6))
        self.entry.bind("<Return>", lambda _event: self.insert_node())

        self._section(panel, "CORE OPERATIONS", place)
        core = ctk.CTkFrame(panel, fg_color="transparent")
        place(core)
        core.grid_columnconfigure((0, 1), weight=1)
        self._grid_buttons(core, [
            ("＋ INSERT", self.insert_node, self.colors["primary"]),
            ("− DELETE", self.delete_node, self.colors["danger"]),
            ("◎ SEARCH", self.search_node, self.colors["secondary"]),
            ("⌥ LCA (a,b)", self.find_lca, self.colors["accent"]),
            ("▼ MINIMUM", self.find_min, None),
            ("▲ MAXIMUM", self.find_max, None),
        ])

        self._section(panel, "TRAVERSALS (animated)", place)
        trav = ctk.CTkFrame(panel, fg_color="transparent")
        place(trav)
        trav.grid_columnconfigure((0, 1), weight=1)
        self._grid_buttons(trav, [
            ("In-order", lambda: self.run_traversal("inorder"), None),
            ("Pre-order", lambda: self.run_traversal("preorder"), None),
            ("Post-order", lambda: self.run_traversal("postorder"), None),
            ("Level-order", lambda: self.run_traversal("levelorder"), None),
        ])

        self._section(panel, "ADVANCED", place)
        adv = ctk.CTkFrame(panel, fg_color="transparent")
        place(adv)
        adv.grid_columnconfigure((0, 1), weight=1)
        self._grid_buttons(adv, [
            ("⚖ Balance Tree", self.balance_tree, self.colors["secondary"]),
            ("Random Tree", self.random_tree, None),
            ("Load Example", lambda: self.load_example(False), None),
            ("Skewed Example", lambda: self.load_example(True), None),
        ])

        self._section(panel, "ANIMATION & DISPLAY", place)
        anim = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=11)
        place(anim)
        anim.grid_columnconfigure(0, weight=1)
        self.animate_switch = ctk.CTkSwitch(
            anim, text="Animate operations", font=("Inter", 10),
            progress_color=self.colors["secondary"])
        self.animate_switch.select()
        self.animate_switch.grid(row=0, column=0, sticky="w", padx=12, pady=(9, 3))
        self.bf_switch = ctk.CTkSwitch(
            anim, text="Show balance factors", font=("Inter", 10),
            progress_color=self.colors["secondary"], command=self._rerender)
        self.bf_switch.select()
        self.bf_switch.grid(row=1, column=0, sticky="w", padx=12, pady=3)
        ctk.CTkLabel(anim, text="Animation speed (slow → fast)", font=("Inter", 9),
                     text_color=self.colors["muted"]).grid(
                         row=2, column=0, sticky="w", padx=12, pady=(5, 0))
        self.speed_slider = ctk.CTkSlider(
            anim, from_=1, to=5, number_of_steps=4,
            progress_color=self.colors["secondary"],
            button_color=self.colors["secondary"],
            button_hover_color=self.colors["primary"])
        self.speed_slider.set(3)
        self.speed_slider.grid(row=3, column=0, sticky="ew", padx=12, pady=(2, 6))
        self._button(anim, "Stop / Skip Animation", self.stop_animation).grid(
            row=4, column=0, sticky="ew", padx=10, pady=(0, 10))

        self._section(panel, "VOICE ASSISTANT", place)
        voice = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=11)
        place(voice)
        voice.grid_columnconfigure(0, weight=1)
        vr = ctk.CTkFrame(voice, fg_color="transparent")
        vr.grid(row=0, column=0, sticky="ew", padx=9, pady=8)
        self.voice_switch = ctk.CTkSwitch(
            vr, text="Voice announcements", command=self.toggle_voice,
            font=("Inter", 10), progress_color=self.colors["secondary"])
        self.voice_switch.pack(side="left")
        self.voice_status = ctk.CTkLabel(
            vr, text="Available" if self.voice_available else "Install pyttsx3",
            font=("Inter", 9), text_color=self.colors["muted"])
        self.voice_status.pack(side="right")

        self._section(panel, "STATUS", place)
        self.status = ctk.CTkLabel(
            panel, text="Ready. Type a number and press INSERT.", anchor="w",
            font=("Inter", 10), text_color=self.colors["muted"],
            wraplength=300, justify="left")
        place(self.status, padx=(17, 14), pady=(4, 6))

        info = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=11)
        place(info, pady=(3, 7))
        ctk.CTkLabel(info, text="COMPLEXITY REFERENCE", font=("Inter", 9, "bold"),
                     text_color=self.colors["secondary"]).pack(anchor="w", padx=12, pady=(8, 3))
        ctk.CTkLabel(
            info, text="BST insert / search / delete: O(h)  (worst O(n))\n"
                       "AVL insert / search / delete: O(log n)\n"
                       "Traversals: O(n)  •  Min / Max: O(h)\n"
                       "Space: O(n) for n nodes",
            font=("Inter", 10), text_color=self.colors["muted"],
            justify="left").pack(anchor="w", padx=12, pady=(0, 8))

        self._section(panel, "RECENT OPERATIONS", place)
        self.log_box = ctk.CTkTextbox(panel, height=110, corner_radius=10,
                                      fg_color=self.colors["surface_alt"],
                                      text_color=self.colors["muted"],
                                      font=("Consolas", 10))
        place(self.log_box, pady=(3, 12))
        self.log_box.configure(state="disabled")

    def _section(self, parent, text, place):
        label = ctk.CTkLabel(parent, text=text, anchor="w", font=("Inter", 9, "bold"),
                             text_color=self.colors["secondary"])
        place(label, padx=(17, 14), pady=(9, 0))

    def _grid_buttons(self, frame, specs):
        for number, (text, command, color) in enumerate(specs):
            self._button(frame, text, command, color).grid(
                row=number // 2, column=number % 2, sticky="ew", padx=3, pady=3)

    def _button(self, parent, text, command, color=None):
        return ctk.CTkButton(parent, text=text, command=command, height=35,
                             corner_radius=9, font=("Inter", 10, "bold"),
                             fg_color=color or self.colors["surface_alt"],
                             hover_color=self.colors["primary"],
                             text_color="#FFFFFF")

    def _small_button(self, parent, text, command, color=None):
        return ctk.CTkButton(parent, text=text, command=command, height=30,
                             width=72, corner_radius=8,
                             font=("Inter", 10, "bold"),
                             fg_color=color or self.colors["surface_alt"],
                             hover_color=self.colors["primary"],
                             text_color=self.colors["text"])

    # ----------------------------- helpers ------------------------------
    def _capture(self):
        return (self.tree.balanced, self.tree.snapshot())

    def _restore(self, state):
        balanced, structure = state
        self.tree.balanced = balanced
        self.tree.restore(structure)
        self.mode_selector.set("AVL" if balanced else "BST")

    def _snapshot(self):
        self.history.append(self._capture())
        if len(self.history) > self.MAX_HISTORY:
            self.history.pop(0)
        self.redo_history.clear()

    def _status(self, message, color=None):
        self.status.configure(text=message, text_color=color or self.colors["muted"])

    def _log(self, message):
        self.log.append(message)
        self.log = self.log[-self.MAX_LOG:]
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        for item in reversed(self.log[-10:]):
            self.log_box.insert("end", "• " + item + "\n")
        self.log_box.configure(state="disabled")

    def _read_key(self):
        raw = self.entry.get().strip()
        if not raw:
            self._status("Enter a whole number first.", self.colors["danger"])
            return None
        try:
            key = int(raw)
        except ValueError:
            self._status(f"'{raw}' is not a whole number. Use values like 45 or -7.",
                         self.colors["danger"])
            return None
        if abs(key) > self.KEY_LIMIT:
            self._status(f"Please use numbers between -{self.KEY_LIMIT} and {self.KEY_LIMIT}.",
                         self.colors["danger"])
            return None
        return key

    def _read_two_keys(self):
        raw = self.entry.get().strip().replace(",", " ")
        parts = raw.split()
        if len(parts) != 2:
            self._status("LCA needs two numbers, for example: 20,40", self.colors["danger"])
            return None
        try:
            first, second = int(parts[0]), int(parts[1])
        except ValueError:
            self._status("LCA needs two whole numbers, for example: 20,40", self.colors["danger"])
            return None
        return first, second

    def _delay(self):
        speed = int(round(self.speed_slider.get()))
        return max(150, 1700 - speed * 300)

    # ---------------------------- operations ----------------------------
    def insert_node(self):
        self.stop_animation()
        key = self._read_key()
        if key is None:
            return
        if self.tree.size() >= self.MAX_NODES:
            self._status(f"TREE FULL: maximum {self.MAX_NODES} nodes reached.", self.colors["danger"])
            self._speak("Tree is full.")
            return
        if self.tree.contains(key):
            self._status(f"{key} already exists. A BST does not store duplicates.",
                         self.colors["warning"])
            self._speak(f"{key} already exists.")
            return
        frames = self._trace_frames(key, f"Empty spot found: {key} will be inserted here.")

        def commit():
            self._snapshot()
            info = self.tree.insert(key)
            self._log(f"INSERT {key}")
            for rotation in info["rotations"]:
                self._log("ROTATE " + rotation)
            self._refresh_view(marks={key: self.colors["secondary"]})
            message = f"INSERT successful. {key} added."
            if info["rotations"]:
                message += " AVL rebalanced: " + "; ".join(info["rotations"]) + "."
            self._status(message, self.colors["secondary"])
            self._speak(f"Inserted {key}." + (" The tree was rotated to stay balanced."
                                              if info["rotations"] else ""))

        self._run_animation(frames, commit)

    def delete_node(self):
        self.stop_animation()
        key = self._read_key()
        if key is None:
            return
        if not self.tree.contains(key):
            self._status(f"{key} was not found. Nothing to delete.", self.colors["warning"])
            self._speak(f"{key} is not in the tree.")
            return
        frames = self._trace_frames(key, "")

        def commit():
            self._snapshot()
            info = self.tree.delete(key)
            self._log(f"DELETE {key}")
            for rotation in info["rotations"]:
                self._log("ROTATE " + rotation)
            self._refresh_view()
            message = f"DELETE successful. {key} removed. {info['note']}"
            if info["rotations"]:
                message += " AVL rebalanced: " + "; ".join(info["rotations"]) + "."
            self._status(message, self.colors["secondary"])
            self._speak(f"Deleted {key}.")

        self._run_animation(frames, commit)

    def search_node(self):
        self.stop_animation()
        key = self._read_key()
        if key is None:
            return
        trace = self.tree.trace(key)
        if not trace:
            self._status("The tree is empty.", self.colors["warning"])
            self._speak("The tree is empty.")
            return
        found = trace[-1] == key
        frames = self._trace_frames(key, f"Reached an empty spot: {key} is NOT in the tree.")

        def commit():
            self._log(f"SEARCH {key} -> {'found' if found else 'not found'}")
            if found:
                self._refresh_view(marks={key: self.colors["secondary"]}, path=trace,
                                   reset_sequence=False)
                depth = len(trace) - 1
                self._status(f"FOUND {key} at depth {depth} after {len(trace)} comparison(s).",
                             self.colors["secondary"])
                self._speak(f"Found {key} at depth {depth}.")
            else:
                self._refresh_view(path=trace, reset_sequence=False)
                self._status(f"{key} is NOT in the tree ({len(trace)} comparison(s)).",
                             self.colors["warning"])
                self._speak(f"{key} was not found.")

        self._run_animation(frames, commit)

    def _spine_query(self, side):
        self.stop_animation()
        spine = self.tree.spine(side)
        if not spine:
            self._status("The tree is empty.", self.colors["warning"])
            self._speak("The tree is empty.")
            return
        name, direction = ("MINIMUM", "LEFT") if side == "left" else ("MAXIMUM", "RIGHT")
        frames = []
        for index, key in enumerate(spine):
            step = (f"Step {index + 1}/{len(spine)}: at {key}, keep going {direction}."
                    if index < len(spine) - 1
                    else f"Step {index + 1}/{len(spine)}: {key} has no {direction.lower()} child.")
            frames.append({"marks": {key: self.colors["warning"]},
                           "path": spine[:index + 1], "msg": step})
        target = spine[-1]

        def commit():
            self._log(f"{name} -> {target}")
            self._refresh_view(marks={target: self.colors["secondary"]}, path=spine,
                               reset_sequence=False)
            self._status(f"{name} value is {target}.", self.colors["secondary"])
            self._speak(f"The {name.lower()} value is {target}.")

        self._run_animation(frames, commit)

    def find_min(self):
        self._spine_query("left")

    def find_max(self):
        self._spine_query("right")

    def find_lca(self):
        self.stop_animation()
        pair = self._read_two_keys()
        if pair is None:
            return
        first, second = pair
        for value in (first, second):
            if not self.tree.contains(value):
                self._status(f"{value} is not in the tree, so LCA cannot be found.",
                             self.colors["warning"])
                return
        path = self.tree.lca_path(first, second)
        answer = path[-1]
        frames = []
        for index, key in enumerate(path):
            if index < len(path) - 1:
                side = "LEFT" if max(first, second) < key else "RIGHT"
                step = f"At {key}: both {first} and {second} are on the {side}, move {side}."
            else:
                step = f"At {key}: {first} and {second} split here (or one equals it). This is the LCA."
            frames.append({"marks": {key: self.colors["warning"]},
                           "path": path[:index + 1], "msg": step})

        def commit():
            self._log(f"LCA({first}, {second}) -> {answer}")
            marks = {first: self.colors["accent"], second: self.colors["accent"],
                     answer: self.colors["secondary"]}
            self._refresh_view(marks=marks, path=path, reset_sequence=False)
            self._status(f"Lowest Common Ancestor of {first} and {second} is {answer}.",
                         self.colors["secondary"])
            self._speak(f"The lowest common ancestor of {first} and {second} is {answer}.")

        self._run_animation(frames, commit)

    def run_traversal(self, kind):
        self.stop_animation()
        order = getattr(self.tree, kind)()
        if not order:
            self._status("The tree is empty. Insert some values first.", self.colors["warning"])
            self._speak("The tree is empty.")
            return
        names = {"inorder": "IN-ORDER (Left, Root, Right)",
                 "preorder": "PRE-ORDER (Root, Left, Right)",
                 "postorder": "POST-ORDER (Left, Right, Root)",
                 "levelorder": "LEVEL-ORDER (top to bottom)"}
        title = names[kind]
        frames = []
        for index, key in enumerate(order):
            marks = {visited: self.colors["accent"] for visited in order[:index]}
            marks[key] = self.colors["warning"]
            badges = {visited: position + 1 for position, visited in enumerate(order[:index + 1])}
            frames.append({"marks": marks, "badges": badges,
                           "msg": f"{title}: visiting {key} ({index + 1}/{len(order)})"})
        sequence = "  →  ".join(str(value) for value in order)

        def commit():
            marks = {value: self.colors["accent"] for value in order}
            badges = {value: position + 1 for position, value in enumerate(order)}
            self._refresh_view(marks=marks, badges=badges, reset_sequence=False)
            self.sequence_label.configure(text=f"{kind.upper()}:  {sequence}")
            self._log(f"{kind.upper()} -> {', '.join(str(v) for v in order)}")
            self._status(f"{title} finished. {len(order)} node(s) visited.",
                         self.colors["secondary"])
            self._speak(f"{kind} traversal finished.")

        self._run_animation(frames, commit)

    def balance_tree(self):
        self.stop_animation()
        if self.tree.root is None:
            self._status("The tree is empty. Nothing to balance.", self.colors["warning"])
            return
        before = self.tree.height()
        self._snapshot()
        self.tree.rebuild_balanced()
        after = self.tree.height()
        self._log(f"BALANCE tree: height {before} -> {after}")
        self._refresh_view()
        self._status(f"Tree rebuilt as a perfectly balanced BST. Height {before} → {after}.",
                     self.colors["secondary"])
        self._speak(f"Tree balanced. Height changed from {before} to {after}.")

    def random_tree(self):
        self.stop_animation()
        count = min(random.randint(8, 12), self.MAX_NODES)
        values = random.sample(range(1, 100), count)
        self._snapshot()
        self.tree.clear()
        for value in values:
            self.tree.insert(value)
        self._log("RANDOM tree: " + ", ".join(str(v) for v in values))
        self._refresh_view()
        self._status(f"Random tree created with {count} nodes in {self._mode_name()} mode.",
                     self.colors["secondary"])
        self._speak("Random tree created.")

    def load_example(self, skewed):
        self.stop_animation()
        values = self.SKEWED_EXAMPLE if skewed else self.EXAMPLE
        self._snapshot()
        self.tree.clear()
        for value in values:
            self.tree.insert(value)
        self._log(("SKEWED" if skewed else "BALANCED") + " example: "
                  + ", ".join(str(v) for v in values))
        self._refresh_view()
        if skewed:
            hint = ("In BST mode this becomes a chain (height 7). Switch to AVL and reload to "
                    "see rotations keep it balanced.")
        else:
            hint = "A perfectly balanced tree with root 50."
        self._status(f"Example loaded. {hint}", self.colors["secondary"])
        self._speak("Example tree loaded.")

    def clear_tree(self):
        self.stop_animation()
        if self.tree.root is None:
            self._status("The tree is already empty.")
            return
        if messagebox.askyesno("Clear Tree", "Remove every node from the tree?"):
            count = self.tree.size()
            self._snapshot()
            self.tree.clear()
            self._log("CLEAR tree")
            self._refresh_view()
            self._status(f"Tree cleared. Removed {count} node(s).", self.colors["secondary"])
            self._speak("The tree has been cleared.")

    def change_mode(self, value):
        self.stop_animation()
        wants_avl = value == "AVL"
        if wants_avl == self.tree.balanced:
            return
        self._snapshot()
        self.tree.balanced = wants_avl
        message = ""
        if wants_avl and not self.tree.is_balanced():
            self.tree.rebuild_balanced()
            message = " The existing tree was rebuilt so it satisfies the AVL rule."
        self._log(f"MODE -> {self._mode_name()}")
        self._refresh_view()
        if wants_avl:
            self._status("AVL mode: every insert / delete now rebalances with rotations." + message,
                         self.colors["secondary"])
            self._speak("A V L mode on.")
        else:
            self._status("BST mode: the tree no longer rebalances itself.", self.colors["warning"])
            self._speak("B S T mode on.")

    def undo(self):
        self.stop_animation()
        if not self.history:
            self._status("There is no operation to undo.", self.colors["warning"])
            return
        self.redo_history.append(self._capture())
        self._restore(self.history.pop())
        self._refresh_view()
        self._status("Last operation undone.", self.colors["secondary"])
        self._speak("Undo completed.")

    def redo(self):
        self.stop_animation()
        if not self.redo_history:
            self._status("There is no operation to redo.", self.colors["warning"])
            return
        self.history.append(self._capture())
        self._restore(self.redo_history.pop())
        self._refresh_view()
        self._status("Operation restored.", self.colors["secondary"])
        self._speak("Redo completed.")

    def _mode_name(self):
        return "AVL" if self.tree.balanced else "BST"

    # ----------------------------- Animation ----------------------------
    def _trace_frames(self, key, final_message):
        """Frames that show the comparison path from the root towards `key`."""
        trace = self.tree.trace(key)
        frames = []
        for index, current in enumerate(trace):
            if key == current:
                step = f"compare {key} with {current}: equal, match found."
            elif key < current:
                step = f"compare {key} with {current}: {key} < {current}, go LEFT."
            else:
                step = f"compare {key} with {current}: {key} > {current}, go RIGHT."
            frames.append({"marks": {current: self.colors["warning"]},
                           "path": trace[:index + 1],
                           "msg": f"Step {index + 1}/{len(trace)}: {step}"})
        if trace and trace[-1] != key and final_message:
            frames.append({"marks": {trace[-1]: self.colors["warning"]},
                           "path": trace, "msg": final_message})
        return frames

    def _run_animation(self, frames, commit):
        """Play frames one by one, then run `commit` (which applies the result)."""
        if not frames or not self.animate_switch.get():
            commit()
            return
        self.anim_frames = frames
        self.anim_index = 0
        self.pending_commit = commit
        self._animation_tick()

    def _animation_tick(self):
        self.animation_job = None
        if self.anim_index < len(self.anim_frames):
            frame = self.anim_frames[self.anim_index]
            self.anim_index += 1
            self._render_tree(marks=frame.get("marks"), path=frame.get("path"),
                              badges=frame.get("badges"))
            self._status(frame["msg"], self.colors["warning"])
            self.animation_job = self.after(self._delay(), self._animation_tick)
            return
        commit = self.pending_commit
        self.pending_commit = None
        self.anim_frames = []
        if commit:
            commit()

    def stop_animation(self, commit=True):
        """Stop playing. A pending operation is finished instantly (never lost)."""
        if self.animation_job is not None:
            try:
                self.after_cancel(self.animation_job)
            except Exception:
                pass
        self.animation_job = None
        pending = self.pending_commit
        self.pending_commit = None
        self.anim_frames = []
        if pending and commit:
            pending()

    # ------------------------------ Voice -------------------------------
    def toggle_voice(self):
        self.voice_enabled = bool(self.voice_switch.get())
        if not self.voice_enabled:
            self.voice_status.configure(text="Voice OFF", text_color=self.colors["muted"])
            self._status("Voice announcements are off.")
            return
        if not self.voice_available:
            self.voice_switch.deselect()
            self.voice_enabled = False
            self.voice_status.configure(text="Install pyttsx3", text_color=self.colors["danger"])
            self._status("Voice requires pyttsx3. Install it with pip.", self.colors["danger"])
            return
        self._start_voice_worker()
        self.voice_status.configure(text="Voice ON", text_color=self.colors["secondary"])
        self._speak("AlgoVision tree voice assistant is on.")

    def _start_voice_worker(self):
        if self.voice_thread and self.voice_thread.is_alive():
            return
        self.voice_stop.clear()
        self.voice_thread = threading.Thread(target=self._voice_worker, daemon=True)
        self.voice_thread.start()

    def _voice_worker(self):
        engine = None
        try:
            engine = pyttsx3.init()
            engine.setProperty("rate", 175)
            while not self.voice_stop.is_set():
                try:
                    phrase = self.voice_queue.get(timeout=0.25)
                except queue.Empty:
                    continue
                if phrase is None:
                    break
                engine.say(phrase)
                engine.runAndWait()
        except Exception as error:  # report instead of failing silently
            print(f"[TreeVisualizer] Voice error: {error}")
        finally:
            if engine is not None:
                try:
                    engine.stop()
                except Exception:
                    pass

    def _speak(self, phrase):
        if self.voice_enabled and self.voice_available:
            self.voice_queue.put(phrase)

    # --------------------------- Visualization --------------------------
    def _rerender(self):
        self._refresh_view(reset_sequence=False)

    def _refresh_view(self, marks=None, path=None, badges=None, reset_sequence=True):
        self._render_tree(marks=marks, path=path, badges=badges)
        size = self.tree.size()
        height = self.tree.height()
        balanced = self.tree.is_balanced()
        self.stats.configure(
            text=f"● {self._mode_name()} TREE   |   {size}/{self.MAX_NODES} nodes   |   height {height}")
        self.mode_text.configure(
            text="MODE: AVL  (self-balancing)" if self.tree.balanced
            else "MODE: BST  (no rebalancing)",
            text_color=self.colors["secondary"] if self.tree.balanced else self.colors["warning"])
        self.size_value.configure(text=str(size))
        self.height_value.configure(text=str(height))
        self.leaf_value.configure(text=str(self.tree.leaf_count()))
        if size:
            self.range_value.configure(text=f"{self.tree.min_key()} → {self.tree.max_key()}")
        else:
            self.range_value.configure(text="—")
        self.balance_value.configure(
            text="YES" if balanced else "NO",
            text_color=self.colors["secondary"] if balanced else self.colors["danger"])
        if reset_sequence:
            self.sequence_label.configure(
                text="Run a traversal to see the visiting order here." if size else "")

    def _render_tree(self, marks=None, path=None, badges=None):
        """Draw the tree. marks: {key: color}, path: [keys], badges: {key: number}."""
        colors = self.colors
        marks = marks or {}
        badges = badges or {}
        path = path or []
        self.ax.clear()
        self.ax.set_facecolor(colors["surface"])
        self.fig.patch.set_facecolor(colors["surface"])
        self.ax.axis("off")

        nodes, edges = self.tree.layout()
        if not nodes:
            self.ax.set_xlim(0, 1)
            self.ax.set_ylim(0, 1)
            self.ax.text(0.5, 0.56, "The tree is empty", ha="center", va="center",
                         color=colors["text"], fontsize=15, fontweight="bold")
            self.ax.text(0.5, 0.46, "Type a number and press INSERT, or load an example.",
                         ha="center", va="center", color=colors["muted"], fontsize=10)
            self.canvas.draw_idle()
            return

        count = len(nodes)
        levels = self.tree.height()
        if count == 1:
            self.ax.set_xlim(-1, 1)
        else:
            self.ax.set_xlim(-0.8, count - 1 + 0.8)
        self.ax.set_ylim(-(levels - 1) - 0.85, 0.85)

        position = {node["key"]: (node["x"], -node["depth"]) for node in nodes}
        path_edges = set(zip(path, path[1:]))
        for parent, child in edges:
            (x1, y1), (x2, y2) = position[parent], position[child]
            on_path = (parent, child) in path_edges
            self.ax.plot([x1, x2], [y1, y2],
                         color=colors["warning"] if on_path else colors["muted"],
                         alpha=1.0 if on_path else 0.55,
                         linewidth=2.8 if on_path else 1.6,
                         solid_capstyle="round", zorder=1)

        diameter = max(20, min(44, 62 - count * 1.2))
        font_size = max(7, min(11, int(diameter * 0.27)))
        show_bf = bool(self.bf_switch.get())
        xs, ys, faces, rings = [], [], [], []
        for node in nodes:
            key = node["key"]
            if key in marks:
                face = marks[key]
            elif node["leaf"]:
                face = colors["secondary"]
            else:
                face = colors["primary"]
            xs.append(node["x"])
            ys.append(-node["depth"])
            faces.append(face)
            rings.append(colors["warning"] if key in path else face)
        self.ax.scatter(xs, ys, s=diameter ** 2, c=faces, edgecolors=rings,
                        linewidths=2.4, zorder=3)

        for node in nodes:
            key = node["key"]
            x, y = node["x"], -node["depth"]
            label = str(key)
            dark = marks.get(key) == colors["warning"]
            self.ax.text(x, y, label, ha="center", va="center", zorder=4,
                         color="#0B1220" if dark else "#FFFFFF",
                         fontsize=font_size if len(label) <= 3 else max(6, font_size - 2),
                         fontweight="bold")
            if node["depth"] == 0:
                self.ax.annotate("ROOT", (x, y), xytext=(0, diameter * 0.78),
                                 textcoords="offset points", ha="center", va="bottom",
                                 fontsize=7, color=colors["muted"], fontweight="bold")
            if key in badges:
                self.ax.annotate(f"#{badges[key]}", (x, y),
                                 xytext=(diameter * 0.55, diameter * 0.55),
                                 textcoords="offset points", ha="left", va="bottom",
                                 fontsize=8, color=colors["warning"], fontweight="bold")
            if show_bf:
                factor = node["bf"]
                self.ax.annotate(f"{factor:+d}" if factor else "0", (x, y),
                                 xytext=(diameter * 0.55, -diameter * 0.55),
                                 textcoords="offset points", ha="left", va="top",
                                 fontsize=7,
                                 color=colors["danger"] if abs(factor) > 1 else colors["muted"],
                                 fontweight="bold")
        self.canvas.draw_idle()

    # ----------------------------- Lifecycle ----------------------------
    def destroy(self):
        self.stop_animation(commit=False)
        self.voice_stop.set()
        try:
            self.voice_queue.put_nowait(None)
        except Exception:
            pass
        super().destroy()


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    root = ctk.CTk()
    root.title("AlgoVision — Tree Lab")
    root.geometry("1500x920")
    app = TreeVisualizer(root)
    app.pack(fill="both", expand=True, padx=8, pady=8)
    root.mainloop()
