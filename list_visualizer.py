"""
NEXORA — List / Array Visualizer
Professional interactive array laboratory.

Dependencies:
    customtkinter
    matplotlib
    numpy
    pyttsx3 (optional, for voice announcements)
"""

import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
import threading
import queue
import time
import statistics

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg


# Optional voice engine
try:
    import pyttsx3
    VOICE_AVAILABLE = True
except ImportError:
    pyttsx3 = None
    VOICE_AVAILABLE = False


class VoiceAssistant:
    """Speaks announcements without blocking the GUI."""

    def __init__(self):
        self.enabled = True
        self.messages = queue.Queue()
        self.worker = None

        if VOICE_AVAILABLE:
            self.worker = threading.Thread(
                target=self._speech_worker,
                daemon=True
            )
            self.worker.start()

    def _speech_worker(self):
        try:
            engine = pyttsx3.init()
            engine.setProperty("rate", 165)
            engine.setProperty("volume", 0.9)

            while True:
                message = self.messages.get()
                if message is None:
                    break

                try:
                    engine.say(message)
                    engine.runAndWait()
                except Exception:
                    pass

        except Exception:
            pass

    def speak(self, message):
        if self.enabled and VOICE_AVAILABLE:
            self.messages.put(message)

    def stop(self):
        self.enabled = False
        if VOICE_AVAILABLE:
            self.messages.put(None)


