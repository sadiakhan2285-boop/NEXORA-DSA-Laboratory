import customtkinter as ctk
from tkinter import messagebox
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg


class LinkedListVisualizer(ctk.CTkFrame):
    """AlgoVision Linked List module: four linked-list variants."""

    LIST_TYPES = (
        "Singly Linked List",
        "Doubly Linked List",
        "Circular Singly Linked List",
        "Circular Doubly Linked List",
    )

    def __init__(self, parent, colors=None, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self.colors = colors or {
            "surface": "#111C2E", "surface_alt": "#18263B",
            "primary": "#5B8DEF", "secondary": "#22C7A9",
            "text": "#F3F6FC", "muted": "#9AA9BD",
            "border": "#26364D", "danger": "#F06B78",
            "warning": "#F4B860",
        }
        self.list_type = self.LIST_TYPES[0]
        self.nodes = []
        self.history = []
        self.redo_history = []
        self.animation_job = None
        self.animation_values = []
        self.animation_index = 0
        self._build_ui()
        self._refresh_all()

    # ------------------------------ UI ---------------------------------
    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self._build_header()
        self._build_toolbar()

        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=2, column=0, sticky="nsew", padx=18, pady=(4, 14))
        self.content.grid_columnconfigure(0, weight=3)
        self.content.grid_columnconfigure(1, weight=2)
        self.content.grid_rowconfigure(0, weight=1)
        self._build_visual_panel()
        self._build_control_panel()

    def _build_header(self):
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
        ctk.CTkLabel(left, text="Linked List Visualizer",
                     font=("Inter", 25, "bold"),
                     text_color=self.colors["text"]).pack(anchor="w", pady=(3, 2))
        ctk.CTkLabel(left, text="Build • Explore • Traverse • Understand pointer connections",
                     font=("Inter", 11), text_color=self.colors["muted"]).pack(anchor="w")
        self.type_menu = ctk.CTkOptionMenu(
            header, values=list(self.LIST_TYPES), command=self._change_type,
            width=245, height=38, fg_color=self.colors["primary"],
            button_color=self.colors["primary"],
            button_hover_color=self.colors["secondary"],
            dropdown_fg_color=self.colors["surface_alt"],
            dropdown_text_color=self.colors["text"],
            font=("Inter", 11, "bold"))
        self.type_menu.set(self.list_type)
        self.type_menu.grid(row=0, column=1, padx=20, pady=18, sticky="e")

    def _build_toolbar(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 8))
        bar.grid_columnconfigure(0, weight=1)
        self.stats_label = ctk.CTkLabel(
            bar, text="", font=("Inter", 11, "bold"),
            text_color=self.colors["muted"])
        self.stats_label.grid(row=0, column=0, sticky="w", padx=3)
        actions = ctk.CTkFrame(bar, fg_color="transparent")
        actions.grid(row=0, column=1, sticky="e")
        self._small_button(actions, "↶ Undo", self.undo).pack(side="left", padx=3)
        self._small_button(actions, "↷ Redo", self.redo).pack(side="left", padx=3)
        self._small_button(actions, "Reset", self.reset_list,
                           self.colors["danger"]).pack(side="left", padx=3)

    def _build_visual_panel(self):
        panel = ctk.CTkFrame(self.content, fg_color=self.colors["surface"],
                             corner_radius=18, border_width=1,
                             border_color=self.colors["border"])
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=1)
        top = ctk.CTkFrame(panel, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=18, pady=(15, 6))
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text="Structure Visualization",
                     font=("Inter", 16, "bold"),
                     text_color=self.colors["text"]).grid(row=0, column=0, sticky="w")
        self.view_label = ctk.CTkLabel(
            top, text="HEAD → nodes → NULL",
            font=("Inter", 10), text_color=self.colors["secondary"])
        self.view_label.grid(row=0, column=1, sticky="e")

        self.figure = Figure(figsize=(8, 4.4), dpi=100)
        self.figure.patch.set_facecolor(self.colors["surface"])
        self.ax = self.figure.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.figure, master=panel)
        self.canvas.get_tk_widget().grid(row=1, column=0, sticky="nsew",
                                         padx=10, pady=5)

        footer = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"],
                              corner_radius=12)
        footer.grid(row=2, column=0, sticky="ew", padx=14, pady=(5, 14))
        for col in range(3):
            footer.grid_columnconfigure(col, weight=1)
        self.head_label = self._metric(footer, "HEAD", "None", 0)
        self.tail_label = self._metric(footer, "TAIL", "None", 1)
        self.length_label = self._metric(footer, "LENGTH", "0", 2)

    def _metric(self, parent, caption, value, column):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=0, column=column, sticky="ew", padx=8, pady=8)
        ctk.CTkLabel(box, text=caption, font=("Inter", 9, "bold"),
                     text_color=self.colors["muted"]).pack()
        label = ctk.CTkLabel(box, text=value, font=("Inter", 14, "bold"),
                             text_color=self.colors["text"])
        label.pack(pady=(2, 0))
        return label

    def _build_control_panel(self):
        panel = ctk.CTkFrame(self.content, fg_color=self.colors["surface"],
                             corner_radius=18, border_width=1,
                             border_color=self.colors["border"])
        panel.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        panel.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(panel, text="Operations Console",
                     font=("Inter", 16, "bold"),
                     text_color=self.colors["text"]).grid(
                         row=0, column=0, sticky="w", padx=17, pady=(15, 2))
        ctk.CTkLabel(panel, text="Manage nodes and inspect the structure",
                     font=("Inter", 10), text_color=self.colors["muted"]).grid(
                         row=1, column=0, sticky="w", padx=17, pady=(0, 12))

        entry = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"],
                             corner_radius=12)
        entry.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 9))
        entry.grid_columnconfigure((0, 1), weight=1)
        self.value_entry = ctk.CTkEntry(
            entry, placeholder_text="Node value", height=38,
            border_color=self.colors["border"])
        self.value_entry.grid(row=0, column=0, sticky="ew",
                              padx=(10, 5), pady=10)
        self.index_entry = ctk.CTkEntry(
            entry, placeholder_text="Index (0, 1, 2...)", height=38,
            border_color=self.colors["border"])
        self.index_entry.grid(row=0, column=1, sticky="ew",
                              padx=(5, 10), pady=10)

        self._section(panel, "INSERT NODE", 3)
        grid = ctk.CTkFrame(panel, fg_color="transparent")
        grid.grid(row=4, column=0, sticky="ew", padx=14, pady=(3, 7))
        grid.grid_columnconfigure((0, 1), weight=1)
        self._button(grid, "＋ Add at End", self.append_node,
                     self.colors["primary"]).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
        self._button(grid, "＋ Add at Start", self.prepend_node,
                     self.colors["primary"]).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
        self._button(grid, "Insert at Index", self.insert_node,
                     self.colors["secondary"]).grid(row=1, column=0, columnspan=2, sticky="ew", padx=3, pady=3)

        self._section(panel, "DELETE / UPDATE", 5)
        grid2 = ctk.CTkFrame(panel, fg_color="transparent")
        grid2.grid(row=6, column=0, sticky="ew", padx=14, pady=(3, 7))
        grid2.grid_columnconfigure((0, 1), weight=1)
        self._button(grid2, "Delete by Value", self.delete_value,
                     self.colors["danger"]).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
        self._button(grid2, "Delete at Index", self.delete_index,
                     self.colors["danger"]).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
        self._button(grid2, "Update at Index", self.update_node).grid(row=1, column=0, sticky="ew", padx=3, pady=3)
        self._button(grid2, "Reverse List", self.reverse_list).grid(row=1, column=1, sticky="ew", padx=3, pady=3)

        self._section(panel, "SEARCH & TRAVERSAL", 7)
        grid3 = ctk.CTkFrame(panel, fg_color="transparent")
        grid3.grid(row=8, column=0, sticky="ew", padx=14, pady=(3, 7))
        grid3.grid_columnconfigure((0, 1), weight=1)
        self._button(grid3, "⌕ Search Value", self.search_value).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
        self._button(grid3, "▶ Traverse", self.traverse,
                     self.colors["secondary"]).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
        self._button(grid3, "Stop Animation", self.stop_animation).grid(row=1, column=0, sticky="ew", padx=3, pady=3)
        self._button(grid3, "Load Sample", self.load_sample).grid(row=1, column=1, sticky="ew", padx=3, pady=3)

        self.status_label = ctk.CTkLabel(
            panel, text="Ready. Add a node to begin.",
            font=("Inter", 10), text_color=self.colors["muted"],
            wraplength=330, justify="left")
        self.status_label.grid(row=9, column=0, sticky="ew",
                               padx=17, pady=(5, 10))
        info = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"],
                            corner_radius=12)
        info.grid(row=10, column=0, sticky="ew", padx=14, pady=(0, 14))
        ctk.CTkLabel(info, text="COMPLEXITY REFERENCE",
                     font=("Inter", 9, "bold"),
                     text_color=self.colors["secondary"]).pack(
                         anchor="w", padx=12, pady=(9, 3))
        ctk.CTkLabel(
            info, text="Access by index: O(n)   •   Search: O(n)\n"
                       "Insert/Delete at head: O(1)\nTraversal: O(n)",
            font=("Inter", 10), text_color=self.colors["muted"],
            justify="left").pack(anchor="w", padx=12, pady=(0, 9))

    def _section(self, parent, title, row):
        ctk.CTkLabel(parent, text=title, font=("Inter", 9, "bold"),
                     text_color=self.colors["secondary"]).grid(
                         row=row, column=0, sticky="w", padx=17, pady=(7, 0))

    def _button(self, parent, text, command, color=None):
        return ctk.CTkButton(
            parent, text=text, command=command, height=34,
            corner_radius=9, font=("Inter", 10, "bold"),
            fg_color=color or self.colors["surface_alt"],
            hover_color=self.colors["primary"], text_color="#FFFFFF")

    def _small_button(self, parent, text, command, color=None):
        return ctk.CTkButton(
            parent, text=text, command=command, height=30, width=72,
            corner_radius=8, font=("Inter", 10, "bold"),
            fg_color=color or self.colors["surface_alt"],
            hover_color=self.colors["primary"], text_color=self.colors["text"])

    # --------------------------- Operations ----------------------------
    def _save_history(self):
        self.history.append((self.list_type, self.nodes.copy()))
        if len(self.history) > 50:
            self.history.pop(0)
        self.redo_history.clear()

    def _get_value(self):
        value = self.value_entry.get().strip()
        if not value:
            raise ValueError("Please enter a node value.")
        return value

    def _get_index(self, allow_end=False):
        raw = self.index_entry.get().strip()
        if not raw:
            raise ValueError("Please enter an index.")
        try:
            index = int(raw)
        except ValueError:
            raise ValueError("Index must be a whole number.")
        maximum = len(self.nodes) if allow_end else len(self.nodes) - 1
        if index < 0 or index > maximum:
            raise IndexError(f"Index must be between 0 and {maximum}.")
        return index

    def _commit(self, message):
        self._refresh_all()
        self.status_label.configure(text=message,
                                    text_color=self.colors["secondary"])

    def append_node(self):
        try:
            value = self._get_value()
            self._save_history()
            self.nodes.append(value)
            self._commit(f"Node '{value}' added at the end.")
        except ValueError as exc:
            self._error(str(exc))

    def prepend_node(self):
        try:
            value = self._get_value()
            self._save_history()
            self.nodes.insert(0, value)
            self._commit(f"Node '{value}' added at the head.")
        except ValueError as exc:
            self._error(str(exc))

    def insert_node(self):
        try:
            value = self._get_value()
            index = self._get_index(allow_end=True)
            self._save_history()
            self.nodes.insert(index, value)
            self._commit(f"Node '{value}' inserted at index {index}.")
        except (ValueError, IndexError) as exc:
            self._error(str(exc))

    def delete_value(self):
        try:
            value = self._get_value()
            if value not in self.nodes:
                raise ValueError(f"Value '{value}' was not found.")
            self._save_history()
            self.nodes.remove(value)
            self._commit(f"First occurrence of '{value}' deleted.")
        except ValueError as exc:
            self._error(str(exc))

    def delete_index(self):
        try:
            index = self._get_index()
            self._save_history()
            removed = self.nodes.pop(index)
            self._commit(f"Node '{removed}' at index {index} deleted.")
        except (ValueError, IndexError) as exc:
            self._error(str(exc))

    def update_node(self):
        try:
            value = self._get_value()
            index = self._get_index()
            old = self.nodes[index]
            self._save_history()
            self.nodes[index] = value
            self._commit(f"Index {index} updated: '{old}' → '{value}'.")
        except (ValueError, IndexError) as exc:
            self._error(str(exc))

    def reverse_list(self):
        if len(self.nodes) < 2:
            self._error("Add at least two nodes to reverse the list.")
            return
        self._save_history()
        self.nodes.reverse()
        self._commit("Linked list reversed successfully.")

    def search_value(self):
        try:
            value = self._get_value()
            if value not in self.nodes:
                self._error(f"Value '{value}' was not found.")
                return
            index = self.nodes.index(value)
            self._commit(f"Found '{value}' at index {index}.")
            self._draw_structure(highlight=index)
        except ValueError as exc:
            self._error(str(exc))

    def traverse(self):
        if not self.nodes:
            self._error("The linked list is empty.")
            return
        self.stop_animation()
        self.animation_values = self.nodes.copy()
        self.animation_index = 0
        self.status_label.configure(text="Traversal started from HEAD...",
                                    text_color=self.colors["secondary"])
        self._animate_next()

    def _animate_next(self):
        if self.animation_index >= len(self.animation_values):
            self.status_label.configure(
                text="Traversal completed: " + " → ".join(self.animation_values),
                text_color=self.colors["secondary"])
            self.animation_job = None
            return
        self._draw_structure(highlight=self.animation_index)
        value = self.animation_values[self.animation_index]
        self.status_label.configure(
            text=f"Visiting node {self.animation_index}: {value}",
            text_color=self.colors["warning"])
        self.animation_index += 1
        self.animation_job = self.after(850, self._animate_next)

    def stop_animation(self):
        if self.animation_job is not None:
            try:
                self.after_cancel(self.animation_job)
            except Exception:
                pass
            self.animation_job = None
            self.status_label.configure(text="Traversal animation stopped.",
                                        text_color=self.colors["muted"])

    def undo(self):
        if not self.history:
            self._error("There is no operation to undo.")
            return
        self.redo_history.append((self.list_type, self.nodes.copy()))
        self.list_type, self.nodes = self.history.pop()
        self.type_menu.set(self.list_type)
        self._refresh_all()
        self.status_label.configure(text="Last operation undone.",
                                    text_color=self.colors["secondary"])

    def redo(self):
        if not self.redo_history:
            self._error("There is no operation to redo.")
            return
        self.history.append((self.list_type, self.nodes.copy()))
        self.list_type, self.nodes = self.redo_history.pop()
        self.type_menu.set(self.list_type)
        self._refresh_all()
        self.status_label.configure(text="Operation restored.",
                                    text_color=self.colors["secondary"])

    def reset_list(self):
        if not self.nodes:
            self._commit("The list is already empty.")
            return
        if messagebox.askyesno("Reset Linked List",
                               "Delete all nodes from this linked list?"):
            self._save_history()
            self.nodes.clear()
            self.stop_animation()
            self._commit("All nodes have been removed.")

    def load_sample(self):
        self._save_history()
        self.nodes = ["12", "7", "25", "4", "18"]
        self._commit("Sample linked list loaded.")

    def _change_type(self, new_type):
        self.stop_animation()
        self.list_type = new_type
        self.history.clear()
        self.redo_history.clear()
        self._refresh_all()
        self.status_label.configure(
            text=f"Structure changed to {new_type}. Node values were kept.",
            text_color=self.colors["secondary"])

    def _error(self, message):
        self.status_label.configure(text=message,
                                    text_color=self.colors["danger"])

    # ------------------------- Visualization ---------------------------
    def _refresh_all(self):
        self._draw_structure()
        self.stats_label.configure(
            text=f"● {self.list_type}     |     {len(self.nodes)} nodes")
        self.head_label.configure(text=self.nodes[0] if self.nodes else "None")
        self.length_label.configure(text=str(len(self.nodes)))

    def _draw_structure(self, highlight=None):
        self.ax.clear()
        self.ax.set_facecolor(self.colors["surface"])
        self.figure.patch.set_facecolor(self.colors["surface"])
        self.ax.axis("off")
        count = len(self.nodes)

        if count == 0:
            self.ax.text(0.5, 0.56, "Your linked list is empty",
                         ha="center", va="center", color=self.colors["muted"],
                         fontsize=16, fontweight="bold",
                         transform=self.ax.transAxes)
            self.ax.text(0.5, 0.43, "Add a node from the Operations Console",
                         ha="center", va="center", color=self.colors["muted"],
                         fontsize=10, transform=self.ax.transAxes)
            self.ax.set_xlim(0, 1)
            self.ax.set_ylim(0, 1)
            self.view_label.configure(text="HEAD → NULL")
            self.canvas.draw_idle()
            return

        # Keep a readable layout; wide lists can be viewed by resizing the window.
        spacing = 1.55
        positions = [i * spacing for i in range(count)]
        y = 0.45
        self.ax.set_xlim(-0.9, max(7.5, (count + 1) * spacing))
        self.ax.set_ylim(-1.65, 2.0)

        for i, value in enumerate(self.nodes):
            active = (i == highlight)
            face = self.colors["secondary"] if active else self.colors["surface_alt"]
            edge = self.colors["warning"] if active else self.colors["primary"]
            self.ax.text(
                positions[i], y, str(value)[:12],
                ha="center", va="center", color="#FFFFFF",
                fontsize=10, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.55", facecolor=face,
                          edgecolor=edge, linewidth=2 if active else 1.5))
            self.ax.text(positions[i], y - 0.58, f"index {i}",
                         ha="center", va="center",
                         color=self.colors["muted"], fontsize=8)

        doubly = self.list_type in (
            "Doubly Linked List", "Circular Doubly Linked List")
        for i in range(count - 1):
            self.ax.annotate(
                "", xy=(positions[i + 1] - 0.53, y),
                xytext=(positions[i] + 0.53, y),
                arrowprops=dict(arrowstyle="->",
                                color=self.colors["secondary"], lw=2))
            if doubly:
                self.ax.annotate(
                    "", xy=(positions[i] + 0.53, y - 0.18),
                    xytext=(positions[i + 1] - 0.53, y - 0.18),
                    arrowprops=dict(arrowstyle="->",
                                    color=self.colors["warning"], lw=1.5,
                                    connectionstyle="arc3,rad=0.18"))

        self.ax.text(positions[0], 1.42, "HEAD", ha="center",
                     color=self.colors["warning"], fontsize=9,
                     fontweight="bold")
        self.ax.annotate("", xy=(positions[0], 0.9),
                         xytext=(positions[0], 1.3),
                         arrowprops=dict(arrowstyle="->",
                                         color=self.colors["warning"], lw=1.5))
        self.ax.text(positions[-1], 1.42, "TAIL", ha="center",
                     color=self.colors["warning"], fontsize=9,
                     fontweight="bold")

        circular = self.list_type in (
            "Circular Singly Linked List", "Circular Doubly Linked List")
        if circular:
            self.ax.annotate(
                "", xy=(positions[0] - 0.48, y - 0.1),
                xytext=(positions[-1] + 0.48, y - 0.1),
                arrowprops=dict(arrowstyle="->",
                                color=self.colors["warning"], lw=2,
                                connectionstyle="arc3,rad=-0.55"))
            self.ax.text((positions[0] + positions[-1]) / 2, -0.72,
                         "TAIL connects back to HEAD", ha="center",
                         color=self.colors["warning"], fontsize=9)
            self.view_label.configure(text="HEAD → ... → TAIL ↺ HEAD")
        else:
            self.ax.annotate(
                "", xy=(positions[-1] + 0.72, y),
                xytext=(positions[-1] + 0.53, y),
                arrowprops=dict(arrowstyle="->",
                                color=self.colors["danger"], lw=1.5))
            self.ax.text(positions[-1] + 0.82, y, "NULL",
                         ha="left", va="center",
                         color=self.colors["danger"],
                         fontsize=9, fontweight="bold")
            self.view_label.configure(text="HEAD → nodes → NULL")

        if doubly:
            self.ax.text((positions[0] + positions[-1]) / 2, -1.2,
                         "Forward links  |  Backward links",
                         ha="center", color=self.colors["muted"], fontsize=9)
        self.canvas.draw_idle()


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    root = ctk.CTk()
    root.title("AlgoVision — Linked List Lab")
    root.geometry("1450x850")
    module = LinkedListVisualizer(root)
    module.pack(fill="both", expand=True, padx=8, pady=8)
    root.mainloop()
