"""AlgoVision - Sorting Visualizer module ("Sorting Observatory").

Interactive sorting lab built with customtkinter and matplotlib.

What makes it different
-----------------------
* TIME TRAVEL: a sort is recorded once and can then be played, paused,
  stepped forward / backward and scrubbed with a timeline slider, like a
  video. Counters, the pseudocode line and the picture always match the step.
* FOUR VIEW STYLES for the same data: classic bars, rainbow spectrum bars,
  a radial "sunburst" disc and a dot plot with a ghost target staircase.
  Optional neon glow around the elements being touched, and a "sorted tray"
  that fills up while the array becomes sorted.
* RACE MODE: eight algorithms sort the SAME array side by side in a grid,
  the first to finish gets rank #1, and a result table is produced.
* 11 algorithms: Bubble, Cocktail Shaker, Selection, Insertion, Shell, Comb,
  Merge, Quick, Heap, Counting and Radix (LSD).
* 7 input patterns (random, nearly sorted, reversed, few unique, sorted,
  pipe organ, sawtooth) or your own values, size slider, undo / redo.
* Live pseudocode with the executing line highlighted, complexity card
  (best / average / worst / space / stability), step description.
* Optional sonification (each comparison plays a tone, Windows only) and
  voice announcements (pyttsx3).

A "step" is one visible operation: a comparison, a swap, a write or a read.

NOTE: the drawing methods are called `_render_*` on purpose. Never rename
them to `_draw` because customtkinter's CTkFrame already uses `_draw`
internally and would crash.
"""

import colorsys
import math
import queue
import random
import threading
from tkinter import messagebox

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.colors import to_rgba
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle, Wedge

try:
    import pyttsx3
except Exception:  # pyttsx3 is optional
    pyttsx3 = None

try:
    import winsound  # only available on Windows
except Exception:
    winsound = None


DEFAULT_COLORS = {
    "surface": "#111C2E", "surface_alt": "#18263B",
    "primary": "#5B8DEF", "secondary": "#22C7A9",
    "accent": "#8B7CF6",
    "text": "#F3F6FC", "muted": "#9AA9BD",
    "border": "#26364D", "danger": "#F06B78",
    "warning": "#F4B860",
}


# =========================================================================
#                      RECORDING ENGINE (no GUI at all)
# =========================================================================
class Recorder:
    """Runs a sorting algorithm on a private copy and records every step.

    A step is [kind, a, b, line, pre_meta, post_meta]
      kind  : "cmp" (compare positions a and b; b = -1 means "against a held
              value"), "swap" (positions a, b), "set" (write value b at
              position a), "read" (look at position a), "end"
      line  : index of the pseudocode line that produced the step
      meta  : bookkeeping that is applied before / after the step:
              ("done", i) final position, ("pivot", i|None), ("range", lo, hi),
              ("note", text), ("alldone",)
    """

    def __init__(self, data):
        self.a = list(data)
        self.steps = []
        self._pre = []

    def _push(self, kind, a, b, line):
        self.steps.append([kind, a, b, line, self._pre, []])
        self._pre = []

    def less(self, i, j, line=None):
        self._push("cmp", i, j, line)
        return self.a[i] < self.a[j]

    def compare_positions(self, i, j, line=None):
        self._push("cmp", i, j, line)

    def swap(self, i, j, line=None):
        self.a[i], self.a[j] = self.a[j], self.a[i]
        self._push("swap", i, j, line)

    def put(self, i, value, line=None):
        self.a[i] = value
        self._push("set", i, value, line)

    def read(self, i, line=None):
        self._push("read", i, -1, line)

    def pivot(self, i):
        self._pre.append(("pivot", i))

    def region(self, lo, hi):
        self._pre.append(("range", lo, hi))

    def note(self, text):
        self._pre.append(("note", text))

    def done(self, i):
        if self.steps:
            self.steps[-1][5].append(("done", i))
        else:
            self._pre.append(("done", i))

    def finish(self, line=None):
        self._pre.append(("alldone",))
        self._push("end", 0, 0, line)
        return self.steps


class SortState:
    """The complete picture of the array at one moment of the sort."""

    __slots__ = ("arr", "done", "pivot", "lo", "hi", "cmp", "swap", "write",
                 "hot", "kind", "line", "note", "finished")

    def __init__(self, arr):
        self.arr = list(arr)
        self.done = set()
        self.pivot = None
        self.lo = None
        self.hi = None
        self.cmp = self.swap = self.write = 0
        self.hot = ()
        self.kind = None
        self.line = None
        self.note = ""
        self.finished = False

    def copy(self):
        other = SortState(self.arr)
        other.done = set(self.done)
        other.pivot, other.lo, other.hi = self.pivot, self.lo, self.hi
        other.cmp, other.swap, other.write = self.cmp, self.swap, self.write
        other.hot, other.kind, other.line = self.hot, self.kind, self.line
        other.note, other.finished = self.note, self.finished
        return other

    def _meta(self, item):
        tag = item[0]
        if tag == "done":
            self.done.add(item[1])
        elif tag == "pivot":
            self.pivot = item[1]
        elif tag == "range":
            self.lo, self.hi = item[1], item[2]
        elif tag == "note":
            self.note = item[1]
        elif tag == "alldone":
            self.done = set(range(len(self.arr)))
            self.pivot = None
            self.lo = self.hi = None
            self.finished = True

    def apply(self, step):
        kind, a, b, line, pre, post = step
        for item in pre:
            self._meta(item)
        if kind == "cmp":
            self.cmp += 1
            self.hot = (a, b) if b >= 0 else (a,)
        elif kind == "swap":
            self.arr[a], self.arr[b] = self.arr[b], self.arr[a]
            self.swap += 1
            self.hot = (a, b)
        elif kind == "set":
            self.arr[a] = b
            self.write += 1
            self.hot = (a,)
        elif kind == "read":
            self.hot = (a,)
        else:
            self.hot = ()
        self.kind = kind
        if line is not None:
            self.line = line
        for item in post:
            self._meta(item)

    @property
    def ops(self):
        return self.cmp + self.swap + self.write


