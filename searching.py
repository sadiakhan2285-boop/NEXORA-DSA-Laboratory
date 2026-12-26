"""AlgoVision - Searching Algorithms Visualizer module.

Interactive searching lab built with customtkinter and matplotlib.

Features
--------
* 8 algorithms: Linear, Binary (iterative), Binary (recursive), Jump,
  Interpolation, Exponential, Ternary and Fibonacci search.
* Step-by-step animation: every probe is drawn as a bar, with the live
  pointers (low / mid / high, prev / jump, m1 / m2, ...), eliminated
  regions are dimmed and the target value is shown as a dashed line.
* Pseudocode panel: the line that is currently executing is highlighted.
* "Compare All": runs every algorithm on the same array and draws a chart
  of the number of probes, plus a result table.
* Array tools: set your own values, random / random sorted array, sort,
  shuffle, add value, remove value, click a bar to use it as the target.
* Undo / redo, adjustable speed, animation on / off, recent-operation log,
  complexity reference and optional voice announcements (pyttsx3).

A "comparison" in this module means one probe: one array element that the
algorithm looks at and compares with the target.

NOTE: the drawing methods are called `_render_*` on purpose. Never rename
them to `_draw` because customtkinter's CTkFrame already uses `_draw`
internally and would crash.
"""

import math
import queue
import random
import threading
from tkinter import messagebox

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.colors import to_rgba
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
#                          SEARCH ENGINE (no GUI)
# =========================================================================
class Trace:
    """Records every animation frame and counts the probes of one search."""

    def __init__(self, data, target):
        self.data = data
        self.target = target
        self.count = 0
        self.frames = []

    def probe(self, amount=1):
        self.count += amount

    def add(self, msg, roles=None, pointers=None, line=None):
        self.frames.append({"msg": msg, "roles": dict(roles or {}),
                            "pointers": list(pointers or []),
                            "line": line, "count": self.count})


def _outside(low, high, size):
    """Roles that dim everything outside the inclusive range [low, high]."""
    return {i: "dim" for i in range(size) if i < low or i > high}


def _all_dim(size):
    return {i: "dim" for i in range(size)}


def linear_search(data, target):
    n = len(data)
    t = Trace(data, target)
    t.add(f"Start: look at every element from left to right until {target} is found.",
          {}, [], 0)
    for i, value in enumerate(data):
        t.probe()
        roles = {j: "checked" for j in range(i)}
        roles[i] = "current"
        if value == target:
            roles[i] = "found"
            t.add(f"Compare data[{i}] = {value} with {target}: equal → FOUND at index {i}.",
                  roles, [("i", i)], 2)
            return i, t
        t.add(f"Compare data[{i}] = {value} with {target}: not equal, move to the next element.",
              roles, [("i", i)], 1)
    t.add(f"Reached the end of the array: {target} is NOT present.",
          {j: "checked" for j in range(n)}, [], 3)
    return -1, t


def binary_search(data, target):
    n = len(data)
    t = Trace(data, target)
    low, high = 0, n - 1
    t.add(f"Start: the sorted array has {n} elements, so the search range is [0..{n - 1}].",
          {}, [("L", low), ("H", high)], 0)
    while low <= high:
        mid = (low + high) // 2
        value = data[mid]
        t.probe()
        roles = _outside(low, high, n)
        roles[mid] = "current"
        pointers = [("L", low), ("M", mid), ("H", high)]
        t.add(f"low = {low}, high = {high} → mid = {mid}. Compare data[{mid}] = {value} with {target}.",
              roles, pointers, 3)
        if value == target:
            roles[mid] = "found"
            t.add(f"data[{mid}] equals {target}: FOUND at index {mid}.", roles, pointers, 3)
            return mid, t
        if value < target:
            low = mid + 1
            message = f"{value} < {target}: the target is on the RIGHT. Discard the left half → low = {low}."
            line = 4
        else:
            high = mid - 1
            message = f"{value} > {target}: the target is on the LEFT. Discard the right half → high = {high}."
            line = 5
        new_pointers = [(name, idx) for name, idx in (("L", low), ("H", high)) if 0 <= idx < n]
        t.add(message, _outside(low, high, n), new_pointers, line)
    t.add(f"low > high: the range is empty, so {target} is NOT in the array.",
          _all_dim(n), [], 6)
    return -1, t


def binary_search_recursive(data, target):
    n = len(data)
    t = Trace(data, target)
    t.add("Start: call search(0, n-1). Every call works on a smaller range.",
          {}, [("L", 0), ("H", n - 1)], 0)

    def search(low, high, depth):
        if low > high:
            t.add(f"Call depth {depth}: low > high → empty range, return -1.",
                  _all_dim(n), [], 1)
            return -1
        mid = (low + high) // 2
        value = data[mid]
        t.probe()
        roles = _outside(low, high, n)
        roles[mid] = "current"
        pointers = [("L", low), ("M", mid), ("H", high)]
        t.add(f"Call depth {depth}: search({low}, {high}) → mid = {mid}. "
              f"Compare data[{mid}] = {value} with {target}.", roles, pointers, 3)
        if value == target:
            roles[mid] = "found"
            t.add(f"Call depth {depth}: data[{mid}] equals {target} → return {mid}.",
                  roles, pointers, 3)
            return mid
        if value < target:
            t.add(f"{value} < {target}: recurse into the RIGHT half search({mid + 1}, {high}).",
                  _outside(mid + 1, high, n),
                  [(nm, ix) for nm, ix in (("L", mid + 1), ("H", high)) if 0 <= ix < n], 4)
            return search(mid + 1, high, depth + 1)
        t.add(f"{value} > {target}: recurse into the LEFT half search({low}, {mid - 1}).",
              _outside(low, mid - 1, n),
              [(nm, ix) for nm, ix in (("L", low), ("H", mid - 1)) if 0 <= ix < n], 5)
        return search(low, mid - 1, depth + 1)

    return search(0, n - 1, 1), t


