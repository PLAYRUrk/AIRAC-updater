"""Reusable custom widgets."""

import customtkinter as ctk
from typing import Optional


# Dark color scheme — muted, minimal contrast
COLORS = {
    "bg_dark": "#0d0d0d",
    "bg_card": "#161616",
    "bg_sidebar": "#111111",
    "bg_input": "#1c1c1c",
    "accent": "#6e3c8a",
    "accent_hover": "#7d4e96",
    "green": "#2e7d32",
    "yellow": "#9e8520",
    "red": "#8b2030",
    "gray": "#484848",
    "text": "#a0a0a0",
    "text_dim": "#585858",
    "text_bright": "#c8c8c8",
    "border": "#222222",
}


class SimCard(ctk.CTkFrame):
    """Card widget showing a simulator's AIRAC status."""

    def __init__(self, master, name: str, path: str, cycle: Optional[str],
                 status: str, selected: bool = False, on_toggle=None, **kwargs):
        super().__init__(master, fg_color=COLORS["bg_card"],
                         corner_radius=8, border_width=1,
                         border_color=COLORS["border"], **kwargs)

        self._selected = selected
        self._on_toggle = on_toggle
        self._name = name

        # Main layout
        self.grid_columnconfigure(1, weight=1)

        # Checkbox
        self.checkbox_var = ctk.BooleanVar(value=selected)
        self.checkbox = ctk.CTkCheckBox(
            self, text="", variable=self.checkbox_var,
            command=self._on_check,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            border_color=COLORS["gray"],
            checkmark_color=COLORS["text_bright"],
            width=24,
        )
        self.checkbox.grid(row=0, column=0, rowspan=2, padx=(12, 8), pady=12)

        # Name
        self.name_label = ctk.CTkLabel(
            self, text=name,
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=COLORS["text_bright"],
            anchor="w",
        )
        self.name_label.grid(row=0, column=1, padx=4, pady=(12, 0), sticky="w")

        # Path
        display_path = path if len(path) <= 55 else "..." + path[-52:]
        self.path_label = ctk.CTkLabel(
            self, text=display_path,
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_dim"],
            anchor="w",
        )
        self.path_label.grid(row=1, column=1, padx=4, pady=(0, 12), sticky="w")

        # Status frame (right side)
        status_frame = ctk.CTkFrame(self, fg_color="transparent")
        status_frame.grid(row=0, column=2, rowspan=2, padx=12, pady=12)

        # Cycle label
        cycle_text = cycle if cycle else "—"
        self.cycle_label = ctk.CTkLabel(
            status_frame, text=cycle_text,
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"],
        )
        self.cycle_label.pack()

        # Status indicator
        status_color = {
            "current": COLORS["green"],
            "outdated": COLORS["yellow"],
            "unknown": COLORS["gray"],
            "not_found": COLORS["red"],
        }.get(status, COLORS["gray"])

        status_text = {
            "current": "Актуален",
            "outdated": "Устарел",
            "unknown": "Неизвестно",
            "not_found": "Не найден",
        }.get(status, status)

        self.status_label = ctk.CTkLabel(
            status_frame, text=status_text,
            font=ctk.CTkFont(size=11),
            text_color=status_color,
        )
        self.status_label.pack()

    def _on_check(self):
        if self._on_toggle:
            self._on_toggle(self._name, self.checkbox_var.get())

    def set_enabled(self, enabled: bool):
        if enabled:
            self.checkbox.configure(state="normal")
        else:
            self.checkbox_var.set(False)
            self.checkbox.configure(state="disabled")


class SectionHeader(ctk.CTkFrame):
    """Section header with title."""

    def __init__(self, master, title: str, subtitle: str = "", **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(0, weight=1)

        self.title_label = ctk.CTkLabel(
            self, text=title,
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text_bright"],
            anchor="w",
        )
        self.title_label.grid(row=0, column=0, sticky="w")

        if subtitle:
            self.subtitle_label = ctk.CTkLabel(
                self, text=subtitle,
                font=ctk.CTkFont(size=11),
                text_color=COLORS["text_dim"],
                anchor="w",
            )
            self.subtitle_label.grid(row=1, column=0, sticky="w")
