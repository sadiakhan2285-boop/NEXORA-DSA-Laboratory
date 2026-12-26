"""AlgoVision - Graph Visualizer module.

Interactive graph theory lab built with customtkinter and matplotlib.
No extra graph library is needed: the graph engine, the layouts and every
algorithm are implemented here from scratch.

Features
--------
* Directed / undirected and weighted / unweighted graphs (live switches).
* Add / remove vertices and edges, auto-naming (A, B, C ...), duplicate and
  self-loop protection.
* Drag any vertex with the mouse to arrange the graph the way you like.
* Animated, step-by-step algorithms with the live queue / stack / distances:
  BFS, DFS, Dijkstra (shortest path), Prim MST, Kruskal MST (with accept /
  reject of every edge), Topological Sort (Kahn) with in-degree badges.
* Analysis: cycle detection (shows the cycle), connected components /
  strongly connected components, bipartite check (2-colouring).
* Representations: adjacency list and adjacency matrix, degree info.
* Layouts: circle layout and force-directed (spring) layout, random graph,
  weighted example and DAG example.
* Undo / redo (positions and modes included), adjustable animation speed,
  optional voice announcements (pyttsx3).

NOTE: the drawing methods are called `_render_graph` / `_refresh_view` on
purpose. Never rename them to `_draw` / `_refresh` because customtkinter's
CTkFrame already uses `_draw` internally and would crash.
"""

import heapq
import math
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

INF = float("inf")


# =========================================================================
#                              LAYOUT HELPERS
# =========================================================================
def circle_layout(names):
    """Place the vertices evenly on a circle, first vertex at the top."""
    count = max(len(names), 1)
    positions = {}
    for index, name in enumerate(names):
        angle = math.pi / 2 - 2 * math.pi * index / count
        positions[name] = (0.5 + 0.37 * math.cos(angle), 0.5 + 0.37 * math.sin(angle))
    return positions


def spring_layout(names, edges, seed=7, iterations=260):
    """Fruchterman-Reingold force-directed layout, result inside [0.1, 0.9]."""
    count = len(names)
    if count == 0:
        return {}
    if count == 1:
        return {names[0]: (0.5, 0.5)}
    rng = random.Random(seed)
    pos = {name: [rng.random(), rng.random()] for name in names}
    ideal = math.sqrt(1.0 / count) * 0.9
    temperature = 0.12
    for _ in range(iterations):
        move = {name: [0.0, 0.0] for name in names}
        for i, first in enumerate(names):
            for second in names[i + 1:]:
                dx = pos[first][0] - pos[second][0]
                dy = pos[first][1] - pos[second][1]
                dist = max(math.hypot(dx, dy), 1e-3)
                force = ideal * ideal / dist
                move[first][0] += dx / dist * force
                move[first][1] += dy / dist * force
                move[second][0] -= dx / dist * force
                move[second][1] -= dy / dist * force
        for first, second in edges:
            dx = pos[first][0] - pos[second][0]
            dy = pos[first][1] - pos[second][1]
            dist = max(math.hypot(dx, dy), 1e-3)
            force = dist * dist / ideal
            move[first][0] -= dx / dist * force
            move[first][1] -= dy / dist * force
            move[second][0] += dx / dist * force
            move[second][1] += dy / dist * force
        for name in names:
            length = max(math.hypot(*move[name]), 1e-6)
            step = min(length, temperature)
            pos[name][0] += move[name][0] / length * step
            pos[name][1] += move[name][1] / length * step
        temperature = max(0.002, temperature * 0.97)

    def rescale(axis):
        low = min(p[axis] for p in pos.values())
        high = max(p[axis] for p in pos.values())
        span = high - low
        for p in pos.values():
            p[axis] = 0.5 if span < 1e-6 else 0.1 + 0.8 * (p[axis] - low) / span

    rescale(0)
    rescale(1)
    return {name: (p[0], p[1]) for name, p in pos.items()}


