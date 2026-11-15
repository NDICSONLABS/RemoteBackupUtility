"""Deep midnight slate palette and CustomTkinter widget factories."""
from datetime import datetime

import customtkinter as ctk

# Surface hierarchy
CANVAS = "#0b1120"
SURFACE = "#0f172a"
CARD = "#111827"
BORDER = "#1e293b"
FIELD = "#0b1120"
FIELD_BORDER = "#334155"
SECONDARY = "#1e293b"
SECONDARY_HOVER = "#273449"

# Accent & text
ACCENT = "#2563eb"
ACCENT_HOVER = "#1d4ed8"
TEXT = "#f8fafc"
MUTED = "#94a3b8"
LOG_TEXT = "#cbd5e1"

# Status colors
OK_BG, OK_FG = "#064e3b", "#34d399"
ERR_BG, ERR_FG = "#450a0a", "#f87171"
WARN_BG, WARN_FG = "#451a03", "#fbbf24"

FONT = "Segoe UI"
MONO = "Consolas"
F_TITLE = (FONT, 22, "bold")
F_H2 = (FONT, 16, "bold")
F_BODY = (FONT, 13)
F_SMALL = (FONT, 12)
F_BIG = (FONT, 24, "bold")
F_MONO = (MONO, 12)
F_PILL = (FONT, 12, "bold")

_PILL_COLORS = {
    "ok": (OK_BG, OK_FG),
    "err": (ERR_BG, ERR_FG),
    "warn": (WARN_BG, WARN_FG),
    "muted": (SECONDARY, MUTED),
}


# ------------------------------------------------------------------ containers
def card(master, **kwargs):
    return ctk.CTkFrame(master, fg_color=CARD, border_width=1,
                        border_color=BORDER, corner_radius=12, **kwargs)


def scroll(master, **kwargs):
    return ctk.CTkScrollableFrame(master, fg_color="transparent", **kwargs)


def tabview(master, **kwargs):
    return ctk.CTkTabview(master, fg_color=SURFACE, corner_radius=10,
                          border_width=1, border_color=BORDER,
                          segmented_button_fg_color=FIELD,
                          segmented_button_selected_color=ACCENT,
                          segmented_button_selected_hover_color=ACCENT_HOVER,
                          segmented_button_unselected_color=FIELD,
                          segmented_button_unselected_hover_color=SECONDARY,
                          text_color=TEXT, **kwargs)


# ---------------------------------------------------------------------- labels
def title(master, text):
    return ctk.CTkLabel(master, text=text, font=F_TITLE, text_color=TEXT)


def section(master, text):
    return ctk.CTkLabel(master, text=text, font=F_H2, text_color=TEXT)


def muted(master, text, **kwargs):
    return ctk.CTkLabel(master, text=text, font=F_SMALL, text_color=MUTED, **kwargs)


def body(master, text, **kwargs):
    return ctk.CTkLabel(master, text=text, font=F_BODY, text_color=TEXT, **kwargs)


def pill(master, text, kind="muted"):
    background, foreground = _PILL_COLORS[kind]
    return ctk.CTkLabel(master, text=f"  {text}  ", font=F_PILL,
                        corner_radius=10, height=26,
                        fg_color=background, text_color=foreground)


def set_pill(widget, text, kind):
    background, foreground = _PILL_COLORS[kind]
    widget.configure(text=f"  {text}  ", fg_color=background, text_color=foreground)


# --------------------------------------------------------------------- controls
def primary_button(master, text, command=None, **kwargs):
    return ctk.CTkButton(master, text=text, command=command, height=34,
                         corner_radius=8, fg_color=ACCENT,
                         hover_color=ACCENT_HOVER, text_color="#ffffff",
                         font=(FONT, 13, "bold"), **kwargs)


def secondary_button(master, text, command=None, **kwargs):
    return ctk.CTkButton(master, text=text, command=command, height=34,
                         corner_radius=8, fg_color=SECONDARY,
                         hover_color=SECONDARY_HOVER, text_color=TEXT,
                         font=F_BODY, **kwargs)


def danger_button(master, text, command=None, **kwargs):
    return ctk.CTkButton(master, text=text, command=command, height=34,
                         corner_radius=8, fg_color=ERR_BG,
                         hover_color="#7f1d1d", text_color=ERR_FG,
                         font=F_BODY, **kwargs)


def entry(master, placeholder="", show=None, **kwargs):
    options = dict(height=32, corner_radius=8, fg_color=FIELD,
                   border_width=1, border_color=FIELD_BORDER,
                   text_color=TEXT, placeholder_text_color=MUTED,
                   font=F_BODY, placeholder_text=placeholder)
    if show:
        options["show"] = show
    options.update(kwargs)
    return ctk.CTkEntry(master, **options)


def option_menu(master, values, command=None, **kwargs):
    return ctk.CTkOptionMenu(master, values=values, command=command, height=32,
                             corner_radius=8, anchor="w", font=F_BODY,
                             fg_color=FIELD, button_color=FIELD_BORDER,
                             button_hover_color=ACCENT, text_color=TEXT,
                             dropdown_fg_color=SURFACE,
                             dropdown_hover_color=SECONDARY,
                             dropdown_text_color=TEXT, **kwargs)


def switch(master, text, command=None, **kwargs):
    return ctk.CTkSwitch(master, text=text, command=command, font=F_BODY,
                         text_color=TEXT, progress_color=ACCENT,
                         fg_color=FIELD_BORDER, button_color=TEXT,
                         button_hover_color=MUTED, **kwargs)


def checkbox(master, text, command=None, **kwargs):
    return ctk.CTkCheckBox(master, text=text, command=command, font=F_BODY,
                           text_color=TEXT, fg_color=ACCENT,
                           hover_color=ACCENT_HOVER, border_color=FIELD_BORDER,
                           border_width=2, checkbox_width=18,
                           checkbox_height=18, corner_radius=6, **kwargs)


def progress(master, height=14):
    return ctk.CTkProgressBar(master, height=height, corner_radius=8,
                              fg_color=SECONDARY, progress_color=ACCENT)


# ------------------------------------------------------------------- text boxes
def log_box(master, height=180, **kwargs):
    box = ctk.CTkTextbox(master, height=height, fg_color=FIELD,
                         border_width=1, border_color=FIELD_BORDER,
                         corner_radius=8, font=F_MONO, text_color=LOG_TEXT,
                         wrap="word", **kwargs)
    box.configure(state="disabled")
    return box


def append_log(box, line):
    box.configure(state="normal")
    box.insert("end", line + "\n")
    if int(box.index("end-1c").split(".")[0]) > 2500:
        box.delete("1.0", "500.0")
    box.see("end")
    box.configure(state="disabled")


def set_text(box, text):
    box.configure(state="normal")
    box.delete("1.0", "end")
    box.insert("1.0", text)
    box.configure(state="disabled")


# ------------------------------------------------------------------ formatting
def human_size(value):
    try:
        size = float(value or 0)
    except (TypeError, ValueError):
        return "0 B"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024


def stamp():
    return datetime.now().strftime("%H:%M:%S")