class ArrayVisualizer(ctk.CTkFrame):
    """
    Reusable Array Visualizer page.

    Usage:
        page = ArrayVisualizer(parent)
        page.pack(fill="both", expand=True)
    """

    def __init__(self, parent, colors=None, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)

        self.colors = colors or {
            "background": "#F5F7FC",
            "surface": "#FFFFFF",
            "surface_alt": "#F0F4FA",
            "primary": "#4968F5",
            "accent": "#11B8C5",
            "text": "#17233C",
            "text_secondary": "#53627C",
            "muted": "#8793A8",
            "border": "#E4EAF3",
            "success": "#16A36A",
            "warning": "#E6A23C",
            "danger": "#E05260",
        }

        self.array = [12, 7, 25, 4, 18]
        self.operation_count = 0
        self.voice = VoiceAssistant()
        self.last_result = "Ready — choose an operation."

        self._build_interface()
        self._refresh_all()

    # ------------------------------------------------
    # UI HELPERS
    # ------------------------------------------------

    def _label(self, parent, text, size=13, bold=False, color=None):
        return ctk.CTkLabel(
            parent,
            text=text,
            font=("Segoe UI", size, "bold" if bold else "normal"),
            text_color=color or self.colors["text"]
        )

    def _card(self, parent, **kwargs):
        return ctk.CTkFrame(
            parent,
            fg_color=self.colors["surface"],
            corner_radius=16,
            border_width=1,
            border_color=self.colors["border"],
            **kwargs
        )

    def _entry(self, parent, placeholder, width=130):
        return ctk.CTkEntry(
            parent,
            placeholder_text=placeholder,
            width=width,
            height=36,
            corner_radius=9,
            border_color=self.colors["border"]
        )

    def _button(self, parent, text, command, color=None):
        return ctk.CTkButton(
            parent,
            text=text,
            command=command,
            height=36,
            corner_radius=9,
            fg_color=color or self.colors["primary"],
            hover_color=self.colors["primary"],
            font=("Segoe UI", 12, "bold")
        )

    def _build_interface(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 8))

        title_area = ctk.CTkFrame(header, fg_color="transparent")
        title_area.pack(side="left", fill="x", expand=True)

        self._label(
            title_area, "List / Array Laboratory",
            26, True
        ).pack(anchor="w")

        self._label(
            title_area,
            "Explore, manipulate and visualize array data structures",
            12, color=self.colors["muted"]
        ).pack(anchor="w", pady=(4, 0))

        self.voice_button = self._button(
            header, "🔊 Voice ON", self._toggle_voice,
            self.colors["accent"]
        )
        self.voice_button.pack(side="right", padx=5)

        # Statistics
        stats = ctk.CTkFrame(self, fg_color="transparent")
        stats.grid(row=1, column=0, sticky="ew", padx=18, pady=10)

        for i in range(4):
            stats.grid_columnconfigure(i, weight=1)

        self.stat_labels = {}
        stat_items = [
            ("size", "ARRAY SIZE", "0"),
            ("minimum", "MINIMUM", "—"),
            ("maximum", "MAXIMUM", "—"),
            ("average", "AVERAGE", "—"),
        ]

        for i, (key, heading, value) in enumerate(stat_items):
            card = self._card(stats)
            card.grid(
                row=0, column=i, sticky="ew",
                padx=6, pady=4
            )

            self._label(
                card, heading, 10, True,
                self.colors["muted"]
            ).pack(anchor="w", padx=14, pady=(12, 3))

            value_label = self._label(card, value, 23, True)
            value_label.pack(anchor="w", padx=14, pady=(0, 12))
            self.stat_labels[key] = value_label

        # Main workspace
        workspace = ctk.CTkFrame(self, fg_color="transparent")
        workspace.grid(
            row=2, column=0, sticky="nsew",
            padx=18, pady=(4, 18)
        )

        workspace.grid_columnconfigure(0, weight=3)
        workspace.grid_columnconfigure(1, weight=2)
        workspace.grid_rowconfigure(0, weight=1)

        self._build_visual_panel(workspace)
        self._build_control_panel(workspace)

    # ------------------------------------------------
    # VISUALIZATION PANEL
    # ------------------------------------------------

    def _build_visual_panel(self, parent):
        panel = self._card(parent)
        panel.grid(
            row=0, column=0, sticky="nsew",
            padx=6, pady=5
        )

        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=1)

        self._label(
            panel, "Array Visualization", 17, True
        ).grid(row=0, column=0, sticky="w", padx=18, pady=16)

        self.figure = Figure(figsize=(6, 3.5), dpi=100)
        self.figure.patch.set_facecolor(self.colors["surface"])

        self.ax = self.figure.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(
            self.figure, master=panel
        )
        self.canvas.get_tk_widget().grid(
            row=1, column=0, sticky="nsew",
            padx=12, pady=8
        )

        # Array cells
        self.cell_frame = ctk.CTkFrame(
            panel, fg_color="transparent"
        )
        self.cell_frame.grid(
            row=2, column=0, sticky="ew",
            padx=12, pady=12
        )

        self.status_label = self._label(
            panel, self.last_result, 12,
            color=self.colors["text_secondary"]
        )
        self.status_label.grid(
            row=3, column=0, sticky="w",
            padx=18, pady=(4, 14)
        )

    def _draw_chart(self, highlight=None):
        self.ax.clear()
        self.ax.set_facecolor(self.colors["surface"])

        if self.array:
            positions = list(range(len(self.array)))
            bars = self.ax.bar(
                positions,
                self.array,
                width=0.62,
                color="#4968F5",
                edgecolor="#3453E0",
                linewidth=0.8
            )

            if highlight is not None and 0 <= highlight < len(bars):
                bars[highlight].set_color("#11B8C5")

            self.ax.set_xticks(positions)
            self.ax.set_xticklabels(
                [str(i) for i in positions],
                color=self.colors["text_secondary"]
            )

            for i, value in enumerate(self.array):
                self.ax.text(
                    i, value, str(value),
                    ha="center", va="bottom",
                    fontsize=9,
                    color=self.colors["text"]
                )

            self.ax.set_ylim(
                bottom=0,
                top=max(self.array) * 1.25 + 1
            )
        else:
            self.ax.text(
                0.5, 0.5, "Array is empty",
                ha="center", va="center",
                transform=self.ax.transAxes,
                fontsize=14,
                color=self.colors["muted"]
            )
            self.ax.set_xticks([])
            self.ax.set_yticks([])

        self.ax.set_xlabel(
            "Array Index",
            color=self.colors["text_secondary"]
        )
        self.ax.set_ylabel(
            "Element Value",
            color=self.colors["text_secondary"]
        )
        self.ax.grid(
            axis="y", alpha=0.2,
            linestyle="--"
        )
        self.ax.spines["top"].set_visible(False)
        self.ax.spines["right"].set_visible(False)

        self.figure.tight_layout()
        self.canvas.draw_idle()

    def _draw_cells(self, highlight=None):
        for widget in self.cell_frame.winfo_children():
            widget.destroy()

        if not self.array:
            self._label(
                self.cell_frame,
                "No elements — add a value to begin.",
                12, color=self.colors["muted"]
            ).pack(pady=12)
            return

        for index, value in enumerate(self.array):
            selected = index == highlight

            cell = ctk.CTkFrame(
                self.cell_frame,
                width=58,
                height=62,
                corner_radius=10,
                fg_color=(
                    self.colors["accent"]
                    if selected else self.colors["surface_alt"]
                ),
                border_width=1,
                border_color=self.colors["border"]
            )
            cell.pack(side="left", padx=3, pady=4)
            cell.pack_propagate(False)

            ctk.CTkLabel(
                cell,
                text=str(value),
                font=("Segoe UI", 15, "bold"),
                text_color=(
                    "#FFFFFF" if selected
                    else self.colors["text"]
                )
            ).pack(expand=True)

            ctk.CTkLabel(
                cell,
                text=f"Index {index}",
                font=("Segoe UI", 9),
                text_color=(
                    "#FFFFFF" if selected
                    else self.colors["muted"]
                )
            ).pack(pady=(0, 5))

    # ------------------------------------------------
    # CONTROL PANEL
    # ------------------------------------------------

    def _build_control_panel(self, parent):
        panel = self._card(parent)
        panel.grid(
            row=0, column=1, sticky="nsew",
            padx=6, pady=5
        )

        self._label(
            panel, "Operations Center", 17, True
        ).pack(anchor="w", padx=16, pady=(16, 10))

        scroll = ctk.CTkScrollableFrame(
            panel,
            fg_color="transparent"
        )
        scroll.pack(fill="both", expand=True, padx=10, pady=5)

        # Add
        self._section_title(scroll, "ADD ELEMENT")
        self.add_value = self._entry(scroll, "Enter value")
        self.add_value.pack(fill="x", padx=5, pady=4)

        self._button(
            scroll, "＋ Append to End",
            self.append_element
        ).pack(fill="x", padx=5, pady=3)

        self.insert_index = self._entry(scroll, "Insert index")
        self.insert_index.pack(fill="x", padx=5, pady=3)

        self.insert_value = self._entry(scroll, "New value")
        self.insert_value.pack(fill="x", padx=5, pady=3)

        self._button(
            scroll, "Insert at Index",
            self.insert_element,
            self.colors["accent"]
        ).pack(fill="x", padx=5, pady=3)

        # Update
        self._section_title(scroll, "UPDATE ELEMENT")
        self.update_index = self._entry(scroll, "Index")
        self.update_index.pack(fill="x", padx=5, pady=3)

        self.update_value = self._entry(scroll, "New value")
        self.update_value.pack(fill="x", padx=5, pady=3)

        self._button(
            scroll, "Update Element",
            self.update_element
        ).pack(fill="x", padx=5, pady=3)

        # Remove
        self._section_title(scroll, "REMOVE ELEMENT")
        self.remove_value = self._entry(scroll, "Value to remove")
        self.remove_value.pack(fill="x", padx=5, pady=3)

        self._button(
            scroll, "Remove First Matching Value",
            self.remove_element,
            self.colors["danger"]
        ).pack(fill="x", padx=5, pady=3)

        self.remove_index = self._entry(scroll, "Index to remove")
        self.remove_index.pack(fill="x", padx=5, pady=3)

        self._button(
            scroll, "Remove by Index",
            self.remove_by_index,
            self.colors["danger"]
        ).pack(fill="x", padx=5, pady=3)

        self._button(
            scroll, "Pop Last Element",
            self.pop_element,
            self.colors["warning"]
        ).pack(fill="x", padx=5, pady=3)

        # Search and analysis
        self._section_title(scroll, "SEARCH & ANALYZE")
        self.search_value = self._entry(scroll, "Search value")
        self.search_value.pack(fill="x", padx=5, pady=3)

        self._button(
            scroll, "Linear Search",
            self.search_element
        ).pack(fill="x", padx=5, pady=3)

        self._button(
            scroll, "Count Occurrences",
            self.count_element
        ).pack(fill="x", padx=5, pady=3)

        # Transformations
        self._section_title(scroll, "TRANSFORM ARRAY")

        self._button(
            scroll, "Sort Ascending",
            lambda: self.sort_array(False)
        ).pack(fill="x", padx=5, pady=3)

        self._button(
            scroll, "Sort Descending",
            lambda: self.sort_array(True)
        ).pack(fill="x", padx=5, pady=3)

        self._button(
            scroll, "Reverse Array",
            self.reverse_array
        ).pack(fill="x", padx=5, pady=3)

        self._button(
            scroll, "Clear Array",
            self.clear_array,
            self.colors["danger"]
        ).pack(fill="x", padx=5, pady=3)

        self._button(
            scroll, "Load Sample Array",
            self.load_sample
        ).pack(fill="x", padx=5, pady=(3, 12))

    def _section_title(self, parent, text):
        self._label(
            parent, text, 10, True,
            self.colors["muted"]
        ).pack(anchor="w", padx=7, pady=(14, 5))

    # ------------------------------------------------
    # CORE HELPERS
    # ------------------------------------------------

    def _read_integer(self, entry, field_name):
        raw = entry.get().strip()

        if not raw:
            raise ValueError(f"Please enter {field_name}.")

        try:
            return int(raw)
        except ValueError:
            raise ValueError(
                f"{field_name} must be a whole number."
            )

    def _record(self, message, voice_message=None, highlight=None):
        self.operation_count += 1
        self.last_result = message
        self.status_label.configure(text=message)

        self._refresh_all(highlight)
        self.voice.speak(voice_message or message)

    def _refresh_all(self, highlight=None):
        self.stat_labels["size"].configure(
            text=str(len(self.array))
        )

        if self.array:
            self.stat_labels["minimum"].configure(
                text=str(min(self.array))
            )
            self.stat_labels["maximum"].configure(
                text=str(max(self.array))
            )
            self.stat_labels["average"].configure(
                text=f"{statistics.mean(self.array):.2f}"
            )
        else:
            for key in ("minimum", "maximum", "average"):
                self.stat_labels[key].configure(text="—")

        self._draw_chart(highlight)
        self._draw_cells(highlight)

    def _show_error(self, error):
        self.status_label.configure(
            text=f"Error: {error}",
            text_color=self.colors["danger"]
        )
        self.voice.speak(str(error))
        messagebox.showerror("Array Operation", str(error))

    # ------------------------------------------------
    # ARRAY OPERATIONS
    # ------------------------------------------------

    def append_element(self):
        try:
            value = self._read_integer(
                self.add_value, "a value"
            )
            self.array.append(value)
            self.add_value.delete(0, "end")

            self._record(
                f"Added {value} at index {len(self.array) - 1}.",
                f"Element {value} added successfully."
            )
        except ValueError as error:
            self._show_error(error)

    def insert_element(self):
        try:
            index = self._read_integer(
                self.insert_index, "an index"
            )
            value = self._read_integer(
                self.insert_value, "a value"
            )

            if not 0 <= index <= len(self.array):
                raise ValueError(
                    f"Index must be between 0 and {len(self.array)}."
                )

            self.array.insert(index, value)
            self._record(
                f"Inserted {value} at index {index}.",
                f"Element inserted successfully at index {index}."
            )
        except ValueError as error:
            self._show_error(error)

    def update_element(self):
        try:
            index = self._read_integer(
                self.update_index, "an index"
            )
            value = self._read_integer(
                self.update_value, "a new value"
            )

            if not 0 <= index < len(self.array):
                raise ValueError("Index does not exist.")

            old_value = self.array[index]
            self.array[index] = value

            self._record(
                f"Updated index {index}: {old_value} → {value}.",
                "Array element updated successfully.",
                index
            )
        except ValueError as error:
            self._show_error(error)

    def remove_element(self):
        try:
            value = self._read_integer(
                self.remove_value, "a value"
            )

            if value not in self.array:
                raise ValueError("Value was not found.")

            self.array.remove(value)
            self._record(
                f"Removed first occurrence of {value}.",
                f"Element {value} removed successfully."
            )
        except ValueError as error:
            self._show_error(error)

    def remove_by_index(self):
        try:
            index = self._read_integer(
                self.remove_index, "an index"
            )

            if not 0 <= index < len(self.array):
                raise ValueError("Index does not exist.")

            removed = self.array.pop(index)
            self._record(
                f"Removed {removed} from index {index}.",
                "Element removed successfully."
            )
        except ValueError as error:
            self._show_error(error)

    def pop_element(self):
        if not self.array:
            self._show_error("Array is already empty.")
            return

        removed = self.array.pop()
        self._record(
            f"Popped last element: {removed}.",
            f"Last element {removed} removed successfully."
        )

    def search_element(self):
        try:
            value = self._read_integer(
                self.search_value, "a search value"
            )

            start = time.perf_counter()
            index = -1

            for i, item in enumerate(self.array):
                if item == value:
                    index = i
                    break

            elapsed = (time.perf_counter() - start) * 1000

            if index == -1:
                self._record(
                    f"{value} was not found. ({elapsed:.4f} ms)",
                    "Element not found in the array."
                )
            else:
                self._record(
                    f"Found {value} at index {index}. "
                    f"Time: {elapsed:.4f} ms",
                    f"Element found at index {index}.",
                    index
                )
        except ValueError as error:
            self._show_error(error)

    def count_element(self):
        try:
            value = self._read_integer(
                self.search_value, "a value"
            )
            total = self.array.count(value)

            self._record(
                f"{value} appears {total} time(s).",
                f"The value occurs {total} times."
            )
        except ValueError as error:
            self._show_error(error)

    def sort_array(self, descending=False):
        if not self.array:
            self._show_error("There are no elements to sort.")
            return

        self.array.sort(reverse=descending)
        direction = "descending" if descending else "ascending"

        self._record(
            f"Array sorted in {direction} order.",
            f"Array sorted in {direction} order."
        )

    def reverse_array(self):
        if not self.array:
            self._show_error("Array is empty.")
            return

        self.array.reverse()
        self._record(
            "Array reversed successfully.",
            "Array reversed successfully."
        )

    def clear_array(self):
        if not self.array:
            self._show_error("Array is already empty.")
            return

        confirmed = messagebox.askyesno(
            "Confirm Clear",
            "Are you sure you want to clear the entire array?"
        )

        if confirmed:
            self.array.clear()
            self._record(
                "All array elements cleared.",
                "The array has been cleared."
            )

    def load_sample(self):
        self.array = [12, 7, 25, 4, 18]
        self._record(
            "Sample array loaded successfully.",
            "Sample array loaded successfully."
        )

    # ------------------------------------------------
    # VOICE CONTROL
    # ------------------------------------------------

    def _toggle_voice(self):
        self.voice.enabled = not self.voice.enabled

        if self.voice.enabled:
            self.voice_button.configure(text="🔊 Voice ON")
            self.voice.speak("Voice announcements enabled.")
        else:
            self.voice_button.configure(text="🔇 Voice OFF")

    def destroy(self):
        self.voice.stop()
        super().destroy()