# =========================================================================
#                              DATA STRUCTURE
# =========================================================================
class Graph:
    """Graph engine (adjacency storage + algorithms). Pure Python, no GUI.

    Edges are stored in a dict {(u, v): weight}. For undirected graphs the
    key is the sorted pair so that A-B and B-A are the same edge.
    Every algorithm returns its result *and* a list of animation frames:
    {"msg": str, "nodes": {name: role}, "edges": {key: role}, "badges": {name: text}}.
    """

    def __init__(self, directed=False, weighted=True):
        self.directed = directed
        self.weighted = weighted
        self.vertices = []
        self.edges = {}

    # ----------------------------- basics -------------------------------
    def key(self, u, v):
        return (u, v) if self.directed else tuple(sorted((u, v)))

    def existing_key(self, u, v):
        """Key of the edge between u and v in either direction (or None)."""
        for candidate in ((u, v), (v, u)):
            if self.key(*candidate) in self.edges:
                return self.key(*candidate)
        return None

    def add_vertex(self, name):
        if name in self.vertices:
            return False
        self.vertices.append(name)
        return True

    def remove_vertex(self, name):
        if name not in self.vertices:
            return False
        self.vertices.remove(name)
        self.edges = {k: w for k, w in self.edges.items() if name not in k}
        return True

    def add_edge(self, u, v, weight=1):
        if u == v:
            raise ValueError("self-loop")
        if u not in self.vertices or v not in self.vertices:
            raise ValueError("unknown vertex")
        edge = self.key(u, v)
        state = "updated" if edge in self.edges else "added"
        self.edges[edge] = weight
        return state

    def remove_edge(self, u, v):
        return self.edges.pop(self.key(u, v), None) is not None

    def has_edge(self, u, v):
        return self.key(u, v) in self.edges

    def weight(self, u, v):
        return self.edges[self.key(u, v)] if self.weighted else 1

    def neighbors(self, u):
        """[(vertex, weight)] reachable from u, ordered by vertex creation."""
        found = []
        for (a, b), stored in self.edges.items():
            weight = stored if self.weighted else 1
            if a == u:
                found.append((b, weight))
            elif not self.directed and b == u:
                found.append((a, weight))
        found.sort(key=lambda item: self.vertices.index(item[0]))
        return found

    def _undirected_neighbors(self, u):
        found = set()
        for a, b in self.edges:
            if a == u:
                found.add(b)
            elif b == u:
                found.add(a)
        return sorted(found, key=self.vertices.index)

    def degree(self, u):
        """Undirected: total degree. Directed: (in-degree, out-degree)."""
        if not self.directed:
            return len(self.neighbors(u))
        incoming = sum(1 for (_, b) in self.edges if b == u)
        outgoing = sum(1 for (a, _) in self.edges if a == u)
        return incoming, outgoing

    def density(self):
        count = len(self.vertices)
        if count < 2:
            return 0.0
        possible = count * (count - 1)
        return len(self.edges) / possible if self.directed else 2 * len(self.edges) / possible

    def set_directed(self, flag):
        """Switch between directed and undirected, converting the edges."""
        if flag == self.directed:
            return
        converted = {}
        if flag:  # undirected -> directed: every edge becomes two arcs
            for (a, b), weight in self.edges.items():
                converted[(a, b)] = weight
                converted[(b, a)] = weight
        else:  # directed -> undirected: merge opposite arcs, keep the cheaper
            for (a, b), weight in self.edges.items():
                merged = tuple(sorted((a, b)))
                if merged not in converted or weight < converted[merged]:
                    converted[merged] = weight
        self.directed = flag
        self.edges = converted

    def clear(self):
        self.vertices = []
        self.edges = {}

    # ------------------------- snapshot / views -------------------------
    def snapshot(self):
        return (self.directed, self.weighted, tuple(self.vertices), tuple(self.edges.items()))

    def restore(self, state):
        directed, weighted, vertices, edges = state
        self.directed = directed
        self.weighted = weighted
        self.vertices = list(vertices)
        self.edges = dict(edges)

    def adjacency_list(self):
        return {v: self.neighbors(v) for v in self.vertices}

    def adjacency_matrix(self):
        index = {v: i for i, v in enumerate(self.vertices)}
        size = len(self.vertices)
        matrix = [[0] * size for _ in range(size)]
        for (a, b), stored in self.edges.items():
            value = stored if self.weighted else 1
            matrix[index[a]][index[b]] = value
            if not self.directed:
                matrix[index[b]][index[a]] = value
        return matrix

    # ---------------------------- frame helper --------------------------
    @staticmethod
    def _frame(msg, nodes=None, edges=None, badges=None):
        return {"msg": msg, "nodes": dict(nodes or {}),
                "edges": dict(edges or {}), "badges": dict(badges or {})}

    # ----------------------------- traversals ---------------------------
    def bfs(self, start):
        """Breadth-first search. Returns (order, tree_edges, frames)."""
        discovered = {start}
        pending = deque([start])
        order, tree = [], []
        frames = [self._frame(f"Start BFS at {start}: mark it discovered and enqueue it.",
                              {start: "frontier"})]
        while pending:
            current = pending.popleft()
            order.append(current)
            found = []
            for neighbour, _ in self.neighbors(current):
                if neighbour not in discovered:
                    discovered.add(neighbour)
                    pending.append(neighbour)
                    tree.append(self.key(current, neighbour))
                    found.append(neighbour)
            nodes = {x: "done" for x in order}
            nodes.update({x: "frontier" for x in pending})
            nodes[current] = "current"
            text = (f"Dequeue {current}. "
                    + (f"Discover {', '.join(found)}." if found else "No undiscovered neighbours.")
                    + f"   Queue: [{', '.join(pending)}]")
            frames.append(self._frame(text, nodes, {k: "current" for k in tree}))
        return order, tree, frames

    def dfs(self, start):
        """Depth-first search. Returns (order, tree_edges, frames)."""
        visited, finished, stack = set(), set(), []
        order, tree, frames = [], [], []

        def snap(current, text):
            nodes = {x: "done" for x in finished}
            nodes.update({x: "frontier" for x in stack})
            nodes[current] = "current"
            frames.append(self._frame(text, nodes, {k: "current" for k in tree}))

        def visit(u):
            visited.add(u)
            order.append(u)
            stack.append(u)
            snap(u, f"Visit {u} and go deeper.   Stack: [{', '.join(stack)}]")
            for neighbour, _ in self.neighbors(u):
                if neighbour not in visited:
                    tree.append(self.key(u, neighbour))
                    visit(neighbour)
                    snap(u, f"Backtracked to {u}: check its remaining neighbours.")
            stack.pop()
            finished.add(u)

        visit(start)
        return order, tree, frames

    # ------------------------- shortest path ----------------------------
    def dijkstra(self, start, goal=None):
        """Returns (dist, prev, path_or_None, frames). Weights must be >= 1."""
        dist = {v: INF for v in self.vertices}
        dist[start] = 0
        prev = {}
        settled = []
        heap = [(0, self.vertices.index(start), start)]

        def badges():
            return {v: ("∞" if dist[v] == INF else str(dist[v])) for v in self.vertices}

        frames = [self._frame(f"Start at {start}: distance 0, every other vertex ∞.",
                              {start: "frontier"}, None, badges())]
        while heap:
            d, _, current = heapq.heappop(heap)
            if current in settled:
                continue
            settled.append(current)
            relaxed = []
            for neighbour, weight in self.neighbors(current):
                if neighbour in settled:
                    continue
                candidate = d + weight
                if candidate < dist[neighbour]:
                    dist[neighbour] = candidate
                    prev[neighbour] = current
                    heapq.heappush(heap, (candidate, self.vertices.index(neighbour), neighbour))
                    relaxed.append(f"{neighbour}={candidate}")
            nodes = {x: "done" for x in settled}
            nodes.update({x: "frontier" for _, _, x in heap if x not in settled})
            nodes[current] = "current"
            edges = {self.key(p, c): "current" for c, p in prev.items()}
            text = (f"Settle {current} (shortest distance {d}). "
                    + (f"Relax: {', '.join(relaxed)}." if relaxed else "No shorter routes found."))
            frames.append(self._frame(text, nodes, edges, badges()))
            if goal is not None and current == goal:
                break
        path = None
        if goal is not None and dist[goal] != INF:
            path = [goal]
            while path[-1] != start:
                path.append(prev[path[-1]])
            path.reverse()
        return dist, prev, path, frames

    # ---------------------- minimum spanning tree -----------------------
    def prim(self, start):
        """Returns (mst_edges, total, vertices_reached, frames). Undirected."""
        inside = {start}
        mst, total = [], 0
        frames = [self._frame(f"Start Prim's algorithm at {start}.", {start: "current"})]
        while True:
            best = None
            for a, b in self.edges:
                if (a in inside) != (b in inside):
                    weight = self.weight(a, b)
                    if best is None or weight < best[0]:
                        best = (weight, a, b)
            if best is None:
                break
            weight, a, b = best
            new = b if a in inside else a
            inside.add(new)
            mst.append(self.key(a, b))
            total += weight
            nodes = {x: "done" for x in inside}
            nodes[new] = "current"
            frames.append(self._frame(
                f"Cheapest edge leaving the tree: {a}–{b} (weight {weight}). Add {new}.   Total = {total}",
                nodes, {k: "final" for k in mst}))
        return mst, total, inside, frames

    def kruskal(self):
        """Returns (mst_edges, total, frames). Undirected."""
        parent = {v: v for v in self.vertices}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        ordered = sorted(self.edges, key=lambda e: self.weight(*e))
        mst, total, frames = [], 0, []
        for a, b in ordered:
            weight = self.weight(a, b)
            root_a, root_b = find(a), find(b)
            edges = {k: "final" for k in mst}
            if root_a != root_b:
                parent[root_a] = root_b
                mst.append((a, b))
                total += weight
                edges[(a, b)] = "final"
                text = (f"Edge {a}–{b} (weight {weight}) joins two different groups: "
                        f"ACCEPT.   Total = {total}")
                nodes = {a: "current", b: "current"}
            else:
                edges[(a, b)] = "bad"
                text = f"Edge {a}–{b} (weight {weight}) would form a cycle: REJECT."
                nodes = {a: "bad", b: "bad"}
            frames.append(self._frame(text, nodes, edges))
        return mst, total, frames

    # ---------------------- structure analysis --------------------------
    def topological_sort(self):
        """Kahn's algorithm. Returns (order, is_dag, frames). Directed only."""
        indegree = {v: 0 for v in self.vertices}
        for _, b in self.edges:
            indegree[b] += 1
        ready = deque(v for v in self.vertices if indegree[v] == 0)
        order = []

        def badges():
            return {v: f"in {indegree[v]}" for v in self.vertices if v not in order}

        frames = [self._frame("Count the in-degrees. Vertices with in-degree 0 are ready.",
                              {v: "frontier" for v in ready}, None, badges())]
        while ready:
            current = ready.popleft()
            order.append(current)
            released = []
            for neighbour, _ in self.neighbors(current):
                indegree[neighbour] -= 1
                if indegree[neighbour] == 0:
                    ready.append(neighbour)
                    released.append(neighbour)
            nodes = {x: "done" for x in order}
            nodes.update({x: "frontier" for x in ready})
            nodes[current] = "current"
            text = (f"Take {current} and remove its outgoing edges."
                    + (f" Now ready: {', '.join(released)}." if released else ""))
            frames.append(self._frame(text, nodes, None, badges()))
        return order, len(order) == len(self.vertices), frames

    def find_cycle(self):
        """Return the list of vertices forming one cycle, or None."""
        if self.directed:
            color = {v: 0 for v in self.vertices}
            stack = []

            def visit(u):
                color[u] = 1
                stack.append(u)
                for neighbour, _ in self.neighbors(u):
                    if color[neighbour] == 0:
                        found = visit(neighbour)
                        if found:
                            return found
                    elif color[neighbour] == 1:
                        return stack[stack.index(neighbour):]
                stack.pop()
                color[u] = 2
                return None

            for vertex in self.vertices:
                if color[vertex] == 0:
                    found = visit(vertex)
                    if found:
                        return found
            return None

        visited, stack = set(), []

        def visit(u, parent):
            visited.add(u)
            stack.append(u)
            for neighbour, _ in self.neighbors(u):
                if neighbour == parent:
                    continue
                if neighbour in stack:
                    return stack[stack.index(neighbour):]
                if neighbour not in visited:
                    found = visit(neighbour, u)
                    if found:
                        return found
            stack.pop()
            return None

        for vertex in self.vertices:
            if vertex not in visited:
                found = visit(vertex, None)
                if found:
                    return found
        return None

    def components(self):
        """Connected components (undirected) or strongly connected (directed)."""
        order = self.vertices.index
        if not self.directed:
            seen, result = set(), []
            for start in self.vertices:
                if start in seen:
                    continue
                seen.add(start)
                part, pending = [], deque([start])
                while pending:
                    current = pending.popleft()
                    part.append(current)
                    for neighbour in self._undirected_neighbors(current):
                        if neighbour not in seen:
                            seen.add(neighbour)
                            pending.append(neighbour)
                result.append(sorted(part, key=order))
            return result

        # Tarjan's strongly connected components
        index, low, on_stack, stack = {}, {}, set(), []
        result, counter = [], [0]

        def strong(v):
            index[v] = low[v] = counter[0]
            counter[0] += 1
            stack.append(v)
            on_stack.add(v)
            for neighbour, _ in self.neighbors(v):
                if neighbour not in index:
                    strong(neighbour)
                    low[v] = min(low[v], low[neighbour])
                elif neighbour in on_stack:
                    low[v] = min(low[v], index[neighbour])
            if low[v] == index[v]:
                part = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    part.append(member)
                    if member == v:
                        break
                result.append(sorted(part, key=order))

        for vertex in self.vertices:
            if vertex not in index:
                strong(vertex)
        result.sort(key=lambda part: order(part[0]))
        return result

    def weak_component_count(self):
        parent = {v: v for v in self.vertices}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for a, b in self.edges:
            parent[find(a)] = find(b)
        return len({find(v) for v in self.vertices})

    def bipartite(self):
        """Returns (is_bipartite, colouring, conflicting_pair_or_None)."""
        color = {}
        for start in self.vertices:
            if start in color:
                continue
            color[start] = 0
            pending = deque([start])
            while pending:
                current = pending.popleft()
                for neighbour in self._undirected_neighbors(current):
                    if neighbour not in color:
                        color[neighbour] = 1 - color[current]
                        pending.append(neighbour)
                    elif color[neighbour] == color[current]:
                        return False, color, (current, neighbour)
        return True, color, None