def jump_search(data, target):
    n = len(data)
    t = Trace(data, target)
    step = max(1, math.isqrt(n))
    prev = 0
    t.add(f"Start: block size = √{n} ≈ {step}. Jump forward one block at a time.", {}, [], 0)
    while True:
        end = min(prev + step, n) - 1
        value = data[end]
        t.probe()
        roles = {i: "dim" for i in range(prev)}
        roles[end] = "jump"
        pointers = [("prev", prev), ("jump", end)]
        if value < target:
            t.add(f"Block [{prev}..{end}]: last element data[{end}] = {value} < {target} "
                  "→ the target is not here, jump to the next block.", roles, pointers, 1)
            prev += step
            if prev >= n:
                t.add(f"Jumped past the end of the array: {target} is larger than every element → NOT found.",
                      _all_dim(n), [], 3)
                return -1, t
        else:
            t.add(f"Block [{prev}..{end}]: data[{end}] = {value} ≥ {target} "
                  "→ the target can only be inside this block. Scan it linearly.",
                  roles, pointers, 1)
            break
    for i in range(prev, end + 1):
        t.probe()
        roles = {j: "dim" for j in range(n) if j < prev or j > end}
        roles.update({j: "checked" for j in range(prev, i)})
        roles[i] = "current"
        if data[i] == target:
            roles[i] = "found"
            t.add(f"Scan data[{i}] = {data[i]}: equal → FOUND at index {i}.", roles, [("i", i)], 5)
            return i, t
        t.add(f"Scan data[{i}] = {data[i]}: not equal, check the next element in the block.",
              roles, [("i", i)], 5)
    t.add(f"The block was scanned completely: {target} is NOT present.", _all_dim(n), [], 6)
    return -1, t


def interpolation_search(data, target):
    n = len(data)
    t = Trace(data, target)
    low, high = 0, n - 1
    t.add("Start: guess the position from the VALUE, as if looking up a word in a dictionary.",
          {}, [("L", low), ("H", high)], 0)
    while low <= high and data[low] <= target <= data[high]:
        if data[low] == data[high]:
            t.probe()
            roles = _outside(low, high, n)
            if data[low] == target:
                roles[low] = "found"
                t.add(f"All remaining values are equal to {target}: FOUND at index {low}.",
                      roles, [("L", low)], 3)
                return low, t
            break
        pos = low + (target - data[low]) * (high - low) // (data[high] - data[low])
        value = data[pos]
        t.probe()
        roles = _outside(low, high, n)
        roles[pos] = "current"
        pointers = [("L", low), ("pos", pos), ("H", high)]
        t.add(f"Estimate: pos = {low} + ({target} - {data[low]}) × ({high} - {low}) / "
              f"({data[high]} - {data[low]}) = {pos}. Compare data[{pos}] = {value} with {target}.",
              roles, pointers, 2)
        if value == target:
            roles[pos] = "found"
            t.add(f"data[{pos}] equals {target}: FOUND at index {pos}.", roles, pointers, 3)
            return pos, t
        if value < target:
            low = pos + 1
            message = f"{value} < {target}: move the lower bound → low = {low}."
            line = 4
        else:
            high = pos - 1
            message = f"{value} > {target}: move the upper bound → high = {high}."
            line = 5
        new_pointers = [(nm, ix) for nm, ix in (("L", low), ("H", high)) if 0 <= ix < n]
        t.add(message, _outside(low, high, n), new_pointers, line)
    if low <= high and not (data[low] <= target <= data[high]):
        t.probe()  # the range check itself compared the target with data[low] and data[high]
    t.add(f"{target} lies outside the remaining range of values → NOT found.", _all_dim(n), [], 6)
    return -1, t


