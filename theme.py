"""AlgoNova - theme, colours and branding.

Everything that decides how the application looks or what it is called lives
in this ONE file. Change a value here and the whole application follows.

main.py imports:  APP_NAME, APP_SUBTITLE, COLORS, DARK_COLORS, FONT  (as before)
plus the new names below.
"""

# ------------------------------------------------------------------ branding
APP_NAME = "AlgoNova"
APP_SUBTITLE = "DATA STRUCTURES & ALGORITHMS STUDIO"
TAGLINE = "See every algorithm come alive"
VERSION = "2.0"

DEVELOPER_NAME = "SADIA PERVEEN"          # <-- developer name shown everywhere
DEVELOPER_ROLE = "Developer & Designer"   # <-- small line under the name

FONT = "Segoe UI"

# -------------------------------------------------------------- dark (black)
# Deep black base with a mint-green accent for a strong, modern contrast.
DARK_COLORS = {
    "background": "#04070D",
    "sidebar": "#070B14",
    "sidebar_hover": "#122033",
    "surface": "#0B121D",
    "surface_alt": "#111B2B",
    "border": "#1B2A40",
    "text": "#EAF1FB",
    "muted": "#8EA0B9",
    "accent": "#19E3B1",
    "success": "#2EE6A6",
    "primary": "#4C8DFF",
    "secondary": "#19E3B1",
    "violet": "#8B7CF6",
    "warning": "#FFB454",
    "danger": "#FF6B81",
    "hero": "#07111D",
    "on_accent": "#03130F",
}

# --------------------------------------------------------------------- light
COLORS = {
    "background": "#EDF2F8",
    "sidebar": "#070B14",
    "sidebar_hover": "#14233A",
    "surface": "#FFFFFF",
    "surface_alt": "#E6EDF6",
    "border": "#D2DDEA",
    "text": "#0E1A2B",
    "muted": "#5B6F8C",
    "accent": "#00A884",
    "success": "#0FA97A",
    "primary": "#2F6FE4",
    "secondary": "#00A884",
    "violet": "#6F55DB",
    "warning": "#D9811A",
    "danger": "#DD4458",
    "hero": "#0A1626",
    "on_accent": "#FFFFFF",
}

# ------------------------------------------------ colours for the visualizers
# The visualizer labs (stack, queue, tree, graph, searching, sorting) are
# always drawn on this dark palette so charts stay readable in both themes.
MODULE_COLORS = {
    "surface": "#0B121D",
    "surface_alt": "#111B2B",
    "primary": "#4C8DFF",
    "secondary": "#19E3B1",
    "accent": "#8B7CF6",
    "text": "#EAF1FB",
    "muted": "#8EA0B9",
    "border": "#1B2A40",
    "danger": "#FF6B81",
    "warning": "#FFB454",
}
MODULE_BACKGROUND = "#04070D"