# =========================================================================
#                                  GUI
# =========================================================================
class GraphVisualizer(ctk.CTkFrame):
    """Professional Graph module for AlgoVision."""

    MAX_VERTICES = 12     # <-- yahan vertices ki limit badlo
    NAME_LIMIT = 4        # vertex name ki max length
    MAX_HISTORY = 50
    MAX_LOG = 40
    PICK_RADIUS = 34      # pixels: dragging ke liye vertex pakadne ki range

    PALETTE = ("#5B8DEF", "#22C7A9", "#8B7CF6", "#F4B860", "#F06B78", "#38BDF8",
               "#F472B6", "#A3E635", "#FB923C", "#2DD4BF", "#C084FC", "#FACC15")

    def __init__(self, parent, colors=None, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        # Merge with defaults so a partial theme dict can never raise KeyError.
        self.colors = {**DEFAULT_COLORS, **(colors or {})}
        self.graph = Graph(directed=False, weighted=True)
        self.positions = {}
        self.history, self.redo_history, self.log = [], [], []
        self.animation_job = None
        self.anim_frames = []
        self.anim_index = 0
        self.pending_commit = None
        self.drag_name = None
        self._last_render = (None, None, None)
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
        ctk.CTkLabel(left, text="Graph Visualizer",
                     font=("Inter", 25, "bold"),
                     text_color=self.colors["text"]).pack(anchor="w", pady=(3, 2))
        ctk.CTkLabel(left, text="BFS • DFS • Dijkstra • MST • Topological Sort • Components  •  Drag the vertices",
                     font=("Inter", 11),
                     text_color=self.colors["muted"]).pack(anchor="w")
        ctk.CTkLabel(header, text=f"MAX VERTICES  {self.MAX_VERTICES}",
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
        self._small_button(toolbar, "Clear", self.clear_graph,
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
        ctk.CTkLabel(top, text="Live Graph Visualization",
                     font=("Inter", 16, "bold"),
                     text_color=self.colors["text"]).grid(row=0, column=0, sticky="w")
        self.mode_text = ctk.CTkLabel(top, text="", font=("Inter", 10, "bold"),
                                      text_color=self.colors["secondary"])
        self.mode_text.grid(row=0, column=1, sticky="e")

        self.fig = Figure(figsize=(8.4, 5.4), dpi=100)
        self.fig.patch.set_facecolor(self.colors["surface"])
        self.ax = self.fig.add_subplot(111)
        self.fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
        self.canvas = FigureCanvasTkAgg(self.fig, master=panel)
        canvas_widget = self.canvas.get_tk_widget()
        # Match the Tk widget background to the theme (default is white).
        canvas_widget.configure(bg=self.colors["surface"], highlightthickness=0)
        canvas_widget.grid(row=1, column=0, sticky="nsew", padx=10, pady=5)
        self.canvas.mpl_connect("button_press_event", self._on_press)
        self.canvas.mpl_connect("motion_notify_event", self._on_motion)
        self.canvas.mpl_connect("button_release_event", self._on_release)

        self.sequence_label = ctk.CTkLabel(
            panel, text="", font=("Consolas", 11, "bold"),
            text_color=self.colors["warning"], wraplength=640, justify="left")
        self.sequence_label.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 4))

        footer = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=12)
        footer.grid(row=3, column=0, sticky="ew", padx=14, pady=(5, 14))
        for i in range(5):
            footer.grid_columnconfigure(i, weight=1)
        self.vertex_value = self._metric(footer, "VERTICES", "0", 0)
        self.edge_value = self._metric(footer, "EDGES", "0", 1)
        self.density_value = self._metric(footer, "DENSITY", "0.00", 2)
        self.component_value = self._metric(footer, "COMPONENTS", "0", 3)
        self.cycle_value = self._metric(footer, "HAS CYCLE", "NO", 4)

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
        place(ctk.CTkLabel(panel, text="Build a graph, drag the vertices, run an algorithm",
                           anchor="w", font=("Inter", 10), text_color=self.colors["muted"]),
              padx=(17, 14), pady=(0, 8))

        self._section(panel, "GRAPH TYPE", place)
        kind = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=11)
        place(kind)
        kind.grid_columnconfigure(0, weight=1)
        self.directed_switch = ctk.CTkSwitch(
            kind, text="Directed graph (arrows)", font=("Inter", 10),
            progress_color=self.colors["secondary"], command=self.toggle_directed)
        self.directed_switch.grid(row=0, column=0, sticky="w", padx=12, pady=(9, 3))
        self.weighted_switch = ctk.CTkSwitch(
            kind, text="Weighted graph", font=("Inter", 10),
            progress_color=self.colors["secondary"], command=self.toggle_weighted)
        self.weighted_switch.select()
        self.weighted_switch.grid(row=1, column=0, sticky="w", padx=12, pady=(3, 9))

        self._section(panel, "BUILD THE GRAPH", place)
        self.vertex_entry = ctk.CTkEntry(
            panel, placeholder_text="Vertex name (blank = auto A, B, C …)",
            height=38, border_color=self.colors["border"])
        place(self.vertex_entry, pady=(4, 3))
        self.vertex_entry.bind("<Return>", lambda _event: self.add_vertex_op())
        vframe = ctk.CTkFrame(panel, fg_color="transparent")
        place(vframe)
        vframe.grid_columnconfigure((0, 1), weight=1)
        self._grid_buttons(vframe, [
            ("＋ ADD VERTEX", self.add_vertex_op, self.colors["primary"]),
            ("− REMOVE VERTEX", self.remove_vertex_op, self.colors["danger"]),
        ])
        self.edge_entry = ctk.CTkEntry(
            panel, placeholder_text="Edge:  A B 4   (weight optional)",
            height=38, border_color=self.colors["border"])
        place(self.edge_entry, pady=(8, 3))
        self.edge_entry.bind("<Return>", lambda _event: self.add_edge_op())
        eframe = ctk.CTkFrame(panel, fg_color="transparent")
        place(eframe)
        eframe.grid_columnconfigure((0, 1), weight=1)
        self._grid_buttons(eframe, [
            ("＋ ADD EDGE", self.add_edge_op, self.colors["primary"]),
            ("− REMOVE EDGE", self.remove_edge_op, self.colors["danger"]),
        ])

        self._section(panel, "ALGORITHMS (animated)", place)
        pick = ctk.CTkFrame(panel, fg_color="transparent")
        place(pick)
        pick.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkLabel(pick, text="START vertex", anchor="w", font=("Inter", 9, "bold"),
                     text_color=self.colors["muted"]).grid(row=0, column=0, sticky="w", padx=4)
        ctk.CTkLabel(pick, text="TARGET (Dijkstra)", anchor="w", font=("Inter", 9, "bold"),
                     text_color=self.colors["muted"]).grid(row=0, column=1, sticky="w", padx=4)
        menu_style = dict(height=32, font=("Inter", 11, "bold"),
                          fg_color=self.colors["surface_alt"],
                          button_color=self.colors["primary"],
                          button_hover_color=self.colors["accent"],
                          dropdown_fg_color=self.colors["surface_alt"],
                          dropdown_text_color=self.colors["text"],
                          text_color=self.colors["text"])
        self.start_menu = ctk.CTkOptionMenu(pick, values=["—"], **menu_style)
        self.start_menu.grid(row=1, column=0, sticky="ew", padx=3, pady=3)
        self.target_menu = ctk.CTkOptionMenu(pick, values=["(none)"], **menu_style)
        self.target_menu.grid(row=1, column=1, sticky="ew", padx=3, pady=3)
        algo = ctk.CTkFrame(panel, fg_color="transparent")
        place(algo)
        algo.grid_columnconfigure((0, 1), weight=1)
        self._grid_buttons(algo, [
            ("▶ BFS", self.run_bfs, self.colors["primary"]),
            ("▶ DFS", self.run_dfs, self.colors["primary"]),
            ("◎ Dijkstra", self.run_dijkstra, self.colors["secondary"]),
            ("Topological Sort", self.run_topological, None),
            ("Prim MST", self.run_prim, self.colors["accent"]),
            ("Kruskal MST", self.run_kruskal, self.colors["accent"]),
        ])

        self._section(panel, "ANALYSIS", place)
        analysis = ctk.CTkFrame(panel, fg_color="transparent")
        place(analysis)
        analysis.grid_columnconfigure((0, 1), weight=1)
        self._grid_buttons(analysis, [
            ("Detect Cycle", self.run_cycle, None),
            ("Components / SCC", self.run_components, None),
            ("Bipartite Check", self.run_bipartite, None),
            ("Clear Highlights", self.clear_highlights, None),
        ])

        self._section(panel, "LAYOUT & EXAMPLES", place)
        layout = ctk.CTkFrame(panel, fg_color="transparent")
        place(layout)
        layout.grid_columnconfigure((0, 1), weight=1)
        self._grid_buttons(layout, [
            ("Circle Layout", lambda: self.apply_layout("circle"), None),
            ("Spring Layout", lambda: self.apply_layout("spring"), None),
            ("Random Graph", self.random_graph, self.colors["secondary"]),
            ("Weighted Example", self.load_weighted_example, None),
            ("DAG Example", self.load_dag_example, None),
        ])

        self._section(panel, "ANIMATION", place)
        anim = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=11)
        place(anim)
        anim.grid_columnconfigure(0, weight=1)
        self.animate_switch = ctk.CTkSwitch(
            anim, text="Animate algorithms", font=("Inter", 10),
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
            panel, text="Ready. Add vertices and edges, or load an example.", anchor="w",
            font=("Inter", 10), text_color=self.colors["muted"],
            wraplength=300, justify="left")
        place(self.status, padx=(17, 14), pady=(4, 6))

        self._section(panel, "REPRESENTATION", place)
        self.repr_selector = ctk.CTkSegmentedButton(
            panel, values=["Adjacency List", "Adjacency Matrix"],
            command=lambda _value: self._update_representation(),
            font=("Inter", 10, "bold"), height=30,
            fg_color=self.colors["surface_alt"],
            selected_color=self.colors["primary"],
            selected_hover_color=self.colors["primary"],
            unselected_color=self.colors["surface_alt"],
            unselected_hover_color=self.colors["border"],
            text_color="#FFFFFF")
        self.repr_selector.set("Adjacency List")
        place(self.repr_selector, pady=(4, 3))
        self.repr_box = ctk.CTkTextbox(panel, height=135, corner_radius=10, wrap="none",
                                       fg_color=self.colors["surface_alt"],
                                       text_color=self.colors["text"],
                                       font=("Consolas", 11))
        place(self.repr_box, pady=(3, 6))
        self.repr_box.configure(state="disabled")

        info = ctk.CTkFrame(panel, fg_color=self.colors["surface_alt"], corner_radius=11)
        place(info, pady=(3, 7))
        ctk.CTkLabel(info, text="COMPLEXITY REFERENCE", font=("Inter", 9, "bold"),
                     text_color=self.colors["secondary"]).pack(anchor="w", padx=12, pady=(8, 3))
        ctk.CTkLabel(
            info, text="BFS / DFS: O(V + E)   •   Topological sort: O(V + E)\n"
                       "Dijkstra: O((V + E) log V)   •   Prim: O(V·E) here\n"
                       "Kruskal: O(E log E)   •   SCC (Tarjan): O(V + E)\n"
                       "Space: O(V + E) list   •   O(V²) matrix",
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
        return (self.graph.snapshot(), tuple(self.positions.items()))

    def _restore(self, state):
        graph_state, positions = state
        self.graph.restore(graph_state)
        self.positions = dict(positions)
        if self.graph.directed:
            self.directed_switch.select()
        else:
            self.directed_switch.deselect()
        if self.graph.weighted:
            self.weighted_switch.select()
        else:
            self.weighted_switch.deselect()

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

    def _delay(self):
        speed = int(round(self.speed_slider.get()))
        return max(150, 1700 - speed * 300)

    def _next_name(self):
        for number in range(26):
            candidate = chr(65 + number)
            if candidate not in self.graph.vertices:
                return candidate
        number = 1
        while f"V{number}" in self.graph.vertices:
            number += 1
        return f"V{number}"

    def _free_position(self):
        """Pick a spot that is as far as possible from the existing vertices."""
        if not self.positions:
            return (0.5, 0.5)
        best, best_distance = (0.5, 0.5), -1.0
        for _ in range(60):
            candidate = (random.uniform(0.1, 0.9), random.uniform(0.1, 0.9))
            nearest = min(math.hypot(candidate[0] - x, candidate[1] - y)
                          for x, y in self.positions.values())
            if nearest > best_distance:
                best, best_distance = candidate, nearest
        return best

    def _sync_menus(self):
        names = list(self.graph.vertices)
        self.start_menu.configure(values=names or ["—"])
        if self.start_menu.get() not in names:
            self.start_menu.set(names[0] if names else "—")
        targets = ["(none)"] + names
        self.target_menu.configure(values=targets)
        if self.target_menu.get() not in targets:
            self.target_menu.set("(none)")

    def _start_vertex(self):
        name = self.start_menu.get()
        if name not in self.graph.vertices:
            self._status("Add at least one vertex first.", self.colors["warning"])
            return None
        return name

    def _parse_edge(self, need_weight_ok=True):
        raw = self.edge_entry.get().strip().replace("->", " ").replace(",", " ")
        parts = raw.split()
        if len(parts) not in (2, 3):
            self._status("Write the edge like:  A B 4   (the weight is optional).",
                         self.colors["danger"])
            return None
        u, v, weight, given = parts[0], parts[1], 1, False
        if len(parts) == 3 and need_weight_ok:
            try:
                weight = int(parts[2])
            except ValueError:
                self._status("The weight must be a whole number, e.g. A B 4.", self.colors["danger"])
                return None
            if not 1 <= weight <= 999:
                self._status("Use a weight between 1 and 999.", self.colors["danger"])
                return None
            given = True
        return u, v, weight, given

    # ------------------------- build operations -------------------------
    def add_vertex_op(self):
        self.stop_animation()
        name = self.vertex_entry.get().strip() or self._next_name()
        if " " in name or "," in name:
            self._status("A vertex name cannot contain spaces or commas.", self.colors["danger"])
            return
        if len(name) > self.NAME_LIMIT:
            self._status(f"Keep vertex names to {self.NAME_LIMIT} characters or fewer.",
                         self.colors["danger"])
            return
        if name in self.graph.vertices:
            self._status(f"Vertex {name} already exists.", self.colors["warning"])
            return
        if len(self.graph.vertices) >= self.MAX_VERTICES:
            self._status(f"GRAPH FULL: maximum {self.MAX_VERTICES} vertices.", self.colors["danger"])
            self._speak("Graph is full.")
            return
        self._snapshot()
        self.graph.add_vertex(name)
        self.positions[name] = self._free_position()
        self.vertex_entry.delete(0, "end")
        self._log(f"ADD vertex {name}")
        self._refresh_view()
        self._status(f"Vertex {name} added. Drag it anywhere you like.", self.colors["secondary"])
        self._speak(f"Vertex {name} added.")

    def remove_vertex_op(self):
        self.stop_animation()
        name = self.vertex_entry.get().strip()
        if not name:
            self._status("Type the vertex name you want to remove.", self.colors["warning"])
            return
        if name not in self.graph.vertices:
            self._status(f"Vertex {name} does not exist.", self.colors["warning"])
            return
        degree_before = len(self.graph.edges)
        self._snapshot()
        self.graph.remove_vertex(name)
        self.positions.pop(name, None)
        self.vertex_entry.delete(0, "end")
        removed = degree_before - len(self.graph.edges)
        self._log(f"REMOVE vertex {name} (and {removed} edge(s))")
        self._refresh_view()
        self._status(f"Vertex {name} removed together with {removed} connected edge(s).",
                     self.colors["secondary"])
        self._speak(f"Vertex {name} removed.")

    def add_edge_op(self):
        self.stop_animation()
        parsed = self._parse_edge()
        if parsed is None:
            return
        u, v, weight, given = parsed
        for name in (u, v):
            if name not in self.graph.vertices:
                self._status(f"Vertex {name} does not exist. Add it first.", self.colors["warning"])
                return
        if u == v:
            self._status("Self-loops are not supported. Pick two different vertices.",
                         self.colors["warning"])
            return
        self._snapshot()
        state = self.graph.add_edge(u, v, weight)
        link = "→" if self.graph.directed else "—"
        self._log(f"EDGE {u} {link} {v}" + (f" (w={weight})" if self.graph.weighted else ""))
        self._refresh_view()
        note = ""
        if given and not self.graph.weighted:
            note = " The graph is unweighted, so the weight is not shown."
        verb = "added" if state == "added" else "updated (it already existed)"
        self._status(f"Edge {u} {link} {v} {verb}.{note}", self.colors["secondary"])
        self._speak(f"Edge from {u} to {v} {verb}.")

    def remove_edge_op(self):
        self.stop_animation()
        parsed = self._parse_edge(need_weight_ok=False)
        if parsed is None:
            return
        u, v = parsed[0], parsed[1]
        if not self.graph.has_edge(u, v):
            self._status(f"There is no edge between {u} and {v}.", self.colors["warning"])
            return
        self._snapshot()
        self.graph.remove_edge(u, v)
        self._log(f"REMOVE edge {u}-{v}")
        self._refresh_view()
        self._status(f"Edge {u}–{v} removed.", self.colors["secondary"])
        self._speak(f"Edge {u} {v} removed.")

    def toggle_directed(self):
        self.stop_animation()
        wanted = bool(self.directed_switch.get())
        self._snapshot()
        self.graph.set_directed(wanted)
        self._log("MODE -> " + ("DIRECTED" if wanted else "UNDIRECTED"))
        self._refresh_view()
        if wanted:
            self._status("Directed graph: edges now have a direction. Every old edge became "
                         "two arcs (one each way).", self.colors["secondary"])
            self._speak("Directed graph.")
        else:
            self._status("Undirected graph: opposite arcs were merged (the cheaper weight is kept).",
                         self.colors["warning"])
            self._speak("Undirected graph.")

    def toggle_weighted(self):
        self.stop_animation()
        wanted = bool(self.weighted_switch.get())
        self._snapshot()
        self.graph.weighted = wanted
        self._log("MODE -> " + ("WEIGHTED" if wanted else "UNWEIGHTED"))
        self._refresh_view()
        self._status("Weighted graph: edge costs are used by Dijkstra, Prim and Kruskal." if wanted
                     else "Unweighted graph: every edge costs 1 (weights are kept but hidden).",
                     self.colors["secondary"])

    def apply_layout(self, kind):
        self.stop_animation()
        if not self.graph.vertices:
            self._status("Add some vertices first.", self.colors["warning"])
            return
        self._snapshot()
        if kind == "circle":
            self.positions = circle_layout(self.graph.vertices)
        else:
            self.positions = spring_layout(self.graph.vertices, list(self.graph.edges))
        self._log(f"LAYOUT {kind}")
        self._refresh_view()
        self._status(f"{kind.capitalize()} layout applied.", self.colors["secondary"])

    def random_graph(self):
        self.stop_animation()
        self._snapshot()
        count = random.randint(6, 9)
        names = [chr(65 + i) for i in range(count)]
        graph = self.graph
        graph.clear()
        for name in names:
            graph.add_vertex(name)
        shuffled = names[:]
        random.shuffle(shuffled)
        for i in range(1, count):
            u, v = shuffled[i], shuffled[random.randrange(i)]
            if graph.directed and random.random() < 0.5:
                u, v = v, u
            graph.add_edge(u, v, random.randint(1, 9))
        for _ in range(random.randint(2, count)):
            u, v = random.sample(names, 2)
            if not graph.has_edge(u, v):
                graph.add_edge(u, v, random.randint(1, 9))
        self.positions = spring_layout(graph.vertices, list(graph.edges), seed=random.randint(1, 999))
        self._log(f"RANDOM graph: {count} vertices, {len(graph.edges)} edges")
        self._sync_menus()
        self._refresh_view()
        self._status(f"Random connected graph created ({count} vertices, {len(graph.edges)} edges).",
                     self.colors["secondary"])
        self._speak("Random graph created.")

    def _load(self, directed, weighted, edges, label, hint):
        self.stop_animation()
        self._snapshot()
        graph = self.graph
        graph.clear()
        graph.directed, graph.weighted = directed, weighted
        for u, v, weight in edges:
            graph.add_vertex(u)
            graph.add_vertex(v)
            graph.add_edge(u, v, weight)
        for switch, state in ((self.directed_switch, directed), (self.weighted_switch, weighted)):
            if state:
                switch.select()
            else:
                switch.deselect()
        self.positions = spring_layout(graph.vertices, list(graph.edges))
        self._log(f"EXAMPLE: {label}")
        self._refresh_view()
        self._status(f"{label} loaded. {hint}", self.colors["secondary"])
        self._speak(f"{label} loaded.")

    def load_weighted_example(self):
        edges = [("A", "B", 4), ("A", "C", 2), ("B", "C", 1), ("B", "D", 5), ("C", "D", 8),
                 ("C", "E", 10), ("D", "E", 2), ("D", "F", 6), ("E", "F", 3)]
        self._load(False, True, edges, "Weighted example",
                   "Try Dijkstra from A to F, or Prim / Kruskal for the minimum spanning tree.")

    def load_dag_example(self):
        edges = [("A", "B", 1), ("A", "C", 1), ("B", "D", 1), ("C", "D", 1),
                 ("D", "E", 1), ("C", "F", 1), ("F", "E", 1)]
        self._load(True, False, edges, "DAG example",
                   "Try Topological Sort. Add the edge E A to create a cycle and detect it.")

    def clear_graph(self):
        self.stop_animation()
        if not self.graph.vertices:
            self._status("The graph is already empty.")
            return
        if messagebox.askyesno("Clear Graph", "Remove every vertex and edge?"):
            self._snapshot()
            self.graph.clear()
            self.positions = {}
            self._log("CLEAR graph")
            self._refresh_view()
            self._status("Graph cleared.", self.colors["secondary"])
            self._speak("The graph has been cleared.")

    def clear_highlights(self):
        self.stop_animation()
        self._refresh_view()
        self._status("Highlights cleared.")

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

    # ---------------------------- algorithms ----------------------------
    def _finish(self, title, nodes, edges, badges=None, sequence=None,
                message="", color=None, speak=None):
        """Common ending of every algorithm: final picture, status, log, voice."""
        self._refresh_view(nodes=nodes, edges=edges, badges=badges, reset_sequence=False)
        self.sequence_label.configure(text=sequence or "")
        self._log(title + (": " + message if message else ""))
        self._status(message or title, color or self.colors["secondary"])
        self._speak(speak or message or title)

    def run_bfs(self):
        self.stop_animation()
        start = self._start_vertex()
        if start is None:
            return
        order, tree, frames = self.graph.bfs(start)
        missed = len(self.graph.vertices) - len(order)

        def commit():
            note = f" {missed} vertex(es) are not reachable." if missed else ""
            self._finish(f"BFS from {start}", {v: "done" for v in order},
                         {k: "current" for k in tree},
                         sequence="BFS ORDER:  " + "  →  ".join(order),
                         message=f"BFS visited {len(order)} vertex(es) level by level.{note}",
                         speak="Breadth first search finished.")

        self._run_animation(frames, commit)

    def run_dfs(self):
        self.stop_animation()
        start = self._start_vertex()
        if start is None:
            return
        order, tree, frames = self.graph.dfs(start)
        missed = len(self.graph.vertices) - len(order)

        def commit():
            note = f" {missed} vertex(es) are not reachable." if missed else ""
            self._finish(f"DFS from {start}", {v: "done" for v in order},
                         {k: "current" for k in tree},
                         sequence="DFS ORDER:  " + "  →  ".join(order),
                         message=f"DFS visited {len(order)} vertex(es), going as deep as possible.{note}",
                         speak="Depth first search finished.")

        self._run_animation(frames, commit)

    def run_dijkstra(self):
        self.stop_animation()
        start = self._start_vertex()
        if start is None:
            return
        target = self.target_menu.get()
        goal = target if target in self.graph.vertices else None
        dist, prev, path, frames = self.graph.dijkstra(start, goal)

        def commit():
            badges = {v: ("∞" if dist[v] == INF else str(dist[v])) for v in self.graph.vertices}
            if goal is None:
                reachable = [v for v in self.graph.vertices if dist[v] != INF]
                edges = {self.graph.key(p, c): "final" for c, p in prev.items()}
                table = ",  ".join(f"{v}={badges[v]}" for v in self.graph.vertices)
                self._finish(f"Dijkstra from {start}", {v: "done" for v in reachable}, edges,
                             badges, sequence="DISTANCES:  " + table,
                             message=f"Shortest distances from {start} are shown on the vertices.",
                             speak="Dijkstra finished.")
            elif path is None:
                self._finish(f"Dijkstra {start} to {goal}", {start: "done"}, {}, badges,
                             message=f"{goal} cannot be reached from {start}.",
                             color=self.colors["warning"], speak=f"{goal} is not reachable.")
            else:
                edges = {self.graph.key(a, b): "final" for a, b in zip(path, path[1:])}
                nodes = {v: "final" for v in path}
                cost = dist[goal]
                self._finish(f"Dijkstra {start} to {goal}", nodes, edges, badges,
                             sequence="SHORTEST PATH:  " + "  →  ".join(path) + f"   (cost {cost})",
                             message=f"Shortest path {' → '.join(path)} with total cost {cost}.",
                             speak=f"The shortest path costs {cost}.")

        self._run_animation(frames, commit)

    def _need_undirected(self, name):
        if self.graph.directed:
            self._status(f"{name} works on undirected graphs. Turn the Directed switch off.",
                         self.colors["warning"])
            return False
        if len(self.graph.vertices) < 2:
            self._status("Add at least two vertices and some edges first.", self.colors["warning"])
            return False
        return True

    def run_prim(self):
        self.stop_animation()
        if not self._need_undirected("Prim's MST"):
            return
        start = self._start_vertex()
        if start is None:
            return
        mst, total, inside, frames = self.graph.prim(start)

        def commit():
            cover = len(inside)
            count = len(self.graph.vertices)
            note = "" if cover == count else f" The graph is disconnected: only {cover} of {count} vertices are covered."
            self._finish(f"Prim from {start}", {v: "done" for v in inside},
                         {k: "final" for k in mst},
                         sequence=f"MST EDGES:  " + ",  ".join(f"{a}–{b}" for a, b in mst)
                                  + f"   (total {total})",
                         message=f"Minimum spanning tree weight = {total}.{note}",
                         speak=f"Minimum spanning tree weight is {total}.")

        self._run_animation(frames, commit)

    def run_kruskal(self):
        self.stop_animation()
        if not self._need_undirected("Kruskal's MST"):
            return
        if not self.graph.edges:
            self._status("Add some edges first.", self.colors["warning"])
            return
        mst, total, frames = self.graph.kruskal()

        def commit():
            covered = {v for edge in mst for v in edge}
            self._finish("Kruskal MST", {v: "done" for v in covered},
                         {k: "final" for k in mst},
                         sequence="MST EDGES:  " + ",  ".join(f"{a}–{b}" for a, b in mst)
                                  + f"   (total {total})",
                         message=f"Minimum spanning tree weight = {total} using {len(mst)} edge(s).",
                         speak=f"Minimum spanning tree weight is {total}.")

        self._run_animation(frames, commit)

    def run_topological(self):
        self.stop_animation()
        if not self.graph.directed:
            self._status("Topological sort needs a directed graph. Turn the Directed switch on.",
                         self.colors["warning"])
            return
        if not self.graph.vertices:
            self._status("Add some vertices first.", self.colors["warning"])
            return
        order, is_dag, frames = self.graph.topological_sort()

        def commit():
            if is_dag:
                self._finish("Topological sort", {v: "done" for v in order}, {},
                             sequence="TOPOLOGICAL ORDER:  " + "  →  ".join(order),
                             message="Valid topological order found (every edge points forward).",
                             speak="Topological order found.")
            else:
                stuck = [v for v in self.graph.vertices if v not in order]
                self._finish("Topological sort", {**{v: "done" for v in order},
                                                  **{v: "bad" for v in stuck}}, {},
                             sequence="NO ORDER POSSIBLE",
                             message=("The graph has a cycle, so no topological order exists. "
                                      f"Stuck vertices: {', '.join(stuck)}."),
                             color=self.colors["danger"], speak="The graph has a cycle.")

        self._run_animation(frames, commit)

    def run_cycle(self):
        self.stop_animation()
        if not self.graph.vertices:
            self._status("Add some vertices first.", self.colors["warning"])
            return
        cycle = self.graph.find_cycle()
        if cycle is None:
            self._finish("Cycle detection", {}, {},
                         message="No cycle found: the graph is acyclic.",
                         speak="No cycle found.")
            return
        ring = cycle + [cycle[0]]
        edges = {}
        for a, b in zip(ring, ring[1:]):
            key = self.graph.existing_key(a, b)
            if key:
                edges[key] = "bad"
        link = " → " if self.graph.directed else " — "
        self._finish("Cycle detection", {v: "bad" for v in cycle}, edges,
                     sequence="CYCLE:  " + link.join(ring),
                     message=f"Cycle found: {link.join(ring)}", color=self.colors["danger"],
                     speak="A cycle was found.")

    def run_components(self):
        self.stop_animation()
        if not self.graph.vertices:
            self._status("Add some vertices first.", self.colors["warning"])
            return
        parts = self.graph.components()
        nodes = {}
        for number, part in enumerate(parts):
            for vertex in part:
                nodes[vertex] = f"c{number}"
        name = "strongly connected component(s)" if self.graph.directed else "connected component(s)"
        sequence = "   ".join(f"[{', '.join(part)}]" for part in parts)
        self._finish("Components", nodes, {}, sequence=sequence,
                     message=f"Found {len(parts)} {name}. Each one has its own colour.",
                     speak=f"Found {len(parts)} components.")

    def run_bipartite(self):
        self.stop_animation()
        if not self.graph.vertices:
            self._status("Add some vertices first.", self.colors["warning"])
            return
        ok, color, clash = self.graph.bipartite()
        if ok:
            left = [v for v in self.graph.vertices if color[v] == 0]
            right = [v for v in self.graph.vertices if color[v] == 1]
            self._finish("Bipartite check", {v: f"c{color[v]}" for v in color}, {},
                         sequence=f"SET 1: {{{', '.join(left)}}}    SET 2: {{{', '.join(right)}}}",
                         message="The graph IS bipartite: it can be split into two sets.",
                         speak="The graph is bipartite.")
        else:
            key = self.graph.existing_key(*clash)
            self._finish("Bipartite check", {v: "bad" for v in clash},
                         {key: "bad"} if key else {},
                         message=f"NOT bipartite: {clash[0]} and {clash[1]} are linked but would get "
                                 "the same colour (an odd cycle exists).",
                         color=self.colors["danger"], speak="The graph is not bipartite.")

    # ----------------------------- Animation ----------------------------
    def _run_animation(self, frames, commit):
        """Play frames one by one, then run `commit` (which shows the result)."""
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
            self._render_graph(frame["nodes"], frame["edges"], frame["badges"])
            self._status(f"Step {self.anim_index}/{len(self.anim_frames)}: {frame['msg']}",
                         self.colors["warning"])
            self.animation_job = self.after(self._delay(), self._animation_tick)
            return
        commit = self.pending_commit
        self.pending_commit = None
        self.anim_frames = []
        if commit:
            commit()

    def stop_animation(self, commit=True):
        """Stop playing. A pending algorithm result is shown instantly."""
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
        self._speak("AlgoVision graph voice assistant is on.")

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
            print(f"[GraphVisualizer] Voice error: {error}")
        finally:
            if engine is not None:
                try:
                    engine.stop()
                except Exception:
                    pass

    def _speak(self, phrase):
        if self.voice_enabled and self.voice_available:
            self.voice_queue.put(phrase)

    # --------------------------- Mouse dragging --------------------------
    def _vertex_at(self, event):
        best, best_distance = None, self.PICK_RADIUS
        for name, position in self.positions.items():
            x, y = self.ax.transData.transform(position)
            distance = math.hypot(x - event.x, y - event.y)
            if distance <= best_distance:
                best, best_distance = name, distance
        return best

    def _on_press(self, event):
        try:
            if event.inaxes is not self.ax or event.button != 1 or self.pending_commit:
                return
            self.drag_name = self._vertex_at(event)
        except Exception:
            self.drag_name = None

    def _on_motion(self, event):
        if self.drag_name is None or event.inaxes is not self.ax or event.xdata is None:
            return
        try:
            self.positions[self.drag_name] = (min(max(event.xdata, 0.05), 0.95),
                                              min(max(event.ydata, 0.06), 0.94))
            self._render_graph(*self._last_render)
        except Exception:
            self.drag_name = None

    def _on_release(self, _event):
        self.drag_name = None

    # --------------------------- Visualization --------------------------
    def _role_color(self, role):
        colors = self.colors
        base = {"current": colors["warning"], "done": colors["accent"],
                "frontier": colors["secondary"], "final": colors["secondary"],
                "bad": colors["danger"]}
        if role in base:
            return base[role]
        if isinstance(role, str) and role[:1] == "c" and role[1:].isdigit():
            return self.PALETTE[int(role[1:]) % len(self.PALETTE)]
        return colors["primary"]

    @staticmethod
    def _is_light(color):
        red, green, blue = (int(color[i:i + 2], 16) for i in (1, 3, 5))
        return (0.299 * red + 0.587 * green + 0.114 * blue) > 165

    def _refresh_view(self, nodes=None, edges=None, badges=None, reset_sequence=True):
        graph = self.graph
        self._sync_menus()
        self._render_graph(nodes, edges, badges)
        count = len(graph.vertices)
        self.stats.configure(
            text=f"● GRAPH   |   {count}/{self.MAX_VERTICES} vertices   |   {len(graph.edges)} edges")
        self.mode_text.configure(
            text=("DIRECTED" if graph.directed else "UNDIRECTED") + "  •  "
                 + ("WEIGHTED" if graph.weighted else "UNWEIGHTED"))
        self.vertex_value.configure(text=str(count))
        self.edge_value.configure(text=str(len(graph.edges)))
        self.density_value.configure(text=f"{graph.density():.2f}")
        self.component_value.configure(text=str(graph.weak_component_count()))
        has_cycle = graph.find_cycle() is not None if count else False
        self.cycle_value.configure(
            text="YES" if has_cycle else "NO",
            text_color=self.colors["danger"] if has_cycle else self.colors["secondary"])
        self._update_representation()
        if reset_sequence:
            self.sequence_label.configure(
                text="Run an algorithm to see its result here." if count else "")

    def _update_representation(self):
        graph = self.graph
        names = graph.vertices
        lines = []
        if not names:
            lines.append("(empty graph)")
        elif self.repr_selector.get() == "Adjacency List":
            width = max(len(v) for v in names)
            for vertex in names:
                if graph.directed:
                    incoming, outgoing = graph.degree(vertex)
                    info = f"[in {incoming}, out {outgoing}]"
                else:
                    info = f"[deg {graph.degree(vertex)}]"
                targets = ", ".join(f"{v}({w})" if graph.weighted else v
                                    for v, w in graph.neighbors(vertex)) or "-"
                lines.append(f"{vertex.ljust(width)} {info} → {targets}")
        else:
            cell = max(3, max(len(v) for v in names) + 1)
            matrix = graph.adjacency_matrix()
            lines.append(" " * cell + "".join(v.rjust(cell) for v in names))
            for vertex, row in zip(names, matrix):
                lines.append(vertex.rjust(cell) + "".join(str(item).rjust(cell) for item in row))
        self.repr_box.configure(state="normal")
        self.repr_box.delete("1.0", "end")
        self.repr_box.insert("end", "\n".join(lines))
        self.repr_box.configure(state="disabled")

    def _curve_label_point(self, first, second, rad):
        """Data-space midpoint of an arc3 curve between two data points."""
        transform = self.ax.transData
        x1, y1 = transform.transform(first)
        x2, y2 = transform.transform(second)
        mid_x, mid_y = (x1 + x2) / 2, (y1 + y2) / 2
        dx, dy = x2 - x1, y2 - y1
        point = (mid_x + 0.5 * rad * dy, mid_y - 0.5 * rad * dx)
        return tuple(transform.inverted().transform(point))

    def _render_graph(self, nodes=None, edges=None, badges=None):
        """Draw the graph. nodes/edges: {item: role}, badges: {vertex: text}."""
        colors = self.colors
        nodes = nodes or {}
        edges = edges or {}
        badges = badges or {}
        self._last_render = (nodes, edges, badges)
        graph = self.graph
        self.ax.clear()
        self.ax.set_facecolor(colors["surface"])
        self.fig.patch.set_facecolor(colors["surface"])
        self.ax.axis("off")
        self.ax.set_xlim(0, 1)
        self.ax.set_ylim(0, 1)

        if not graph.vertices:
            self.ax.text(0.5, 0.56, "The graph is empty", ha="center", va="center",
                         color=colors["text"], fontsize=15, fontweight="bold")
            self.ax.text(0.5, 0.46, "Add vertices and edges, or load an example.",
                         ha="center", va="center", color=colors["muted"], fontsize=10)
            self.canvas.draw_idle()
            return

        for name in graph.vertices:
            if name not in self.positions:
                self.positions[name] = self._free_position()

        diameter = 46 if len(graph.vertices) <= 8 else 40
        shrink = diameter / 2 + 1.5

        for key, stored in graph.edges.items():
            u, v = key
            role = edges.get(key)
            color = self._role_color(role) if role else colors["muted"]
            width = 3.4 if role else 1.9
            alpha = 1.0 if role else 0.6
            rad = 0.22 if (graph.directed and (v, u) in graph.edges) else 0.0
            self.ax.annotate(
                "", xy=self.positions[v], xytext=self.positions[u], zorder=1,
                arrowprops=dict(arrowstyle="-|>" if graph.directed else "-",
                                color=color, lw=width, alpha=alpha,
                                shrinkA=shrink, shrinkB=shrink, mutation_scale=18,
                                connectionstyle=f"arc3,rad={rad}"))
            if graph.weighted:
                label_x, label_y = self._curve_label_point(
                    self.positions[u], self.positions[v], rad)
                self.ax.text(label_x, label_y, str(stored), ha="center", va="center",
                             fontsize=9, fontweight="bold", zorder=2,
                             color=color if role else colors["text"],
                             bbox=dict(boxstyle="round,pad=0.22", fc=colors["surface"],
                                       ec=color if role else colors["border"], lw=1))

        xs = [self.positions[v][0] for v in graph.vertices]
        ys = [self.positions[v][1] for v in graph.vertices]
        faces = [self._role_color(nodes.get(v)) if v in nodes else colors["primary"]
                 for v in graph.vertices]
        self.ax.scatter(xs, ys, s=diameter ** 2, c=faces, edgecolors="#FFFFFF",
                        linewidths=1.2, zorder=3)
        for vertex, face in zip(graph.vertices, faces):
            x, y = self.positions[vertex]
            self.ax.text(x, y, vertex, ha="center", va="center", zorder=4,
                         color="#0B1220" if self._is_light(face) else "#FFFFFF",
                         fontsize=11 if len(vertex) <= 2 else 9, fontweight="bold")
            if vertex in badges:
                self.ax.annotate(badges[vertex], (x, y),
                                 xytext=(diameter * 0.5, diameter * 0.5),
                                 textcoords="offset points", ha="left", va="bottom",
                                 fontsize=9, fontweight="bold", zorder=5,
                                 color=colors["warning"],
                                 bbox=dict(boxstyle="round,pad=0.18", fc=colors["surface"],
                                           ec="none", alpha=0.85))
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
    root.title("AlgoVision — Graph Lab")
    root.geometry("1500x920")
    app = GraphVisualizer(root)
    app.pack(fill="both", expand=True, padx=8, pady=8)
    root.mainloop()