def exponential_search(data, target):
    n = len(data)
    t = Trace(data, target)
    t.probe()
    if data[0] == target:
        t.add(f"Check data[0] = {data[0]}: equal → FOUND at index 0.", {0: "found"}, [("i", 0)], 0)
        return 0, t
    t.add(f"Check data[0] = {data[0]}: not equal. Now double the index to find a range.",
          {0: "checked"}, [("i", 0)], 1)
    i = 1
    probed = [0]
    while i < n:
        value = data[i]
        t.probe()
        roles = {j: "checked" for j in probed}
        roles[i] = "current"
        if value <= target:
            t.add(f"data[{i}] = {value} ≤ {target}: double the index → {i * 2}.",
                  roles, [("i", i)], 2)
            probed.append(i)
            i *= 2
        else:
            t.add(f"data[{i}] = {value} > {target}: the target must be before index {i}.",
                  roles, [("i", i)], 2)
            break
    low, high = max(1, i // 2), min(i, n - 1)
    if low > high:
        t.add(f"{target} is NOT present.", _all_dim(n), [], 4)
        return -1, t
    t.add(f"Range found: [{low}..{high}]. Now run binary search inside it.",
          _outside(low, high, n), [("L", low), ("H", high)], 3)
    while low <= high:
        mid = (low + high) // 2
        value = data[mid]
        t.probe()
        roles = _outside(low, high, n)
        roles[mid] = "current"
        pointers = [("L", low), ("M", mid), ("H", high)]
        t.add(f"Binary step: mid = {mid}. Compare data[{mid}] = {value} with {target}.",
              roles, pointers, 3)
        if value == target:
            roles[mid] = "found"
            t.add(f"data[{mid}] equals {target}: FOUND at index {mid}.", roles, pointers, 3)
            return mid, t
        if value < target:
            low = mid + 1
        else:
            high = mid - 1
        new_pointers = [(nm, ix) for nm, ix in (("L", low), ("H", high)) if 0 <= ix < n]
        t.add(f"{value} {'<' if value < target else '>'} {target}: keep the "
              f"{'right' if value < target else 'left'} half.",
              _outside(low, high, n), new_pointers, 3)
    t.add(f"The range is empty: {target} is NOT present.", _all_dim(n), [], 4)
    return -1, t


def ternary_search(data, target):
    n = len(data)
    t = Trace(data, target)
    low, high = 0, n - 1
    t.add("Start: split the range into THREE parts using two middle points m1 and m2.",
          {}, [("L", low), ("H", high)], 0)
    while low <= high:
        third = (high - low) // 3
        m1, m2 = low + third, high - third
        pointers = [("L", low), ("m1", m1), ("m2", m2), ("H", high)]
        t.probe()
        roles = _outside(low, high, n)
        roles[m1] = "current"
        if m2 != m1:
            roles[m2] = "jump"
        t.add(f"m1 = {m1}, m2 = {m2}. Compare data[{m1}] = {data[m1]} with {target}.",
              roles, pointers, 3)
        if data[m1] == target:
            roles[m1] = "found"
            t.add(f"data[{m1}] equals {target}: FOUND at index {m1}.", roles, pointers, 3)
            return m1, t
        if m2 != m1:
            t.probe()
            roles = _outside(low, high, n)
            roles[m1] = "checked"
            roles[m2] = "current"
            t.add(f"Compare data[{m2}] = {data[m2]} with {target}.", roles, pointers, 4)
            if data[m2] == target:
                roles[m2] = "found"
                t.add(f"data[{m2}] equals {target}: FOUND at index {m2}.", roles, pointers, 4)
                return m2, t
        if target < data[m1]:
            high = m1 - 1
            message = f"{target} < data[{m1}]: keep the FIRST third → high = {high}."
            line = 5
        elif target > data[m2]:
            low = m2 + 1
            message = f"{target} > data[{m2}]: keep the LAST third → low = {low}."
            line = 6
        else:
            low, high = m1 + 1, m2 - 1
            message = f"{target} lies between data[{m1}] and data[{m2}]: keep the MIDDLE third."
            line = 7
        new_pointers = [(nm, ix) for nm, ix in (("L", low), ("H", high)) if 0 <= ix < n]
        t.add(message, _outside(low, high, n), new_pointers, line)
    t.add(f"The range is empty: {target} is NOT present.", _all_dim(n), [], 8)
    return -1, t


def fibonacci_search(data, target):
    n = len(data)
    t = Trace(data, target)
    fib2, fib1 = 0, 1
    fib = fib2 + fib1
    while fib < n:
        fib2, fib1 = fib1, fib
        fib = fib2 + fib1
    t.add(f"Start: smallest Fibonacci number ≥ {n} is {fib}  (previous ones: {fib1}, {fib2}).",
          {}, [], 0)
    offset = -1
    high = n - 1
    while fib > 1:
        i = min(offset + fib2, n - 1)
        value = data[i]
        t.probe()
        roles = _outside(offset + 1, high, n)
        roles[i] = "current"
        pointers = [("i", i)] + ([("off", offset)] if offset >= 0 else [])
        t.add(f"fib = {fib}: probe i = min(offset + {fib2}, {n - 1}) = {i}. "
              f"Compare data[{i}] = {value} with {target}.", roles, pointers, 3)
        if value < target:
            fib, fib1, offset = fib1, fib2, i
            fib2 = fib - fib1
            t.add(f"{value} < {target}: move down ONE Fibonacci step and discard everything up to {i}.",
                  _outside(offset + 1, high, n), [("off", offset)], 4)
        elif value > target:
            fib, fib1 = fib2, fib1 - fib2
            fib2 = fib - fib1
            high = i - 1
            t.add(f"{value} > {target}: move down TWO Fibonacci steps and discard everything after {i - 1}.",
                  _outside(offset + 1, high, n),
                  [("off", offset)] if offset >= 0 else [], 5)
        else:
            roles[i] = "found"
            t.add(f"data[{i}] equals {target}: FOUND at index {i}.", roles, pointers, 6)
            return i, t
    if fib1 and 0 <= offset + 1 < n:
        t.probe()
        last = offset + 1
        roles = _outside(last, last, n)
        roles[last] = "current"
        if data[last] == target:
            roles[last] = "found"
            t.add(f"Last candidate data[{last}] = {data[last]} equals {target}: FOUND at index {last}.",
                  roles, [("i", last)], 7)
            return last, t
        t.add(f"Last candidate data[{last}] = {data[last]} is not {target}.", roles, [("i", last)], 7)
    t.add(f"{target} is NOT present.", _all_dim(n), [], 7)
    return -1, t


# name -> (function, needs_sorted_array)
ALGORITHMS = {
    "Linear Search": (linear_search, False),
    "Binary Search": (binary_search, True),
    "Binary Search (Recursive)": (binary_search_recursive, True),
    "Jump Search": (jump_search, True),
    "Interpolation Search": (interpolation_search, True),
    "Exponential Search": (exponential_search, True),
    "Ternary Search": (ternary_search, True),
    "Fibonacci Search": (fibonacci_search, True),
}

INFO = {
    "Linear Search": ("O(n)", "O(1)", "Works on ANY array. Checks one element after another."),
    "Binary Search": ("O(log n)", "O(1)", "Sorted array. Halves the range with every probe."),
    "Binary Search (Recursive)": ("O(log n)", "O(log n)", "Same idea, but each halving is a recursive call."),
    "Jump Search": ("O(√n)", "O(1)", "Sorted array. Jumps √n blocks, then scans one block."),
    "Interpolation Search": ("O(log log n) avg, O(n) worst", "O(1)",
                             "Sorted, evenly spread values. Guesses the position."),
    "Exponential Search": ("O(log i)", "O(1)", "Sorted array. Doubles the index, then binary search."),
    "Ternary Search": ("O(log₃ n)", "O(1)", "Sorted array. Splits the range into three parts."),
    "Fibonacci Search": ("O(log n)", "O(1)", "Sorted array. Uses Fibonacci numbers, no division."),
}

PSEUDOCODE = {
    "Linear Search": [
        "for i from 0 to n - 1:",
        "    if data[i] == target:",
        "        return i",
        "return -1",
    ],
    "Binary Search": [
        "low = 0, high = n - 1",
        "while low <= high:",
        "    mid = (low + high) // 2",
        "    if data[mid] == target: return mid",
        "    elif data[mid] < target: low = mid + 1",
        "    else: high = mid - 1",
        "return -1",
    ],
    "Binary Search (Recursive)": [
        "def search(low, high):",
        "    if low > high: return -1",
        "    mid = (low + high) // 2",
        "    if data[mid] == target: return mid",
        "    if data[mid] < target: return search(mid + 1, high)",
        "    return search(low, mid - 1)",
    ],
    "Jump Search": [
        "step = floor(sqrt(n)), prev = 0",
        "while data[min(prev + step, n) - 1] < target:",
        "    prev += step",
        "    if prev >= n: return -1",
        "for i from prev to min(prev + step, n) - 1:",
        "    if data[i] == target: return i",
        "return -1",
    ],
    "Interpolation Search": [
        "low = 0, high = n - 1",
        "while low <= high and data[low] <= target <= data[high]:",
        "    pos = low + (target-data[low]) * (high-low) // (data[high]-data[low])",
        "    if data[pos] == target: return pos",
        "    elif data[pos] < target: low = pos + 1",
        "    else: high = pos - 1",
        "return -1",
    ],
    "Exponential Search": [
        "if data[0] == target: return 0",
        "i = 1",
        "while i < n and data[i] <= target: i *= 2",
        "binary_search(data, i // 2, min(i, n - 1))",
        "return -1 if not found",
    ],
    "Ternary Search": [
        "low = 0, high = n - 1",
        "while low <= high:",
        "    m1 = low + (high-low)//3 ;  m2 = high - (high-low)//3",
        "    if data[m1] == target: return m1",
        "    if data[m2] == target: return m2",
        "    if target < data[m1]: high = m1 - 1",
        "    elif target > data[m2]: low = m2 + 1",
        "    else: low = m1 + 1, high = m2 - 1",
        "return -1",
    ],
    "Fibonacci Search": [
        "find the smallest Fibonacci number fib >= n",
        "offset = -1",
        "while fib > 1:",
        "    i = min(offset + fib2, n - 1)",
        "    if data[i] < target: go down 1 step, offset = i",
        "    elif data[i] > target: go down 2 steps",
        "    else: return i",
        "check data[offset + 1]; otherwise return -1",
    ],
}


def is_sorted(data):
    return all(data[i] <= data[i + 1] for i in range(len(data) - 1))


# =========================================================================
#                                  GUI
# =========================================================================
class SearchVisualizer(ctk.CTkFrame):
    """Professional Searching module for AlgoVision."""

    MAX_SIZE = 24            # <-- yahan array ki max length badlo
    VALUE_LIMIT = 999
    MAX_HISTORY = 50
    MAX_LOG = 40
    DEFAULT_DATA = (3, 9, 14, 21, 27, 33, 41, 48, 56, 62, 70, 85)

    def __init__(self, parent, colors=None, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        # Merge with defaults so a partial theme dict can never raise KeyError.
        self.colors = {**DEFAULT_COLORS, **(colors or {})}
        self.data = list(self.DEFAULT_DATA)
        self.history, self.redo_history, self.log = [], [], []
        self.animation_job = None
        self.anim_frames = []
        self.anim_index = 0
        self.pending_commit = None
        self.view_mode = "array"
        self.voice_available = pyttsx3 is not None
        self.voice_enabled = False
        self.voice_queue = queue.Queue()
        self.voice_thread = None
        self.voice_stop = threading.Event()
        self._build_ui()
        self._on_algorithm_change("Binary Search")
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
        ctk.CTkLabel(left, text="ALGOVISION  /  ALGORITHMS",
                     font=("Inter", 10, "bold"),
                     text_color=self.colors["secondary"]).pack(anchor="w")
        ctk.CTkLabel(left, text="Searching Visualizer",
                     font=("Inter", 25, "bold"),
                     text_color=self.colors["text"]).pack(anchor="w", pady=(3, 2))
        ctk.CTkLabel(left, text="Linear • Binary • Jump • Interpolation • Exponential • Ternary • Fibonacci  •  Compare all",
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
        self._small_button(toolbar, "Sort", self.sort_array,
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
        ctk.CTkLabel(top, text="Live Search Visualization",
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
        self.canvas.mpl_connect("button_press_event", self._on_click)

        self.sequence_label = ctk.CTkLabel(
            panel, text="", font=("Consolas", 11, "bold"),
            text_color=self.colors["warning"], wraplength=640, justify="left")
        self.sequence_label.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 4))

        legend = ctk.CTkFrame(panel, fg_color="transparent")
        legend.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 2))
        for text, color in (("● comparing", "warning"), ("● found", "secondary"),
                            ("● already checked", "accent"), ("● jump / m2", None),
                            ("● eliminated", "muted")):
            ctk.CTkLabel(legend, text=text, font=("Inter", 9, "bold"),
                         text_color=self.colors[color] if color else "#38BDF8").pack(
                             side="left", padx=(0, 12))

        footer = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=12)
        footer.grid(row=4, column=0, sticky="ew", padx=14, pady=(5, 14))
        for i in range(5):
            footer.grid_columnconfigure(i, weight=1)
        self.size_value = self._metric(footer, "ARRAY SIZE", "0", 0)
        self.sorted_value = self._metric(footer, "SORTED", "YES", 1)
        self.target_value = self._metric(footer, "TARGET", "—", 2)
        self.probe_value = self._metric(footer, "COMPARISONS", "0", 3)
        self.result_value = self._metric(footer, "RESULT", "—", 4)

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
        place(ctk.CTkLabel(panel, text="Prepare the array, pick a target and an algorithm",
                           anchor="w", font=("Inter", 10), text_color=self.colors["muted"]),
              padx=(17, 14), pady=(0, 8))

        self._section(panel, "1. ARRAY", place)
        self.array_entry = ctk.CTkEntry(
            panel, placeholder_text="Values:  5, 12, 18, 27  (0 to 999)",
            height=38, border_color=self.colors["border"])
        place(self.array_entry, pady=(4, 3))
        self.array_entry.bind("<Return>", lambda _event: self.set_array())
        arrays = ctk.CTkFrame(panel, fg_color="transparent")
        place(arrays)
        arrays.grid_columnconfigure((0, 1), weight=1)
        self._grid_buttons(arrays, [
            ("Set Array", self.set_array, self.colors["primary"]),
            ("Random Array", lambda: self.random_array(False), None),
            ("Random Sorted", lambda: self.random_array(True), self.colors["secondary"]),
            ("Shuffle", self.shuffle_array, None),
        ])
        self.value_entry = ctk.CTkEntry(
            panel, placeholder_text="One value to add or remove",
            height=38, border_color=self.colors["border"])
        place(self.value_entry, pady=(8, 3))
        values = ctk.CTkFrame(panel, fg_color="transparent")
        place(values)
        values.grid_columnconfigure((0, 1), weight=1)
        self._grid_buttons(values, [
            ("＋ Add Value", self.add_value, self.colors["primary"]),
            ("− Remove Value", self.remove_value, self.colors["danger"]),
        ])

        self._section(panel, "2. TARGET  (or click a bar)", place)
        self.target_entry = ctk.CTkEntry(
            panel, placeholder_text="Value to search for, e.g. 48",
            height=40, border_color=self.colors["border"])
        place(self.target_entry, pady=(4, 3))
        self.target_entry.bind("<Return>", lambda _event: self.run_search())

        self._section(panel, "3. ALGORITHM", place)
        self.algo_menu = ctk.CTkOptionMenu(
            panel, values=list(ALGORITHMS), command=self._on_algorithm_change,
            height=34, font=("Inter", 11, "bold"),
            fg_color=self.colors["surface_alt"],
            button_color=self.colors["primary"],
            button_hover_color=self.colors["accent"],
            dropdown_fg_color=self.colors["surface_alt"],
            dropdown_text_color=self.colors["text"],
            text_color=self.colors["text"])
        self.algo_menu.set("Binary Search")
        place(self.algo_menu, pady=(4, 3))
        self.algo_info = ctk.CTkLabel(
            panel, text="", anchor="w", justify="left", wraplength=300,
            font=("Inter", 10), text_color=self.colors["muted"])
        place(self.algo_info, padx=(17, 14), pady=(2, 4))
        runs = ctk.CTkFrame(panel, fg_color="transparent")
        place(runs)
        runs.grid_columnconfigure((0, 1), weight=1)
        self._grid_buttons(runs, [
            ("▶ SEARCH", self.run_search, self.colors["primary"]),
            ("⚖ COMPARE ALL", self.compare_all, self.colors["accent"]),
        ])

        self._section(panel, "PSEUDOCODE  (live line highlight)", place)
        self.code_box = ctk.CTkTextbox(panel, height=170, corner_radius=10, wrap="none",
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

        self._section(panel, "ANIMATION", place)
        anim = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=11)
        place(anim)
        anim.grid_columnconfigure(0, weight=1)
        self.animate_switch = ctk.CTkSwitch(
            anim, text="Animate search", font=("Inter", 10),
            progress_color=self.colors["secondary"])
        self.animate_switch.select()
        self.animate_switch.grid(row=0, column=0, sticky="w", padx=12, pady=(9, 3))
        ctk.CTkLabel(anim, text="Animation speed (slow → fast)", font=("Inter", 9),
                     text_color=self.colors["muted"]).grid(
                         row=1, column=0, sticky="w", padx=12, pady=(5, 0))
        self.speed_slider = ctk.CTkSlider(
            anim, from_=1, to=5, number_of_steps=4,
            progress_color=self.colors["secondary"],
            button_color=self.colors["secondary"],
            button_hover_color=self.colors["primary"])
        self.speed_slider.set(3)
        self.speed_slider.grid(row=2, column=0, sticky="ew", padx=12, pady=(2, 6))
        self._button(anim, "Stop / Skip Animation", self.stop_animation).grid(
            row=3, column=0, sticky="ew", padx=10, pady=(0, 10))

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
            panel, text="Ready. Enter a target and press SEARCH.", anchor="w",
            font=("Inter", 10), text_color=self.colors["muted"],
            wraplength=300, justify="left")
        place(self.status, padx=(17, 14), pady=(4, 6))

        self._section(panel, "COMPARISON RESULTS", place)
        self.result_box = ctk.CTkTextbox(panel, height=190, corner_radius=10, wrap="none",
                                         fg_color=self.colors["surface_alt"],
                                         text_color=self.colors["text"],
                                         font=("Consolas", 10))
        place(self.result_box, pady=(3, 6))
        self._set_text(self.result_box, "Press COMPARE ALL to run every algorithm\n"
                                        "on this array and target.")

        info = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=11)
        place(info, pady=(3, 7))
        ctk.CTkLabel(info, text="COMPLEXITY REFERENCE", font=("Inter", 9, "bold"),
                     text_color=self.colors["secondary"]).pack(anchor="w", padx=12, pady=(8, 3))
        table = "\n".join(f"{name[:22].ljust(22)} {time}" for name, (time, _s, _d) in INFO.items())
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
    def _snapshot(self):
        self.history.append(tuple(self.data))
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

    def _delay(self):
        speed = int(round(self.speed_slider.get()))
        return max(120, 1500 - speed * 270)

    def _read_target(self):
        raw = self.target_entry.get().strip()
        if not raw:
            self._status("Enter the target value first (or click a bar).", self.colors["danger"])
            return None
        try:
            target = int(raw)
        except ValueError:
            self._status(f"'{raw}' is not a whole number.", self.colors["danger"])
            return None
        return target

    def _parse_value(self, raw):
        try:
            value = int(raw)
        except ValueError:
            return None
        return value if 0 <= value <= self.VALUE_LIMIT else None

    def _on_algorithm_change(self, name):
        time, space, idea = INFO[name]
        needs = "needs a SORTED array" if ALGORITHMS[name][1] else "works on any array"
        self.algo_info.configure(
            text=f"{idea}\nTime: {time}   •   Space: {space}   •   {needs}.")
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

    # --------------------------- array operations -----------------------
    def set_array(self):
        self.stop_animation()
        raw = self.array_entry.get().strip().replace(",", " ")
        if not raw:
            self._status("Type some values first, for example: 5, 12, 18, 27", self.colors["danger"])
            return
        values = []
        for part in raw.split():
            value = self._parse_value(part)
            if value is None:
                self._status(f"'{part}' is not allowed. Use whole numbers from 0 to {self.VALUE_LIMIT}.",
                             self.colors["danger"])
                return
            values.append(value)
        if len(values) > self.MAX_SIZE:
            self._status(f"Too many values: the maximum is {self.MAX_SIZE}.", self.colors["danger"])
            return
        self._snapshot()
        self.data = values
        self.array_entry.delete(0, "end")
        self._log(f"SET array ({len(values)} values)")
        self._refresh_view()
        note = "" if is_sorted(values) else " It is NOT sorted, so only Linear Search will work until you press Sort."
        self._status(f"Array set with {len(values)} value(s).{note}", self.colors["secondary"])
        self._speak("Array updated.")

    def random_array(self, sort):
        self.stop_animation()
        count = random.randint(10, min(16, self.MAX_SIZE))
        values = random.sample(range(1, 100), count)
        if sort:
            values.sort()
        self._snapshot()
        self.data = values
        self._log(f"RANDOM {'sorted ' if sort else ''}array of {count}")
        self._refresh_view()
        self._status(f"Random {'sorted ' if sort else ''}array created ({count} values).",
                     self.colors["secondary"])
        self._speak("Random array created.")

    def sort_array(self):
        self.stop_animation()
        if not self.data:
            self._status("The array is empty.", self.colors["warning"])
            return
        if is_sorted(self.data):
            self._status("The array is already sorted.", self.colors["secondary"])
            return
        self._snapshot()
        self.data.sort()
        self._log("SORT array")
        self._refresh_view()
        self._status("Array sorted in ascending order. Every algorithm can be used now.",
                     self.colors["secondary"])
        self._speak("Array sorted.")

    def shuffle_array(self):
        self.stop_animation()
        if len(self.data) < 2:
            self._status("Add at least two values first.", self.colors["warning"])
            return
        self._snapshot()
        random.shuffle(self.data)
        self._log("SHUFFLE array")
        self._refresh_view()
        self._status("Array shuffled. Only Linear Search works on an unsorted array.",
                     self.colors["warning"])

    def add_value(self):
        self.stop_animation()
        value = self._parse_value(self.value_entry.get().strip())
        if value is None:
            self._status(f"Enter one whole number from 0 to {self.VALUE_LIMIT}.", self.colors["danger"])
            return
        if len(self.data) >= self.MAX_SIZE:
            self._status(f"ARRAY FULL: the maximum is {self.MAX_SIZE} values.", self.colors["danger"])
            return
        self._snapshot()
        self.data.append(value)
        self.value_entry.delete(0, "end")
        self._log(f"ADD {value}")
        self._refresh_view()
        self._status(f"{value} added at the end (index {len(self.data) - 1})."
                     + ("" if is_sorted(self.data) else " The array is no longer sorted."),
                     self.colors["secondary"])

    def remove_value(self):
        self.stop_animation()
        value = self._parse_value(self.value_entry.get().strip())
        if value is None:
            self._status("Enter the value you want to remove.", self.colors["danger"])
            return
        if value not in self.data:
            self._status(f"{value} is not in the array.", self.colors["warning"])
            return
        self._snapshot()
        self.data.remove(value)
        self.value_entry.delete(0, "end")
        self._log(f"REMOVE {value}")
        self._refresh_view()
        self._status(f"{value} removed (first occurrence).", self.colors["secondary"])

    def undo(self):
        self.stop_animation()
        if not self.history:
            self._status("There is no operation to undo.", self.colors["warning"])
            return
        self.redo_history.append(tuple(self.data))
        self.data = list(self.history.pop())
        self._refresh_view()
        self._status("Last operation undone.", self.colors["secondary"])

    def redo(self):
        self.stop_animation()
        if not self.redo_history:
            self._status("There is no operation to redo.", self.colors["warning"])
            return
        self.history.append(tuple(self.data))
        self.data = list(self.redo_history.pop())
        self._refresh_view()
        self._status("Operation restored.", self.colors["secondary"])

    def _on_click(self, event):
        """Clicking a bar copies its value into the target box."""
        try:
            if (self.view_mode != "array" or event.inaxes is not self.ax
                    or event.xdata is None or self.pending_commit):
                return
            index = int(round(event.xdata))
            if 0 <= index < len(self.data):
                self.target_entry.delete(0, "end")
                self.target_entry.insert(0, str(self.data[index]))
                self._status(f"Target set to {self.data[index]} (index {index}). Press SEARCH.",
                             self.colors["secondary"])
        except Exception:
            pass

    # ------------------------------ searching ---------------------------
    def _prepare(self, name, need_sorted):
        """Validate the array / target. Returns the target or None."""
        if not self.data:
            self._status("The array is empty. Set some values first.", self.colors["warning"])
            return None
        target = self._read_target()
        if target is None:
            return None
        if need_sorted and not is_sorted(self.data):
            if messagebox.askyesno(
                    "Sorted array required",
                    f"{name} needs a sorted array, but the array is not sorted.\n\nSort it now?"):
                self._snapshot()
                self.data.sort()
                self._log("SORT array (auto)")
                self._refresh_view()
            else:
                self._status(f"{name} needs a sorted array. Press Sort first.", self.colors["warning"])
                return None
        return target

    def run_search(self):
        self.stop_animation()
        name = self.algo_menu.get()
        function, need_sorted = ALGORITHMS[name]
        target = self._prepare(name, need_sorted)
        if target is None:
            return
        self.view_mode = "array"
        data = list(self.data)
        index, trace = function(data, target)
        frames = trace.frames
        self.target_value.configure(text=str(target))
        self.result_value.configure(text="…", text_color=self.colors["muted"])
        self.probe_value.configure(text="0")
        self._set_text(self.result_box, "Searching …")

        def commit():
            self._show_frame(frames[-1], target, name)
            self.probe_value.configure(text=str(trace.count))
            if index >= 0:
                self.result_value.configure(text=f"index {index}", text_color=self.colors["secondary"])
                self.sequence_label.configure(
                    text=f"{name.upper()}:  {target} found at index {index} after {trace.count} comparison(s)")
                self._status(f"FOUND {target} at index {index} using {trace.count} comparison(s).",
                             self.colors["secondary"])
                self._speak(f"Found {target} at index {index} after {trace.count} comparisons.")
            else:
                self.result_value.configure(text="not found", text_color=self.colors["danger"])
                self.sequence_label.configure(
                    text=f"{name.upper()}:  {target} is not in the array ({trace.count} comparison(s))")
                self._status(f"{target} is NOT in the array ({trace.count} comparison(s)).",
                             self.colors["warning"])
                self._speak(f"{target} was not found.")
            self._log(f"{name}: target {target} -> "
                      f"{'index ' + str(index) if index >= 0 else 'not found'}, {trace.count} comparisons")
            self._set_text(self.result_box,
                           f"Algorithm : {name}\nTarget    : {target}\n"
                           f"Result    : {'index ' + str(index) if index >= 0 else 'not found'}\n"
                           f"Comparisons: {trace.count}\nArray size : {len(data)}")

        self._run_animation(frames, commit, target, name)

    def compare_all(self):
        self.stop_animation()
        if not self.data:
            self._status("The array is empty. Set some values first.", self.colors["warning"])
            return
        target = self._read_target()
        if target is None:
            return
        if not is_sorted(self.data):
            if messagebox.askyesno(
                    "Sorted array required",
                    "Most algorithms need a sorted array, but the array is not sorted.\n\n"
                    "Sort it now so all of them can be compared?"):
                self._snapshot()
                self.data.sort()
                self._log("SORT array (auto)")
                self._refresh_view()
            else:
                self._status("Compare All needs a sorted array. Press Sort first.", self.colors["warning"])
                return
        data = list(self.data)
        results = []
        for name, (function, _need) in ALGORITHMS.items():
            index, trace = function(data, target)
            results.append({"name": name, "index": index, "probes": trace.count})
        self.view_mode = "compare"
        best = min(item["probes"] for item in results)
        winners = [item["name"] for item in results if item["probes"] == best]
        lines = [f"Target {target} in a sorted array of {len(data)} values", "",
                 "Algorithm                   Result    Comparisons", "-" * 52]
        for item in sorted(results, key=lambda r: (r["probes"], r["name"])):
            outcome = f"idx {item['index']}" if item["index"] >= 0 else "none"
            mark = "  ◀ fewest" if item["probes"] == best else ""
            lines.append(f"{item['name'][:26].ljust(27)} {outcome.ljust(9)} {str(item['probes']).rjust(4)}{mark}")
        self._set_text(self.result_box, "\n".join(lines))
        self.target_value.configure(text=str(target))
        self.probe_value.configure(text="—")
        found = any(item["index"] >= 0 for item in results)
        self.result_value.configure(text="found" if found else "not found",
                                    text_color=self.colors["secondary"] if found else self.colors["danger"])
        self._render_compare(results, target, len(data))
        self.mode_text.configure(text="VIEW: COMPARISON CHART")
        self.sequence_label.configure(text="FEWEST COMPARISONS:  " + ", ".join(winners)
                                      + f"  ({best})")
        self._log(f"COMPARE ALL for {target}: best = {', '.join(winners)} ({best})")
        self._status(f"Comparison finished. Fewest comparisons ({best}): {', '.join(winners)}.",
                     self.colors["secondary"])
        self._speak(f"Comparison finished. {winners[0]} used the fewest comparisons.")

    # ----------------------------- Animation ----------------------------
    def _run_animation(self, frames, commit, target, name):
        """Play frames one by one, then run `commit` (which shows the result)."""
        if not frames or not self.animate_switch.get():
            commit()
            return
        self.anim_frames = frames
        self.anim_index = 0
        self.pending_commit = commit
        self._animation_tick(target, name)

    def _animation_tick(self, target, name):
        self.animation_job = None
        if self.anim_index < len(self.anim_frames):
            frame = self.anim_frames[self.anim_index]
            self.anim_index += 1
            self._show_frame(frame, target, name)
            self._status(f"Step {self.anim_index}/{len(self.anim_frames)}: {frame['msg']}",
                         self.colors["warning"])
            self.animation_job = self.after(self._delay(), self._animation_tick, target, name)
            return
        commit = self.pending_commit
        self.pending_commit = None
        self.anim_frames = []
        if commit:
            commit()

    def _show_frame(self, frame, target, name):
        self._render_array(frame["roles"], frame["pointers"], target)
        self.probe_value.configure(text=str(frame["count"]))
        self._set_code(name, frame["line"])

    def stop_animation(self, commit=True):
        """Stop playing. A pending search result is shown instantly."""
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
        self._speak("AlgoVision search voice assistant is on.")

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
            print(f"[SearchVisualizer] Voice error: {error}")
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
    def _refresh_view(self):
        """Redraw the plain array and update the statistics."""
        self.view_mode = "array"
        self._render_array()
        count = len(self.data)
        sorted_now = is_sorted(self.data)
        self.stats.configure(
            text=f"● SEARCH LAB   |   {count}/{self.MAX_SIZE} values   |   "
                 + ("sorted" if sorted_now else "unsorted"))
        self.mode_text.configure(text="VIEW: ARRAY")
        self.size_value.configure(text=str(count))
        self.sorted_value.configure(
            text="YES" if sorted_now else "NO",
            text_color=self.colors["secondary"] if sorted_now else self.colors["warning"])
        self.probe_value.configure(text="0")
        self.result_value.configure(text="—", text_color=self.colors["text"])
        self.sequence_label.configure(
            text="Click a bar to use it as the target, then press SEARCH." if count else "")

    def _pointer_color(self, name):
        colors = self.colors
        if name in ("L", "low", "prev"):
            return colors["secondary"]
        if name in ("H", "high"):
            return colors["danger"]
        return colors["warning"]

    def _role_color(self, role):
        colors = self.colors
        return {"current": colors["warning"], "found": colors["secondary"],
                "checked": colors["accent"], "jump": "#38BDF8",
                "dim": colors["primary"]}.get(role, colors["primary"])

    def _render_array(self, roles=None, pointers=None, target=None):
        """Draw the array as bars. roles: {index: role}, pointers: [(name, index)]."""
        colors = self.colors
        roles = roles or {}
        pointers = pointers or []
        data = self.data
        self.ax.clear()
        self.ax.set_facecolor(colors["surface"])
        self.fig.patch.set_facecolor(colors["surface"])
        self.ax.axis("off")
        if not data:
            self.ax.set_xlim(0, 1)
            self.ax.set_ylim(0, 1)
            self.ax.text(0.5, 0.56, "The array is empty", ha="center", va="center",
                         color=colors["text"], fontsize=15, fontweight="bold")
            self.ax.text(0.5, 0.46, "Type some values and press Set Array, or press Random Array.",
                         ha="center", va="center", color=colors["muted"], fontsize=10)
            self.canvas.draw_idle()
            return

        count = len(data)
        top = max(max(data), 1)
        self.ax.set_xlim(-0.8, count - 0.2)
        self.ax.set_ylim(-top * 0.36, top * 1.25)
        heights = [max(value, top * 0.035) for value in data]
        faces, edges, widths = [], [], []
        for index in range(count):
            role = roles.get(index)
            alpha = 0.22 if role == "dim" else 0.95
            faces.append(to_rgba(self._role_color(role), alpha))
            strong = role in ("current", "found")
            edges.append("#FFFFFF" if strong else to_rgba(self._role_color(role), alpha))
            widths.append(2.2 if strong else 0.8)
        self.ax.bar(range(count), heights, width=0.74, color=faces,
                    edgecolor=edges, linewidth=widths, zorder=2)

        if target is not None and 0 <= target <= top * 1.2:
            self.ax.axhline(target, color=colors["warning"], linestyle="--",
                            linewidth=1.4, alpha=0.65, zorder=1)
            self.ax.text(count - 0.25, target + top * 0.015, f"target = {target}",
                         ha="right", va="bottom", color=colors["warning"],
                         fontsize=9, fontweight="bold")

        value_size = 10 if count <= 14 else 8 if count <= 20 else 7
        for index, value in enumerate(data):
            role = roles.get(index)
            self.ax.text(index, heights[index] + top * 0.025, str(value), ha="center",
                         va="bottom", fontsize=value_size, fontweight="bold", zorder=4,
                         color=(colors["muted"] if role == "dim"
                                else self._role_color(role) if role in ("current", "found", "jump")
                                else colors["text"]))
            self.ax.text(index, -top * 0.055, str(index), ha="center", va="top",
                         fontsize=8, color=colors["muted"], zorder=3)

        grouped = {}
        for name, index in pointers:
            if 0 <= index < count:
                grouped.setdefault(index, []).append(name)
        for index, names in grouped.items():
            self.ax.text(index, -top * 0.135, "▲\n" + "/".join(names), ha="center", va="top",
                         fontsize=9, fontweight="bold", zorder=5,
                         color=self._pointer_color(names[0]))
        self.canvas.draw_idle()

    def _render_compare(self, results, target, size):
        """Horizontal bar chart: number of comparisons of every algorithm."""
        colors = self.colors
        self.ax.clear()
        self.ax.set_facecolor(colors["surface"])
        self.fig.patch.set_facecolor(colors["surface"])
        self.ax.axis("off")
        ordered = sorted(results, key=lambda item: (item["probes"], item["name"]))
        biggest = max(item["probes"] for item in ordered) or 1
        best = ordered[0]["probes"]
        rows = len(ordered)
        self.ax.set_xlim(-biggest * 0.62, biggest * 1.25)
        self.ax.set_ylim(-0.9, rows + 0.7)
        self.ax.text(biggest * 0.3, rows + 0.25,
                     f"COMPARISONS NEEDED  •  target {target}  •  sorted array of {size}",
                     ha="center", va="center", color=colors["text"], fontsize=11, fontweight="bold")
        for row, item in enumerate(ordered):
            y = rows - 1 - row
            color = colors["secondary"] if item["probes"] == best else colors["primary"]
            width = max(item["probes"], biggest * 0.012)
            self.ax.barh(y, width, height=0.62, color=to_rgba(color, 0.95), zorder=2)
            self.ax.text(-biggest * 0.02, y, item["name"], ha="right", va="center",
                         color=colors["text"], fontsize=9, fontweight="bold")
            outcome = f"index {item['index']}" if item["index"] >= 0 else "not found"
            self.ax.text(width + biggest * 0.02, y, f"{item['probes']}   ({outcome})",
                         ha="left", va="center", color=colors["muted"] if color == colors["primary"]
                         else colors["secondary"], fontsize=9, fontweight="bold")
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
    root.title("AlgoVision — Searching Lab")
    root.geometry("1500x920")
    app = SearchVisualizer(root)
    app.pack(fill="both", expand=True, padx=8, pady=8)
    root.mainloop()