class Timeline:
    """A recorded sort that can be rewound / scrubbed to any step."""

    CHECK = 64

    def __init__(self, name, data, steps):
        self.name = name
        self.initial = list(data)
        self.steps = steps
        self.total = len(steps)
        state = SortState(data)
        self.checkpoints = [state.copy()]
        for number, step in enumerate(steps, 1):
            state.apply(step)
            if number % self.CHECK == 0:
                self.checkpoints.append(state.copy())
        self.final = state

    def state_at(self, k):
        k = max(0, min(int(k), self.total))
        base = (k // self.CHECK)
        state = self.checkpoints[base].copy()
        for step in self.steps[base * self.CHECK:k]:
            state.apply(step)
        return state


# ----------------------------- algorithms --------------------------------
def bubble_sort(r):
    n = len(r.a)
    for i in range(n - 1):
        swapped = False
        for j in range(n - 1 - i):
            if r.less(j + 1, j, 2):
                r.swap(j, j + 1, 3)
                swapped = True
        r.done(n - 1 - i)
        if not swapped:
            break


def cocktail_sort(r):
    low, high = 0, len(r.a) - 1
    while low < high:
        swapped = False
        for j in range(low, high):
            if r.less(j + 1, j, 2):
                r.swap(j, j + 1, 3)
                swapped = True
        r.done(high)
        high -= 1
        if not swapped:
            break
        swapped = False
        for j in range(high, low, -1):
            if r.less(j, j - 1, 5):
                r.swap(j, j - 1, 6)
                swapped = True
        r.done(low)
        low += 1
        if not swapped:
            break


def selection_sort(r):
    n = len(r.a)
    for i in range(n - 1):
        smallest = i
        r.pivot(smallest)
        for j in range(i + 1, n):
            if r.less(j, smallest, 3):
                smallest = j
                r.pivot(smallest)
        if smallest != i:
            r.swap(i, smallest, 4)
        r.done(i)
    r.pivot(None)


def insertion_sort(r):
    for i in range(1, len(r.a)):
        j = i
        while j > 0 and r.less(j, j - 1, 3):
            r.swap(j, j - 1, 4)
            j -= 1


def shell_sort(r):
    n = len(r.a)
    gap = n // 2
    while gap > 0:
        r.note(f"Shell sort: gap = {gap}. Elements {gap} places apart are insertion-sorted.")
        for i in range(gap, n):
            j = i
            while j >= gap and r.less(j, j - gap, 4):
                r.swap(j, j - gap, 5)
                j -= gap
        gap //= 2


def comb_sort(r):
    n = len(r.a)
    gap, swapped = n, True
    while gap > 1 or swapped:
        gap = max(1, int(gap / 1.3))
        r.note(f"Comb sort: gap = {gap}.")
        swapped = False
        for i in range(n - gap):
            if r.less(i + gap, i, 3):
                r.swap(i, i + gap, 4)
                swapped = True


def merge_sort(r):
    def merge(low, mid, high):
        r.region(low, high)
        aux = r.a[low:high + 1]
        i, j, k = low, mid + 1, low
        while i <= mid and j <= high:
            r.compare_positions(i, j, 6)
            if aux[i - low] <= aux[j - low]:
                r.put(k, aux[i - low], 7)
                i += 1
            else:
                r.put(k, aux[j - low], 7)
                j += 1
            k += 1
        while i <= mid:
            r.put(k, aux[i - low], 8)
            i += 1
            k += 1
        while j <= high:
            r.put(k, aux[j - low], 8)
            j += 1
            k += 1

    def sort(low, high):
        if low >= high:
            return
        mid = (low + high) // 2
        sort(low, mid)
        sort(mid + 1, high)
        merge(low, mid, high)

    sort(0, len(r.a) - 1)


def quick_sort(r):
    def sort(low, high):
        if low > high:
            return
        if low == high:
            r.done(low)
            return
        r.region(low, high)
        r.pivot(high)
        i = low
        for j in range(low, high):
            if r.less(j, high, 4):
                if i != j:
                    r.swap(i, j, 5)
                i += 1
        if i != high:
            r.swap(i, high, 6)
        r.done(i)
        r.pivot(None)
        sort(low, i - 1)
        sort(i + 1, high)

    sort(0, len(r.a) - 1)


def heap_sort(r):
    n = len(r.a)

    def sift(root, end):
        while True:
            child = 2 * root + 1
            if child >= end:
                break
            if child + 1 < end and r.less(child, child + 1, 3):
                child += 1
            if r.less(root, child, 4):
                r.swap(root, child, 5)
                root = child
            else:
                break

    r.note("Heap sort: first build a max-heap so the largest value sits at index 0.")
    for start in range(n // 2 - 1, -1, -1):
        sift(start, n)
    r.note("Heap sort: move the largest value to the end, shrink the heap, repeat.")
    for end in range(n - 1, 0, -1):
        r.swap(0, end, 7)
        r.done(end)
        sift(0, end)


def counting_sort(r):
    data = r.a
    low, high = min(data), max(data)
    counts = [0] * (high - low + 1)
    r.note("Counting sort: count how many times every value appears (no comparisons!).")
    for index, value in enumerate(list(data)):
        r.read(index, 1)
        counts[value - low] += 1
    r.note("Counting sort: write every value back as many times as it was counted.")
    position = 0
    for offset, amount in enumerate(counts):
        for _ in range(amount):
            r.put(position, offset + low, 4)
            r.done(position)
            position += 1


def radix_sort(r):
    data = r.a
    biggest = max(data)
    exp = 1
    while biggest // exp > 0:
        r.note(f"Radix sort: sort by the digit worth {exp} (stable bucket pass).")
        for index in range(len(data)):
            r.read(index, 1)
        buckets = [[] for _ in range(10)]
        for value in data:
            buckets[(value // exp) % 10].append(value)
        ordered = [value for bucket in buckets for value in bucket]
        for index, value in enumerate(ordered):
            r.put(index, value, 4)
        exp *= 10


ALGORITHMS = {
    "Bubble Sort": bubble_sort,
    "Cocktail Shaker Sort": cocktail_sort,
    "Selection Sort": selection_sort,
    "Insertion Sort": insertion_sort,
    "Shell Sort": shell_sort,
    "Comb Sort": comb_sort,
    "Merge Sort": merge_sort,
    "Quick Sort": quick_sort,
    "Heap Sort": heap_sort,
    "Counting Sort": counting_sort,
    "Radix Sort (LSD)": radix_sort,
}

RACE_SET = ("Bubble Sort", "Insertion Sort", "Selection Sort", "Shell Sort",
            "Comb Sort", "Merge Sort", "Quick Sort", "Heap Sort")

# best, average, worst, space, stable, idea
INFO = {
    "Bubble Sort": ("O(n)", "O(n²)", "O(n²)", "O(1)", "Stable",
                    "Swaps neighbours again and again; big values bubble to the right."),
    "Cocktail Shaker Sort": ("O(n)", "O(n²)", "O(n²)", "O(1)", "Stable",
                             "Bubble sort that sweeps forwards and backwards."),
    "Selection Sort": ("O(n²)", "O(n²)", "O(n²)", "O(1)", "Not stable",
                       "Finds the smallest value and places it at the front, one by one."),
    "Insertion Sort": ("O(n)", "O(n²)", "O(n²)", "O(1)", "Stable",
                       "Grows a sorted prefix, like sorting playing cards in your hand."),
    "Shell Sort": ("O(n log n)", "≈ O(n^1.5)", "O(n²)", "O(1)", "Not stable",
                   "Insertion sort on elements that are far apart, then closer and closer."),
    "Comb Sort": ("O(n log n)", "≈ O(n²/2^p)", "O(n²)", "O(1)", "Not stable",
                  "Bubble sort with a big, shrinking gap that kills the 'turtles'."),
    "Merge Sort": ("O(n log n)", "O(n log n)", "O(n log n)", "O(n)", "Stable",
                   "Splits in half, sorts each half, merges the sorted halves."),
    "Quick Sort": ("O(n log n)", "O(n log n)", "O(n²)", "O(log n)", "Not stable",
                   "Picks a pivot, puts smaller values left and bigger right, recurses."),
    "Heap Sort": ("O(n log n)", "O(n log n)", "O(n log n)", "O(1)", "Not stable",
                  "Builds a max-heap and repeatedly moves the maximum to the end."),
    "Counting Sort": ("O(n + k)", "O(n + k)", "O(n + k)", "O(k)", "Stable",
                      "No comparisons: counts every value, then rewrites the array."),
    "Radix Sort (LSD)": ("O(d·(n + b))", "O(d·(n + b))", "O(d·(n + b))", "O(n + b)", "Stable",
                         "Sorts digit by digit (1s, 10s, 100s ...) with stable buckets."),
}

PSEUDOCODE = {
    "Bubble Sort": [
        "repeat until a pass makes no swap:",
        "    for j from 0 to n - i - 2:",
        "        if data[j + 1] < data[j]:",
        "            swap(data[j], data[j + 1])",
        "    the last element of the pass is in place",
    ],
    "Cocktail Shaker Sort": [
        "while low < high:",
        "    forward pass: push the largest to the right",
        "        if data[j + 1] < data[j]:",
        "            swap(data[j], data[j + 1])",
        "    backward pass: push the smallest to the left",
        "        if data[j] < data[j - 1]:",
        "            swap(data[j], data[j - 1])",
        "    shrink the range from both sides",
    ],
    "Selection Sort": [
        "for i from 0 to n - 2:",
        "    smallest = i",
        "    for j from i + 1 to n - 1:",
        "        if data[j] < data[smallest]: smallest = j",
        "    swap(data[i], data[smallest])",
    ],
    "Insertion Sort": [
        "for i from 1 to n - 1:",
        "    j = i",
        "    while j > 0 and data[j] < data[j - 1]:",
        "        (compare with the left neighbour)",
        "        swap(data[j], data[j - 1]);  j = j - 1",
    ],
    "Shell Sort": [
        "gap = n // 2",
        "while gap > 0:",
        "    for i from gap to n - 1:",
        "        j = i",
        "        while j >= gap and data[j] < data[j - gap]:",
        "            swap(data[j], data[j - gap]);  j -= gap",
        "    gap = gap // 2",
    ],
    "Comb Sort": [
        "gap = n;  shrink = 1.3",
        "while gap > 1 or a swap happened:",
        "    gap = max(1, int(gap / shrink))",
        "    for i from 0 to n - gap - 1:  (compare i and i + gap)",
        "        if data[i + gap] < data[i]: swap them",
    ],
    "Merge Sort": [
        "mergeSort(lo, hi):",
        "    if lo >= hi: return",
        "    mid = (lo + hi) // 2",
        "    mergeSort(lo, mid);  mergeSort(mid + 1, hi)",
        "    copy data[lo..hi] into aux",
        "    while both halves still have items:",
        "        compare the two front items",
        "        write the smaller one back into data",
        "    copy the leftover items back",
    ],
    "Quick Sort": [
        "quickSort(lo, hi):",
        "    if lo >= hi: return",
        "    pivot = data[hi];  i = lo",
        "    for j from lo to hi - 1:",
        "        if data[j] < pivot:",
        "            swap(data[i], data[j]);  i += 1",
        "    swap(data[i], data[hi])   # pivot in its final place",
        "    quickSort(lo, i - 1);  quickSort(i + 1, hi)",
    ],
    "Heap Sort": [
        "build a max-heap: siftDown every parent",
        "siftDown(root, end):",
        "    child = 2 * root + 1",
        "    if data[child] < data[child + 1]: child += 1",
        "    if data[root] < data[child]:",
        "        swap(data[root], data[child]);  root = child",
        "for end from n - 1 down to 1:",
        "    swap(data[0], data[end]);  siftDown(0, end)",
    ],
    "Counting Sort": [
        "find min and max;  counts = [0] * (max - min + 1)",
        "for each x in data:  counts[x - min] += 1",
        "position = 0",
        "for each value v from min to max:",
        "    write v into data, counts[v] times",
    ],
    "Radix Sort (LSD)": [
        "for each digit position (1s, 10s, 100s ...):",
        "    read every number, drop it into one of 10 buckets",
        "    (bucket = that digit of the number)",
        "    collect the buckets in order (stable)",
        "    write the numbers back into data",
    ],
}


def build_timeline(name, data):
    recorder = Recorder(data)
    ALGORITHMS[name](recorder)
    return Timeline(name, data, recorder.finish(len(PSEUDOCODE[name]) - 1))


def is_sorted(values):
    return all(values[i] <= values[i + 1] for i in range(len(values) - 1))


def make_pattern(pattern, size):
    """Generate a test array of the given size (values stay in 1..size)."""
    base = list(range(1, size + 1))
    if pattern == "Random":
        random.shuffle(base)
        return base
    if pattern == "Nearly Sorted":
        for _ in range(max(2, size // 8)):
            i, j = random.sample(range(size), 2)
            base[i], base[j] = base[j], base[i]
        return base
    if pattern == "Reversed":
        return base[::-1]
    if pattern == "Few Unique":
        levels = sorted({max(1, round(size * f)) for f in (0.2, 0.4, 0.6, 0.8, 1.0)})
        return [random.choice(levels) for _ in range(size)]
    if pattern == "Sorted":
        return base
    if pattern == "Pipe Organ":
        return [1 + 2 * min(i, size - 1 - i) for i in range(size)]
    if pattern == "Sawtooth":
        period = max(2, size // 4)
        return [1 + (i % period) * max(1, size // period) for i in range(size)]
    raise ValueError(pattern)


# =========================================================================
#                                  GUI
# =========================================================================
class SortVisualizer(ctk.CTkFrame):
    """Professional Sorting module for AlgoVision."""

    MAX_SIZE = 96            # <-- yahan array ki max length badlo
    MIN_SIZE = 8
    DEFAULT_SIZE = 32
    VALUE_LIMIT = 999
    MAX_HISTORY = 50
    MAX_LOG = 40
    PATTERNS = ("Random", "Nearly Sorted", "Reversed", "Few Unique", "Pipe Organ", "Sawtooth")
    VIEWS = ("Classic Bars", "Rainbow Bars", "Radial Sunburst", "Dot Plot")
    # speed level -> (delay in ms, tick budget or None for one step per tick)
    SPEEDS = {1: (260, None), 2: (140, None), 3: (80, None), 4: (45, None),
              5: (30, 900), 6: (25, 500), 7: (20, 300), 8: (20, 160),
              9: (20, 80), 10: (20, 40)}

    def __init__(self, parent, colors=None, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        # Merge with defaults so a partial theme dict can never raise KeyError.
        self.colors = {**DEFAULT_COLORS, **(colors or {})}
        self.data = make_pattern("Random", self.DEFAULT_SIZE)
        self.last_pattern = "Random"
        self.history, self.redo_history, self.log = [], [], []
        self.timeline = None
        self.race = None
        self.step = 0
        self.playing = False
        self.play_job = None
        self.layout_kind = None
        self.axes = []
        self.view_mode = "Rainbow Bars"
        self.voice_available = pyttsx3 is not None
        self.voice_enabled = False
        self.voice_queue = queue.Queue()
        self.voice_thread = None
        self.voice_stop = threading.Event()
        self.sound_enabled = False
        self.sound_queue = queue.Queue(maxsize=2)
        self.sound_thread = None
        self.sound_stop = threading.Event()
        self._build_ui()
        self._on_algorithm_change("Quick Sort")
        self._show_idle()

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
        ctk.CTkLabel(left, text="ALGOVISION  /  ALGORITHMS",
                     font=("Inter", 10, "bold"),
                     text_color=self.colors["secondary"]).pack(anchor="w")
        ctk.CTkLabel(left, text="Sorting Observatory",
                     font=("Inter", 25, "bold"),
                     text_color=self.colors["text"]).pack(anchor="w", pady=(3, 2))
        ctk.CTkLabel(left, text="11 algorithms  •  Time-travel timeline  •  Race mode  •  4 view styles  •  Sound",
                     font=("Inter", 11),
                     text_color=self.colors["muted"]).pack(anchor="w")
        ctk.CTkLabel(header, text=f"MAX SIZE  {self.MAX_SIZE}",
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
        self._small_button(toolbar, "Reset", self.reset_view,
                           self.colors["secondary"]).grid(row=0, column=3, padx=3)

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
        ctk.CTkLabel(top, text="Live Sorting Visualization",
                     font=("Inter", 16, "bold"),
                     text_color=self.colors["text"]).grid(row=0, column=0, sticky="w")
        self.mode_text = ctk.CTkLabel(top, text="", font=("Inter", 10, "bold"),
                                      text_color=self.colors["secondary"])
        self.mode_text.grid(row=0, column=1, sticky="e")

        self.fig = Figure(figsize=(8.6, 5.2), dpi=100)
        self.fig.patch.set_facecolor(self.colors["surface"])
        self.canvas = FigureCanvasTkAgg(self.fig, master=panel)
        canvas_widget = self.canvas.get_tk_widget()
        # Match the Tk widget background to the theme (default is white).
        canvas_widget.configure(bg=self.colors["surface"], highlightthickness=0)
        canvas_widget.grid(row=1, column=0, sticky="nsew", padx=10, pady=5)

        self.sequence_label = ctk.CTkLabel(
            panel, text="", font=("Consolas", 11, "bold"),
            text_color=self.colors["warning"], wraplength=640, justify="left")
        self.sequence_label.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 2))

        transport = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=12)
        transport.grid(row=3, column=0, sticky="ew", padx=14, pady=(4, 4))
        transport.grid_columnconfigure(5, weight=1)
        for column, (text, command) in enumerate((
                ("⏮", self.jump_start), ("◀", self.step_back),
                ("▶ Play", self.toggle_play), ("▶|", self.step_forward),
                ("⏭", self.jump_end))):
            button = ctk.CTkButton(
                transport, text=text, command=command, height=32,
                width=76 if column == 2 else 44, corner_radius=8,
                font=("Inter", 11, "bold"),
                fg_color=self.colors["primary"] if column == 2 else self.colors["surface"],
                hover_color=self.colors["accent"], text_color="#FFFFFF")
            button.grid(row=0, column=column, padx=(8 if column == 0 else 3, 3), pady=8)
            if column == 2:
                self.play_button = button
        self.scrub = ctk.CTkSlider(
            transport, from_=0, to=1, command=self._on_scrub,
            progress_color=self.colors["secondary"],
            button_color=self.colors["secondary"],
            button_hover_color=self.colors["primary"])
        self.scrub.set(0)
        self.scrub.grid(row=0, column=5, sticky="ew", padx=(8, 12), pady=8)

        footer = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=12)
        footer.grid(row=4, column=0, sticky="ew", padx=14, pady=(4, 14))
        for i in range(5):
            footer.grid_columnconfigure(i, weight=1)
        self.step_value = self._metric(footer, "STEP", "0 / 0", 0)
        self.cmp_value = self._metric(footer, "COMPARISONS", "0", 1)
        self.swap_value = self._metric(footer, "SWAPS", "0", 2)
        self.write_value = self._metric(footer, "WRITES", "0", 3)
        self.state_value = self._metric(footer, "STATE", "READY", 4)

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
        place(ctk.CTkLabel(panel, text="Build an array, choose a sort, watch it, rewind it, race it",
                           anchor="w", font=("Inter", 10), text_color=self.colors["muted"]),
              padx=(17, 14), pady=(0, 8))

        self._section(panel, "1. ARRAY", place)
        self.size_label = ctk.CTkLabel(panel, text=f"Size: {len(self.data)}", anchor="w",
                                       font=("Inter", 11, "bold"), text_color=self.colors["text"])
        place(self.size_label, padx=(17, 14), pady=(4, 0))
        self.size_slider = ctk.CTkSlider(
            panel, from_=self.MIN_SIZE, to=self.MAX_SIZE,
            number_of_steps=self.MAX_SIZE - self.MIN_SIZE, command=self._on_size,
            progress_color=self.colors["secondary"],
            button_color=self.colors["secondary"],
            button_hover_color=self.colors["primary"])
        self.size_slider.set(len(self.data))
        place(self.size_slider, pady=(2, 4))
        patterns = ctk.CTkFrame(panel, fg_color="transparent")
        place(patterns)
        patterns.grid_columnconfigure((0, 1), weight=1)
        self._grid_buttons(patterns, [
            (name, (lambda n=name: self.generate(n)),
             self.colors["primary"] if name == "Random" else None)
            for name in self.PATTERNS])
        self.custom_entry = ctk.CTkEntry(
            panel, placeholder_text="Own values:  9, 3, 7, 1  (1 to 999)",
            height=38, border_color=self.colors["border"])
        place(self.custom_entry, pady=(8, 3))
        self.custom_entry.bind("<Return>", lambda _event: self.set_custom())
        place(self._button(panel, "Use My Values", self.set_custom, self.colors["accent"]))

        self._section(panel, "2. ALGORITHM", place)
        self.algo_menu = ctk.CTkOptionMenu(
            panel, values=list(ALGORITHMS), command=self._on_algorithm_change,
            height=34, font=("Inter", 11, "bold"),
            fg_color=self.colors["surface_alt"],
            button_color=self.colors["primary"],
            button_hover_color=self.colors["accent"],
            dropdown_fg_color=self.colors["surface_alt"],
            dropdown_text_color=self.colors["text"],
            text_color=self.colors["text"])
        self.algo_menu.set("Quick Sort")
        place(self.algo_menu, pady=(4, 3))
        self.algo_info = ctk.CTkLabel(
            panel, text="", anchor="w", justify="left", wraplength=300,
            font=("Inter", 10), text_color=self.colors["muted"])
        place(self.algo_info, padx=(17, 14), pady=(2, 4))
        runs = ctk.CTkFrame(panel, fg_color="transparent")
        place(runs)
        runs.grid_columnconfigure((0, 1), weight=1)
        self._grid_buttons(runs, [
            ("▶ SORT", self.start_sort, self.colors["primary"]),
            ("⚔ RACE 8", self.start_race, self.colors["accent"]),
        ])

        self._section(panel, "3. LOOK & SOUND", place)
        look = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=11)
        place(look)
        look.grid_columnconfigure(0, weight=1)
        self.view_menu = ctk.CTkOptionMenu(
            look, values=list(self.VIEWS), command=self._on_view_change,
            height=32, font=("Inter", 11, "bold"),
            fg_color=self.colors["surface"],
            button_color=self.colors["primary"],
            button_hover_color=self.colors["accent"],
            dropdown_fg_color=self.colors["surface_alt"],
            dropdown_text_color=self.colors["text"],
            text_color=self.colors["text"])
        self.view_menu.set(self.view_mode)
        self.view_menu.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 4))
        self.glow_switch = ctk.CTkSwitch(
            look, text="Neon glow on active elements", font=("Inter", 10),
            progress_color=self.colors["secondary"], command=self._rerender)
        self.glow_switch.select()
        self.glow_switch.grid(row=1, column=0, sticky="w", padx=12, pady=3)
        self.values_switch = ctk.CTkSwitch(
            look, text="Show numbers on bars (small arrays)", font=("Inter", 10),
            progress_color=self.colors["secondary"], command=self._rerender)
        self.values_switch.select()
        self.values_switch.grid(row=2, column=0, sticky="w", padx=12, pady=3)
        self.sound_switch = ctk.CTkSwitch(
            look, text="Sound: every comparison plays a tone", font=("Inter", 10),
            progress_color=self.colors["secondary"], command=self.toggle_sound)
        self.sound_switch.grid(row=3, column=0, sticky="w", padx=12, pady=(3, 4))
        self.speed_label = ctk.CTkLabel(look, text="Speed: level 5", anchor="w",
                                        font=("Inter", 10, "bold"),
                                        text_color=self.colors["muted"])
        self.speed_label.grid(row=4, column=0, sticky="w", padx=12, pady=(4, 0))
        self.speed_slider = ctk.CTkSlider(
            look, from_=1, to=10, number_of_steps=9, command=self._on_speed,
            progress_color=self.colors["secondary"],
            button_color=self.colors["secondary"],
            button_hover_color=self.colors["primary"])
        self.speed_slider.set(5)
        self.speed_slider.grid(row=5, column=0, sticky="ew", padx=12, pady=(2, 10))

        self._section(panel, "PSEUDOCODE  (live line highlight)", place)
        self.code_box = ctk.CTkTextbox(panel, height=175, corner_radius=10, wrap="none",
                                       fg_color=self.colors["surface_alt"],
                                       text_color=self.colors["text"],
                                       font=("Consolas", 11))
        place(self.code_box, pady=(3, 6))
        self.code_box.configure(state="disabled")
        try:
            self.code_box.tag_config("hl", background=self.colors["warning"],
                                     foreground="#0B1220")
        except Exception:
            pass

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
            panel, text="Ready. Pick an algorithm and press SORT.", anchor="w",
            font=("Inter", 10), text_color=self.colors["muted"],
            wraplength=300, justify="left")
        place(self.status, padx=(17, 14), pady=(4, 6))

        self._section(panel, "RACE RESULTS", place)
        self.result_box = ctk.CTkTextbox(panel, height=200, corner_radius=10, wrap="none",
                                         fg_color=self.colors["surface_alt"],
                                         text_color=self.colors["text"],
                                         font=("Consolas", 10))
        place(self.result_box, pady=(3, 6))
        self._set_text(self.result_box, "Press RACE 8: eight algorithms sort the\n"
                                        "same array side by side. The result\n"
                                        "table appears here.")

        info = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=11)
        place(info, pady=(3, 7))
        ctk.CTkLabel(info, text="COMPLEXITY REFERENCE (average case)", font=("Inter", 9, "bold"),
                     text_color=self.colors["secondary"]).pack(anchor="w", padx=12, pady=(8, 3))
        table = "\n".join(f"{name[:21].ljust(21)} {values[1]}" for name, values in INFO.items())
        ctk.CTkLabel(info, text=table, font=("Consolas", 9), text_color=self.colors["muted"],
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

    @staticmethod
    def _set_text(box, text):
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("end", text)
        box.configure(state="disabled")

    # ----------------------------- helpers ------------------------------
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

    def _snapshot(self):
        self.history.append(tuple(self.data))
        if len(self.history) > self.MAX_HISTORY:
            self.history.pop(0)
        self.redo_history.clear()

    def _on_algorithm_change(self, name):
        best, average, worst, space, stable, idea = INFO[name]
        self.algo_info.configure(
            text=f"{idea}\nBest {best}  •  Avg {average}  •  Worst {worst}\n"
                 f"Space {space}  •  {stable}")
        self._set_code(name)

    def _set_code(self, name, line=None):
        lines = PSEUDOCODE[name]
        self.code_box.configure(state="normal")
        self.code_box.delete("1.0", "end")
        self.code_box.insert("end", "\n".join(lines))
        if line is not None and 0 <= line < len(lines):
            try:
                self.code_box.tag_add("hl", f"{line + 1}.0", f"{line + 1}.end")
            except Exception:
                pass
        self.code_box.configure(state="disabled")

    def _on_view_change(self, value):
        self.view_mode = value
        self._rerender()

    def _on_speed(self, value):
        self.speed_label.configure(text=f"Speed: level {int(round(value))}")

    def _speed_level(self):
        return int(round(self.speed_slider.get()))

    # ------------------------------ array -------------------------------
    def _discard_timeline(self):
        self._pause()
        self.timeline = None
        self.race = None
        self.step = 0

    def _apply_array(self, values, message=None, color=None):
        self._discard_timeline()
        self.data = list(values)
        self.size_slider.set(min(max(len(values), self.MIN_SIZE), self.MAX_SIZE))
        self.size_label.configure(text=f"Size: {len(values)}")
        self._show_idle()
        if message:
            self._status(message, color or self.colors["secondary"])

    def _on_size(self, value):
        size = int(round(value))
        self.size_label.configure(text=f"Size: {size}")
        if size != len(self.data) or self.last_pattern == "Custom":
            pattern = self.last_pattern if self.last_pattern != "Custom" else "Random"
            self.last_pattern = pattern
            self._apply_array(make_pattern(pattern, size))

    def generate(self, pattern):
        self._snapshot()
        size = int(round(self.size_slider.get()))
        self.last_pattern = pattern
        self._apply_array(make_pattern(pattern, size),
                          f"{pattern} array with {size} values created.")
        self._log(f"ARRAY {pattern} ({size})")
        self._speak(f"{pattern} array created.")

    def set_custom(self):
        raw = self.custom_entry.get().strip().replace(",", " ")
        if not raw:
            self._status("Type some values first, for example: 9, 3, 7, 1", self.colors["danger"])
            return
        values = []
        for part in raw.split():
            try:
                value = int(part)
            except ValueError:
                value = -1
            if not 1 <= value <= self.VALUE_LIMIT:
                self._status(f"'{part}' is not allowed. Use whole numbers from 1 to {self.VALUE_LIMIT}.",
                             self.colors["danger"])
                return
            values.append(value)
        if not self.MIN_SIZE // 2 <= len(values) <= self.MAX_SIZE:
            self._status(f"Use between {self.MIN_SIZE // 2} and {self.MAX_SIZE} values.",
                         self.colors["danger"])
            return
        self._snapshot()
        self.last_pattern = "Custom"
        self.custom_entry.delete(0, "end")
        self._apply_array(values, f"Your array with {len(values)} values is ready.")
        self._log(f"ARRAY custom ({len(values)})")

    def undo(self):
        if not self.history:
            self._status("There is no operation to undo.", self.colors["warning"])
            return
        self.redo_history.append(tuple(self.data))
        self._apply_array(self.history.pop(), "Previous array restored.")

    def redo(self):
        if not self.redo_history:
            self._status("There is no operation to redo.", self.colors["warning"])
            return
        self.history.append(tuple(self.data))
        self._apply_array(self.redo_history.pop(), "Array restored.")

    def reset_view(self):
        """Go back to the untouched array (step 0) and to the single view."""
        self._discard_timeline()
        self._show_idle()
        self._status("Back to the unsorted array.")

    # ------------------------------ running -----------------------------
    def start_sort(self):
        self._pause()
        name = self.algo_menu.get()
        if len(self.data) < 2:
            self._status("Add at least two values first.", self.colors["warning"])
            return
        self.timeline = build_timeline(name, self.data)
        self.race = None
        self.step = 0
        self._configure_scrub(self.timeline.total)
        self._log(f"SORT {name} on {len(self.data)} values: {self.timeline.total} steps")
        self._show_step()
        self._status(f"{name}: {self.timeline.total} steps recorded. Playing — you can pause, "
                     "step, or drag the timeline.", self.colors["secondary"])
        self._speak(f"Starting {name}.")
        self._play()

    def start_race(self):
        self._pause()
        if len(self.data) < 2:
            self._status("Add at least two values first.", self.colors["warning"])
            return
        timelines = {name: build_timeline(name, self.data) for name in RACE_SET}
        order = sorted(RACE_SET, key=lambda n: (timelines[n].total, n))
        ranks = {}
        for position, name in enumerate(order):
            if position and timelines[name].total == timelines[order[position - 1]].total:
                ranks[name] = ranks[order[position - 1]]
            else:
                ranks[name] = position + 1
        total = max(tl.total for tl in timelines.values())
        self.race = {"timelines": timelines, "ranks": ranks, "total": total, "order": order}
        self.timeline = None
        self.step = 0
        self._configure_scrub(total)
        self._set_text(self.result_box, "Race running …")
        self._log(f"RACE of {len(RACE_SET)} algorithms on {len(self.data)} values")
        self._show_step()
        self._status("RACE started: every algorithm sorts the same array. Fewer steps = faster.",
                     self.colors["secondary"])
        self._speak("The race has started.")
        self._play()

    def _configure_scrub(self, total):
        self.scrub.configure(to=max(total, 1), state="normal")
        self.scrub.set(0)

    def _total(self):
        if self.race:
            return self.race["total"]
        return self.timeline.total if self.timeline else 0

    # ---------------------------- transport -----------------------------
    def _play(self):
        if self._total() == 0:
            return
        if self.step >= self._total():
            self.step = 0
        self.playing = True
        self.play_button.configure(text="⏸ Pause")
        self.state_value.configure(text="PLAYING", text_color=self.colors["warning"])
        self._schedule_tick(1)

    def _pause(self):
        self.playing = False
        if self.play_job is not None:
            try:
                self.after_cancel(self.play_job)
            except Exception:
                pass
        self.play_job = None
        try:
            self.play_button.configure(text="▶ Play")
        except Exception:
            pass

    def toggle_play(self):
        if self._total() == 0:
            self.start_sort()
            return
        if self.playing:
            self._pause()
            self.state_value.configure(text="PAUSED", text_color=self.colors["muted"])
        else:
            self._play()

    def _schedule_tick(self, delay):
        self.play_job = self.after(delay, self._play_tick)

    def _play_tick(self):
        self.play_job = None
        if not self.playing:
            return
        total = self._total()
        delay, budget = self.SPEEDS[self._speed_level()]
        stride = 1 if budget is None else max(1, math.ceil(total / budget))
        self.step = min(total, self.step + stride)
        self._show_step(sound=(stride == 1))
        if self.step >= total:
            self._finish_playback()
            return
        self._schedule_tick(delay)

    def step_forward(self):
        if self._total() == 0:
            return
        self._pause()
        self.step = min(self._total(), self.step + 1)
        self._show_step(sound=True)
        self.state_value.configure(text="PAUSED", text_color=self.colors["muted"])

    def step_back(self):
        if self._total() == 0:
            return
        self._pause()
        self.step = max(0, self.step - 1)
        self._show_step()
        self.state_value.configure(text="PAUSED", text_color=self.colors["muted"])

    def jump_start(self):
        if self._total() == 0:
            return
        self._pause()
        self.step = 0
        self._show_step()
        self.state_value.configure(text="READY", text_color=self.colors["text"])

    def jump_end(self):
        if self._total() == 0:
            return
        self._pause()
        self.step = self._total()
        self._show_step()
        self._finish_playback(announce=False)

    def _on_scrub(self, value):
        if self._total() == 0:
            return
        self._pause()
        self.step = int(round(value))
        self._show_step()
        if self.step >= self._total():
            self._finish_playback(announce=False)
        else:
            self.state_value.configure(text="PAUSED", text_color=self.colors["muted"])

    def _finish_playback(self, announce=True):
        self._pause()
        self.state_value.configure(text="SORTED", text_color=self.colors["secondary"])
        if self.race:
            self._show_race_results()
            winner = self.race["order"][0]
            if announce:
                self._status(f"RACE finished! Winner: {winner} with {self.race['timelines'][winner].total} steps.",
                             self.colors["secondary"])
                self._log(f"RACE winner: {winner}")
                self._speak(f"The race is over. {winner} wins.")
        elif self.timeline and announce:
            final = self.timeline.final
            self._status(f"{self.timeline.name} finished: {final.cmp} comparisons, "
                         f"{final.swap} swaps, {final.write} writes ({self.timeline.total} steps).",
                         self.colors["secondary"])
            self.sequence_label.configure(text=f"{self.timeline.name.upper()}  •  SORTED IN "
                                               f"{self.timeline.total} STEPS")
            self._log(f"{self.timeline.name} done: {final.cmp} cmp / {final.swap} swap / {final.write} write")
            self._speak(f"{self.timeline.name} finished with {final.cmp} comparisons.")

    def _show_race_results(self):
        race = self.race
        lines = [f"RACE on {len(self.data)} values", "",
                 "Rank  Algorithm        Steps  Cmp   Swap  Write",
                 "-" * 52]
        for name in race["order"]:
            tl = race["timelines"][name]
            lines.append(f"#{race['ranks'][name]:<4} {name[:15].ljust(16)} {str(tl.total).rjust(5)} "
                         f"{str(tl.final.cmp).rjust(5)} {str(tl.final.swap).rjust(5)} "
                         f"{str(tl.final.write).rjust(5)}")
        self._set_text(self.result_box, "\n".join(lines))
        self.sequence_label.configure(
            text="WINNER:  " + race["order"][0] + f"   ({race['timelines'][race['order'][0]].total} steps)")

    # ---------------------------- showing steps -------------------------
    def _current_state(self):
        return self.timeline.state_at(self.step) if self.timeline else SortState(self.data)

    def _show_idle(self):
        self._layout("single")
        self._render_state(self.ax, SortState(self.data), "Ready", 0, 0)
        self.canvas.draw_idle()
        size = len(self.data)
        self.stats.configure(text=f"● SORTING LAB   |   {size}/{self.MAX_SIZE} values   |   "
                                  + ("sorted" if is_sorted(self.data) else "unsorted"))
        self.mode_text.configure(text="VIEW: " + self.view_mode.upper())
        self.step_value.configure(text="0 / 0")
        for label in (self.cmp_value, self.swap_value, self.write_value):
            label.configure(text="0")
        self.state_value.configure(text="READY", text_color=self.colors["text"])
        self.scrub.configure(state="disabled")
        self.scrub.set(0)
        self.sequence_label.configure(text="Pick an algorithm and press SORT, or press RACE 8.")
        self._set_code(self.algo_menu.get())

    def _show_step(self, sound=False):
        total = self._total()
        if total == 0:
            self._show_idle()
            return
        self.scrub.set(self.step)
        if self.race:
            self._layout("race")
            self._render_race()
            self.step_value.configure(text=f"{self.step} / {total}")
            self.mode_text.configure(text="VIEW: RACE GRID")
            for label in (self.cmp_value, self.swap_value, self.write_value):
                label.configure(text="—")
            if self.step >= total:
                self._show_race_results()
            self.canvas.draw_idle()
            return
        self._layout("single")
        state = self.timeline.state_at(self.step)
        self._render_state(self.ax, state, self.timeline.name, self.step, total,
                           scale=(min(self.timeline.initial), max(self.timeline.initial)))
        self.canvas.draw_idle()
        self.step_value.configure(text=f"{self.step} / {total}")
        self.cmp_value.configure(text=str(state.cmp))
        self.swap_value.configure(text=str(state.swap))
        self.write_value.configure(text=str(state.write))
        self.mode_text.configure(text="VIEW: " + self.view_mode.upper())
        self._set_code(self.timeline.name, state.line)
        if self.step > 0:
            self._status(self._describe(state), self.colors["warning"] if self.playing
                         else self.colors["muted"])
        if sound:
            self._beep(state)

    @staticmethod
    def _describe(state):
        arr, hot = state.arr, state.hot
        text = ""
        if state.kind == "cmp" and len(hot) == 2:
            text = f"Compare data[{hot[0]}] = {arr[hot[0]]} with data[{hot[1]}] = {arr[hot[1]]}."
        elif state.kind == "cmp" and hot:
            text = f"Compare data[{hot[0]}] = {arr[hot[0]]} with the held value."
        elif state.kind == "swap":
            text = f"Swap data[{hot[0]}] and data[{hot[1]}]  →  {arr[hot[0]]} and {arr[hot[1]]}."
        elif state.kind == "set":
            text = f"Write {arr[hot[0]]} into position {hot[0]}."
        elif state.kind == "read":
            text = f"Read data[{hot[0]}] = {arr[hot[0]]}."
        elif state.kind == "end":
            text = "The array is completely sorted."
        return (state.note + "  " if state.note else "") + text

    def _rerender(self):
        if self.race:
            self._layout("race")
            self._render_race()
            self.canvas.draw_idle()
        elif self.timeline:
            self._show_step()
        else:
            self._show_idle()

    # ------------------------------ sound -------------------------------
    def toggle_sound(self):
        wanted = bool(self.sound_switch.get())
        if wanted and winsound is None:
            self.sound_switch.deselect()
            self.sound_enabled = False
            self._status("Sound uses Windows beeps (winsound) and is not available on this system.",
                         self.colors["danger"])
            return
        self.sound_enabled = wanted
        if wanted:
            if not (self.sound_thread and self.sound_thread.is_alive()):
                self.sound_stop.clear()
                self.sound_thread = threading.Thread(target=self._sound_worker, daemon=True)
                self.sound_thread.start()
            self._status("Sound ON: every touched element plays a tone (higher value = higher pitch). "
                         "Works best at speed levels 1 to 4.", self.colors["secondary"])
        else:
            self._status("Sound is off.")

    def _sound_worker(self):
        while not self.sound_stop.is_set():
            try:
                frequency = self.sound_queue.get(timeout=0.25)
            except queue.Empty:
                continue
            if frequency is None:
                break
            try:
                winsound.Beep(int(frequency), 30)
            except Exception:
                pass

    def _beep(self, state):
        if not self.sound_enabled or not state.hot or self.timeline is None:
            return
        low, high = min(self.timeline.initial), max(self.timeline.initial)
        value = state.arr[state.hot[0]]
        frequency = 220 + int(900 * (value - low) / max(high - low, 1))
        try:
            self.sound_queue.put_nowait(frequency)
        except queue.Full:
            pass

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
        self._speak("AlgoVision sorting voice assistant is on.")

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
            print(f"[SortVisualizer] Voice error: {error}")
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
    def _layout(self, kind):
        """Create the matplotlib axes for the single view or the race grid."""
        if self.layout_kind == kind:
            return
        self.layout_kind = kind
        self.fig.clf()
        self.fig.patch.set_facecolor(self.colors["surface"])
        if kind == "single":
            self.ax = self.fig.add_subplot(111)
            self.axes = [self.ax]
            self.fig.subplots_adjust(left=0.02, right=0.98, top=0.98, bottom=0.02)
        else:
            self.axes = [self.fig.add_subplot(2, 4, i + 1) for i in range(len(RACE_SET))]
            self.ax = self.axes[0]
            self.fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01,
                                     wspace=0.05, hspace=0.07)

    def _hue(self, value, low, high):
        span = max(high - low, 1)
        red, green, blue = colorsys.hsv_to_rgb(0.02 + 0.78 * (value - low) / span, 0.66, 0.97)
        return (red, green, blue, 1.0)

    def _hot_color(self, kind):
        colors = self.colors
        return {"cmp": colors["warning"], "swap": colors["danger"],
                "set": "#38BDF8", "read": "#FACC15"}.get(kind, colors["warning"])

    def _element_colors(self, state, scale):
        """RGBA colour of every element for the current view style."""
        colors = self.colors
        low, high = scale
        classic = self.view_mode == "Classic Bars"
        hot = set(state.hot or ())
        hot_rgba = to_rgba(self._hot_color(state.kind))
        result = []
        for index, value in enumerate(state.arr):
            if classic:
                red, green, blue, _ = to_rgba(colors["secondary"] if index in state.done
                                              else colors["primary"])
            else:
                red, green, blue, _ = self._hue(value, low, high)
            alpha = 0.9
            if index in state.done:
                alpha = 1.0
            elif state.lo is not None and (index < state.lo or index > state.hi):
                alpha = 0.3
            if state.pivot is not None and index == state.pivot:
                red, green, blue, _ = to_rgba(colors["accent"])
                alpha = 1.0
            if index in hot:
                red, green, blue, _ = hot_rgba
                alpha = 1.0
            result.append((red, green, blue, alpha))
        return result

    def _render_idle_text(self, ax, text):
        ax.text(0.5, 0.5, text, ha="center", va="center", color=self.colors["muted"],
                fontsize=12, transform=ax.transAxes)

    def _render_state(self, ax, state, name, step, total, compact=False,
                      rank=None, scale=None):
        """Draw one array state into `ax` using the chosen view style."""
        colors = self.colors
        ax.clear()
        ax.set_facecolor(colors["surface"])
        ax.axis("off")
        arr = state.arr
        n = len(arr)
        if n == 0:
            self._render_idle_text(ax, "The array is empty")
            return
        low, high = scale if scale else (min(arr), max(arr))
        high = max(high, low + 1)
        top = float(high)
        face = self._element_colors(state, (low, high))
        hot = set(state.hot or ())
        glow = bool(self.glow_switch.get())
        hot_color = to_rgba(self._hot_color(state.kind))
        mode = self.view_mode

        if mode in ("Classic Bars", "Rainbow Bars"):
            heights = [max(value, top * 0.03) for value in arr]
            ax.set_xlim(-0.8, n - 0.2)
            ax.set_ylim(-top * 0.09, top * (1.42 if compact else 1.2))
            if glow and hot:
                for index in hot:
                    ax.bar(index, heights[index] * 1.04 + top * 0.02, width=1.5,
                           color=(hot_color[0], hot_color[1], hot_color[2], 0.2), zorder=1)
                    ax.bar(index, heights[index] * 1.02, width=1.15,
                           color=(hot_color[0], hot_color[1], hot_color[2], 0.35), zorder=1)
            ax.bar(range(n), heights, width=0.82, color=face, edgecolor="none", zorder=2)
            tray = [index for index in state.done]
            if tray:
                ax.bar(tray, [-top * 0.045] * len(tray), width=0.82, bottom=-top * 0.012,
                       color=to_rgba(colors["secondary"], 0.95), zorder=2)
            if not compact and self.values_switch.get() and n <= 30:
                size = 9 if n <= 20 else 7
                for index, value in enumerate(arr):
                    ax.text(index, heights[index] + top * 0.015, str(value), ha="center",
                            va="bottom", fontsize=size, color=colors["text"]
                            if index in hot else colors["muted"], fontweight="bold", zorder=4)
        elif mode == "Dot Plot":
            ax.set_xlim(-1, n)
            ax.set_ylim(-top * 0.1, top * (1.42 if compact else 1.14))
            ghost = sorted(arr) if state.finished else sorted(
                value for value in (scale and [] or arr)) or sorted(arr)
            ax.plot(range(n), sorted(arr), color=colors["muted"], alpha=0.25, linewidth=1.2,
                    linestyle="--", zorder=1)
            area = max(16, min(130, 4200 / n)) * (0.55 if compact else 1.0)
            if glow and hot:
                indexes = sorted(hot)
                ax.scatter(indexes, [arr[i] for i in indexes], s=area * 6,
                           color=[(hot_color[0], hot_color[1], hot_color[2], 0.22)] * len(indexes),
                           zorder=2)
            ax.scatter(range(n), arr, s=area, color=face, edgecolors="none", zorder=3)
            tray = sorted(state.done)
            if tray:
                ax.scatter(tray, [-top * 0.055] * len(tray), s=area * 0.5, marker="s",
                           color=colors["secondary"], zorder=3)
            del ghost
        else:  # Radial Sunburst
            ax.set_xlim(-1.18, 1.18)
            ax.set_ylim(-1.18, 1.18)
            ax.set_aspect("equal")
            inner, outer = 0.2, 1.0
            width_deg = 360.0 / n
            for index, value in enumerate(arr):
                radius = inner + (outer - inner) * max(value / top, 0.06)
                start = 90 - (index + 1) * width_deg
                ax.add_patch(Wedge((0, 0), radius, start + 0.25, start + width_deg - 0.25,
                                   width=radius - inner, facecolor=face[index],
                                   edgecolor="none", zorder=2))
                if index in state.done:
                    ax.add_patch(Wedge((0, 0), inner - 0.015, start + 0.25,
                                       start + width_deg - 0.25, width=0.05,
                                       facecolor=colors["secondary"], edgecolor="none", zorder=2))
                if glow and index in hot:
                    ax.add_patch(Wedge((0, 0), radius + 0.05, start - 0.6,
                                       start + width_deg + 0.6, width=radius + 0.05 - inner,
                                       facecolor=(hot_color[0], hot_color[1], hot_color[2], 0.25),
                                       edgecolor="none", zorder=1))
            percent = 100 * step / total if total else 0
            ax.text(0, 0, f"{percent:.0f}%" if total else "", ha="center", va="center",
                    color=colors["text"], fontsize=9 if compact else 16, fontweight="bold")

        # heads-up display
        if compact:
            ax.text(0.03, 0.97, name, transform=ax.transAxes, ha="left", va="top",
                    color=colors["text"], fontsize=8, fontweight="bold")
            if rank is not None:
                ax.text(0.97, 0.97, f"DONE #{rank}", transform=ax.transAxes, ha="right",
                        va="top", color=colors["secondary"], fontsize=8, fontweight="bold")
            else:
                ax.text(0.97, 0.97, f"{state.ops} ops", transform=ax.transAxes, ha="right",
                        va="top", color=colors["muted"], fontsize=8)
        else:
            ax.text(0.015, 0.985, name, transform=ax.transAxes, ha="left", va="top",
                    color=colors["text"], fontsize=12, fontweight="bold")
            ax.text(0.985, 0.985, f"step {step}/{total}" if total else "unsorted array",
                    transform=ax.transAxes, ha="right", va="top", color=colors["muted"],
                    fontsize=9, fontfamily="monospace")
            if total:
                ax.add_patch(Rectangle((0, 0), step / total, 0.012, transform=ax.transAxes,
                                       color=colors["secondary"], zorder=5))

    def _render_race(self):
        race = self.race
        total = race["total"]
        for axis, name in zip(self.axes, RACE_SET):
            timeline = race["timelines"][name]
            state = timeline.state_at(min(self.step, timeline.total))
            finished = self.step >= timeline.total
            self._render_state(axis, state, name, min(self.step, timeline.total), timeline.total,
                               compact=True, rank=race["ranks"][name] if finished else None,
                               scale=(min(timeline.initial), max(timeline.initial)))
        del total

    # ----------------------------- Lifecycle ----------------------------
    def destroy(self):
        self._pause()
        self.voice_stop.set()
        self.sound_stop.set()
        for q in (self.voice_queue, self.sound_queue):
            try:
                q.put_nowait(None)
            except Exception:
                pass
        super().destroy()


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    root = ctk.CTk()
    root.title("AlgoVision — Sorting Observatory")
    root.geometry("1540x940")
    app = SortVisualizer(root)
    app.pack(fill="both", expand=True, padx=8, pady=8)
    root.mainloop()
