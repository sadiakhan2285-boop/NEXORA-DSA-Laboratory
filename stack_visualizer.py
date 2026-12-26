"""AlgoVision - Stack Visualizer module.

Interactive LIFO (Last In, First Out) learning lab built with customtkinter
and matplotlib. Supports push / pop / peek, undo / redo, step animations
and optional voice announcements (pyttsx3).
"""

import queue
import threading
from tkinter import messagebox

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch

try:
    import pyttsx3
except Exception:  # pyttsx3 is optional
    pyttsx3 = None


DEFAULT_COLORS = {
    "surface": "#111C2E", "surface_alt": "#18263B",
    "primary": "#5B8DEF", "secondary": "#22C7A9",
    "text": "#F3F6FC", "muted": "#9AA9BD",
    "border": "#26364D", "danger": "#F06B78",
    "warning": "#F4B860",
}


class StackVisualizer(ctk.CTkFrame):
    """Professional Stack module for AlgoVision. Uses LIFO (Last In, First Out)."""

    MAX_HISTORY = 50
    MAX_LOG = 30
    ANIMATION_DELAY_MS = 700

    def __init__(self, parent, colors=None, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        # Merge with defaults so a partial theme dict can never raise KeyError.
        self.colors = {**DEFAULT_COLORS, **(colors or {})}
        self.capacity = 8
        self.items, self.history, self.redo_history, self.log = [], [], [], []
        self.animation_job = None
        self.animation_data = None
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
        ctk.CTkLabel(left, text="Stack Visualizer",
                     font=("Inter", 25, "bold"),
                     text_color=self.colors["text"]).pack(anchor="w", pady=(3, 2))
        ctk.CTkLabel(left, text="Last In, First Out  •  LIFO  •  Interactive learning lab",
                     font=("Inter", 11),
                     text_color=self.colors["muted"]).pack(anchor="w")
        ctk.CTkLabel(header, text=f"CAPACITY  {self.capacity}",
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
        self._small_button(toolbar, "Clear", self.clear_stack,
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
        ctk.CTkLabel(top, text="Live Stack Visualization",
                     font=("Inter", 16, "bold"),
                     text_color=self.colors["text"]).grid(row=0, column=0, sticky="w")
        self.top_text = ctk.CTkLabel(top, text="TOP → EMPTY",
                                     font=("Inter", 10, "bold"),
                                     text_color=self.colors["secondary"])
        self.top_text.grid(row=0, column=1, sticky="e")

        self.fig = Figure(figsize=(7.5, 5.2), dpi=100)
        self.fig.patch.set_facecolor(self.colors["surface"])
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=panel)
        canvas_widget = self.canvas.get_tk_widget()
        # Match the Tk widget background to the theme (default is white).
        canvas_widget.configure(bg=self.colors["surface"], highlightthickness=0)
        canvas_widget.grid(row=1, column=0, sticky="nsew", padx=10, pady=5)

        footer = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=12)
        footer.grid(row=2, column=0, sticky="ew", padx=14, pady=(5, 14))
        for i in range(3):
            footer.grid_columnconfigure(i, weight=1)
        self.size_value = self._metric(footer, "CURRENT SIZE", "0", 0)
        self.top_value = self._metric(footer, "TOP VALUE", "None", 1)
        self.free_value = self._metric(footer, "FREE SPACES", str(self.capacity), 2)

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
        panel = ctk.CTkFrame(self.content, fg_color=self.colors["surface"],
                             corner_radius=18, border_width=1,
                             border_color=self.colors["border"])
        panel.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        panel.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(panel, text="Operations Console",
                     font=("Inter", 16, "bold"),
                     text_color=self.colors["text"]).grid(
                         row=0, column=0, sticky="w", padx=17, pady=(15, 2))
        ctk.CTkLabel(panel, text="Perform operations at the TOP of the stack",
                     font=("Inter", 10), text_color=self.colors["muted"]).grid(
                         row=1, column=0, sticky="w", padx=17, pady=(0, 12))
        self.entry = ctk.CTkEntry(panel, placeholder_text="Enter value to PUSH",
                                  height=40, border_color=self.colors["border"])
        self.entry.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 9))
        self.entry.bind("<Return>", lambda _event: self.push())

        self._section(panel, "CORE OPERATIONS", 3)
        core = ctk.CTkFrame(panel, fg_color="transparent")
        core.grid(row=4, column=0, sticky="ew", padx=14, pady=3)
        core.grid_columnconfigure((0, 1), weight=1)
        self._button(core, "＋ PUSH", self.push, self.colors["primary"]).grid(
            row=0, column=0, sticky="ew", padx=3, pady=3)
        self._button(core, "− POP", self.pop, self.colors["danger"]).grid(
            row=0, column=1, sticky="ew", padx=3, pady=3)
        self._button(core, "◎ PEEK / TOP", self.peek, self.colors["secondary"]).grid(
            row=1, column=0, sticky="ew", padx=3, pady=3)
        self._button(core, "Is Empty?", self.check_empty).grid(
            row=1, column=1, sticky="ew", padx=3, pady=3)

        self._section(panel, "ANIMATION & EXAMPLES", 5)
        play = ctk.CTkFrame(panel, fg_color="transparent")
        play.grid(row=6, column=0, sticky="ew", padx=14, pady=3)
        play.grid_columnconfigure((0, 1), weight=1)
        self._button(play, "▶ Animate Push", self.animate_push).grid(
            row=0, column=0, sticky="ew", padx=3, pady=3)
        self._button(play, "▶ Animate Pop", self.animate_pop).grid(
            row=0, column=1, sticky="ew", padx=3, pady=3)
        self._button(play, "Stop Animation", self.stop_animation).grid(
            row=1, column=0, sticky="ew", padx=3, pady=3)
        self._button(play, "Load Example", self.load_sample).grid(
            row=1, column=1, sticky="ew", padx=3, pady=3)

        self._section(panel, "VOICE ASSISTANT", 7)
        voice = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=11)
        voice.grid(row=8, column=0, sticky="ew", padx=14, pady=3)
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

        self._section(panel, "STATUS", 9)
        self.status = ctk.CTkLabel(panel, text="Ready. Enter a value and press PUSH.",
                                   font=("Inter", 10), text_color=self.colors["muted"],
                                   wraplength=330, justify="left")
        self.status.grid(row=10, column=0, sticky="ew", padx=17, pady=(4, 6))

        info = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=11)
        info.grid(row=11, column=0, sticky="ew", padx=14, pady=(3, 7))
        ctk.CTkLabel(info, text="COMPLEXITY REFERENCE",
                     font=("Inter", 9, "bold"),
                     text_color=self.colors["secondary"]).pack(anchor="w", padx=12, pady=(8, 3))
        ctk.CTkLabel(
            info, text="Push: O(1) amortized  •  Pop: O(1)\n"
                       "Peek: O(1)  •  Search: O(n)\nSpace: O(n) for n elements",
            font=("Inter", 10), text_color=self.colors["muted"],
            justify="left").pack(anchor="w", padx=12, pady=(0, 8))

        self._section(panel, "RECENT OPERATIONS", 12)
        self.log_box = ctk.CTkTextbox(panel, height=85, corner_radius=10,
                                      fg_color=self.colors["surface_alt"],
                                      text_color=self.colors["muted"],
                                      font=("Consolas", 10))
        self.log_box.grid(row=13, column=0, sticky="ew", padx=14, pady=(3, 12))
        self.log_box.configure(state="disabled")

    def _section(self, parent, text, row):
        ctk.CTkLabel(parent, text=text, font=("Inter", 9, "bold"),
                     text_color=self.colors["secondary"]).grid(
                         row=row, column=0, sticky="w", padx=17, pady=(7, 0))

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

    # --------------------------- Data & operations ---------------------
    def _snapshot(self):
        self.history.append(self.items.copy())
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
        for item in reversed(self.log[-8:]):
            self.log_box.insert("end", "• " + item + "\n")
        self.log_box.configure(state="disabled")

    def push(self):
        self.stop_animation()
        value = self.entry.get().strip()
        if not value:
            self._status("Enter a value before pushing.", self.colors["danger"])
            return
        if len(self.items) >= self.capacity:
            self._status("STACK OVERFLOW: the stack is full.", self.colors["danger"])
            self._speak("Stack overflow. The stack is full.")
            return
        self._snapshot()
        self.items.append(value)
        self._log("PUSH " + value)
        self._refresh_view(True)
        self._status(f"PUSH successful. '{value}' is now at TOP.", self.colors["secondary"])
        self._speak("Pushed " + value + ". It is now the top item.")

    def pop(self):
        self.stop_animation()
        if not self.items:
            self._status("STACK UNDERFLOW: cannot pop from an empty stack.", self.colors["danger"])
            self._speak("Stack underflow. The stack is empty.")
            return
        self._snapshot()
        value = self.items.pop()
        self._log("POP " + value)
        self._refresh_view()
        self._status(f"POP successful. Removed '{value}' from TOP.", self.colors["secondary"])
        self._speak("Popped " + value + " from the stack.")

    def peek(self):
        self.stop_animation()
        if not self.items:
            self._status("Stack is empty. There is no TOP element.", self.colors["warning"])
            self._speak("The stack is empty.")
            return
        value = self.items[-1]
        self._refresh_view(True)
        self._status(f"PEEK: current TOP value is '{value}'.", self.colors["secondary"])
        self._speak("The top value is " + value)

    def check_empty(self):
        result = ("YES — the stack is empty." if not self.items
                  else "NO — the stack contains elements.")
        self._status(result, self.colors["secondary"])
        self._speak(result)

    def clear_stack(self):
        if not self.items:
            self._status("The stack is already empty.")
            return
        if messagebox.askyesno("Clear Stack", "Remove every item from the stack?"):
            self.stop_animation()
            self._snapshot()
            count = len(self.items)
            self.items.clear()
            self._log("CLEAR stack")
            self._refresh_view()
            self._status(f"Stack cleared. Removed {count} item(s).", self.colors["secondary"])
            self._speak("The stack has been cleared.")

    def load_sample(self):
        self.stop_animation()
        self._snapshot()
        self.items = ["10", "20", "30"]
        self._log("LOAD sample [10, 20, 30]")
        self._refresh_view()
        self._status("Sample loaded. 30 is the current TOP.", self.colors["secondary"])
        self._speak("Sample stack loaded. Top is 30.")

    def undo(self):
        self.stop_animation()
        if not self.history:
            self._status("There is no operation to undo.", self.colors["warning"])
            return
        self.redo_history.append(self.items.copy())
        self.items = self.history.pop()
        self._refresh_view()
        self._status("Last operation undone.", self.colors["secondary"])
        self._speak("Undo completed.")

    def redo(self):
        self.stop_animation()
        if not self.redo_history:
            self._status("There is no operation to redo.", self.colors["warning"])
            return
        self.history.append(self.items.copy())
        self.items = self.redo_history.pop()
        self._refresh_view()
        self._status("Operation restored.", self.colors["secondary"])
        self._speak("Redo completed.")

    # ----------------------------- Animation --------------------------
    def animate_push(self):
        value = self.entry.get().strip()
        if not value:
            self._status("Enter a value before animating PUSH.", self.colors["danger"])
            return
        if len(self.items) >= self.capacity:
            self._status("Cannot animate PUSH: stack is full.", self.colors["danger"])
            return
        self.stop_animation()
        self.animation_data = ("push", value, 0)
        self._animation_tick()

    def animate_pop(self):
        if not self.items:
            self._status("Cannot animate POP: stack is empty.", self.colors["danger"])
            return
        self.stop_animation()
        self.animation_data = ("pop", self.items[-1], 0)
        self._animation_tick()

    def _animation_tick(self):
        if not self.animation_data:
            return
        action, value, stage = self.animation_data
        if stage == 0:
            self._render_stack(highlight=True, preview=value if action == "push" else None)
            self._status(f"Step 1/2: locate TOP before {action.upper()}.",
                         self.colors["warning"])
            self.animation_data = (action, value, 1)
            self.animation_job = self.after(self.ANIMATION_DELAY_MS, self._animation_tick)
            return
        self._snapshot()
        if action == "push":
            self.items.append(value)
        else:
            self.items.pop()
        self._log(f"ANIMATED {action.upper()} {value}")
        self.animation_data = None
        self.animation_job = None
        self._refresh_view(True)
        self._status(f"Step 2/2: {action.upper()} completed.", self.colors["secondary"])
        self._speak(f"Animated {action} completed.")

    def stop_animation(self):
        if self.animation_job is not None:
            try:
                self.after_cancel(self.animation_job)
            except Exception:
                pass
        self.animation_job = None
        self.animation_data = None

    # ----------------------------- Voice --------------------------------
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
        self._speak("AlgoVision stack voice assistant is on.")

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
            print(f"[StackVisualizer] Voice error: {error}")
        finally:
            if engine is not None:
                try:
                    engine.stop()
                except Exception:
                    pass

    def _speak(self, phrase):
        if self.voice_enabled and self.voice_available:
            self.voice_queue.put(phrase)

    # -------------------------- Visualization --------------------------
    def _refresh_view(self, highlight=False):
        self._render_stack(highlight=highlight)
        size = len(self.items)
        self.stats.configure(
            text=f"● LIFO STRUCTURE   |   {size}/{self.capacity} items   |   "
                 f"{self.capacity - size} free")
        self.size_value.configure(text=str(size))
        self.top_value.configure(text=self.items[-1] if self.items else "None")
        self.free_value.configure(text=str(self.capacity - size))
        self.top_text.configure(
            text=f"TOP → {self.items[-1]}" if self.items else "TOP → EMPTY")

    def _render_stack(self, highlight=False, preview=None):
        self.ax.clear()
        self.ax.set_facecolor(self.colors["surface"])
        self.fig.patch.set_facecolor(self.colors["surface"])
        self.ax.axis("off")
        self.ax.set_xlim(0, 10)
        self.ax.set_ylim(0, self.capacity + 2)

        for slot in range(self.capacity):
            y = slot + 0.55
            self.ax.add_patch(FancyBboxPatch(
                (3.25, y), 3.5, 0.72,
                boxstyle="round,pad=0.04,rounding_size=0.12",
                linewidth=1, edgecolor=self.colors["border"],
                facecolor=self.colors["surface_alt"], alpha=0.75))
            self.ax.text(2.95, y + 0.36, str(slot), ha="right", va="center",
                         color=self.colors["muted"], fontsize=8)

        for index, value in enumerate(self.items):
            y = index + 0.55
            is_top = index == len(self.items) - 1
            # The TOP item is always coloured distinctly; `highlight` adds a
            # warning-coloured border for emphasis (push / peek / animation).
            face = self.colors["secondary"] if is_top else self.colors["primary"]
            edge = self.colors["warning"] if (is_top and highlight) else face
            self.ax.add_patch(FancyBboxPatch(
                (3.25, y), 3.5, 0.72,
                boxstyle="round,pad=0.04,rounding_size=0.12",
                linewidth=2 if is_top else 1.2,
                edgecolor=edge, facecolor=face, alpha=0.96))
            self.ax.text(5, y + 0.36, str(value)[:18], ha="center", va="center",
                         color="#FFFFFF", fontsize=10, fontweight="bold")
            if is_top:
                self.ax.annotate("TOP", xy=(6.9, y + 0.36),
                                 xytext=(8.0, y + 0.36),
                                 color=self.colors["warning"], fontsize=10,
                                 fontweight="bold", va="center",
                                 arrowprops=dict(arrowstyle="->",
                                                 color=self.colors["warning"], lw=1.8))

        if preview is not None:
            y = len(self.items) + 0.55
            self.ax.add_patch(FancyBboxPatch(
                (3.25, y), 3.5, 0.72,
                boxstyle="round,pad=0.04,rounding_size=0.12",
                linewidth=2, linestyle="--",
                edgecolor=self.colors["warning"],
                facecolor=self.colors["warning"], alpha=0.35))
            self.ax.text(5, y + 0.36, str(preview)[:18], ha="center", va="center",
                         color=self.colors["text"], fontsize=10, fontweight="bold")
            self.ax.text(7.1, y + 0.36, "NEW", color=self.colors["warning"],
                         fontsize=9, fontweight="bold", va="center")

        self.ax.text(5, self.capacity + 1.55, "STACK  /  LIFO",
                     ha="center", va="center", color=self.colors["text"],
                     fontsize=13, fontweight="bold")
        self.ax.text(5, 0.12, "BOTTOM", ha="center", va="center",
                     color=self.colors["muted"], fontsize=8)
        self.canvas.draw_idle()

    # ----------------------------- Lifecycle ----------------------------
    def destroy(self):
        self.stop_animation()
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
    root.title("AlgoVision — Stack Lab")
    root.geometry("1450x900")
    app = StackVisualizer(root)
    app.pack(fill="both", expand=True, padx=8, pady=8)
    root.mainloop()
