"""Settings dialog for custom simulator paths."""

import customtkinter as ctk
from tkinter import filedialog
from typing import Dict

from .widgets import COLORS


class SettingsDialog(ctk.CTkToplevel):
    """Dialog for configuring custom simulator paths and preferences."""

    TARGETS = [
        ("xplane11", "X-Plane 11"),
        ("xplane12", "X-Plane 12"),
        ("msfs2020", "MSFS 2020"),
        ("littlenavmap", "Little NavMap"),
        ("pmdg737", "PMDG 737"),
        ("pmdg777", "PMDG 777"),
        ("toliss_a320", "ToLiss A320"),
        ("toliss_a321", "ToLiss A321"),
        ("ixeg_737", "IXEG 737-300"),
    ]

    def __init__(self, master, config: dict, on_save=None):
        super().__init__(master)
        self.title("Настройки")
        self.geometry("600x500")
        self.configure(fg_color=COLORS["bg_dark"])
        self.resizable(False, False)

        self._config = config
        self._on_save = on_save
        self._path_vars: Dict[str, ctk.StringVar] = {}

        self.transient(master)
        self.grab_set()

        self._build_ui()

    def _build_ui(self):
        title = ctk.CTkLabel(
            self, text="Настройки путей",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text_bright"],
        )
        title.pack(pady=(16, 4))

        subtitle = ctk.CTkLabel(
            self, text="Укажите пути к симуляторам (пустое поле = автопоиск)",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_dim"],
        )
        subtitle.pack(pady=(0, 12))

        scroll = ctk.CTkScrollableFrame(
            self, fg_color=COLORS["bg_card"],
            corner_radius=8,
            scrollbar_button_color=COLORS["gray"],
            scrollbar_button_hover_color=COLORS["accent"],
        )
        scroll.pack(fill="both", expand=True, padx=16, pady=(0, 8))
        scroll.grid_columnconfigure(1, weight=1)

        custom_paths = self._config.get("custom_paths", {})

        for i, (target_id, label) in enumerate(self.TARGETS):
            row_label = ctk.CTkLabel(
                scroll, text=label,
                font=ctk.CTkFont(size=12),
                text_color=COLORS["text"],
                anchor="w",
            )
            row_label.grid(row=i, column=0, padx=(8, 4), pady=6, sticky="w")

            var = ctk.StringVar(value=custom_paths.get(target_id, ""))
            self._path_vars[target_id] = var

            entry = ctk.CTkEntry(
                scroll, textvariable=var,
                fg_color=COLORS["bg_input"],
                border_color=COLORS["border"],
                text_color=COLORS["text"],
                placeholder_text="Авто...",
                placeholder_text_color=COLORS["text_dim"],
            )
            entry.grid(row=i, column=1, padx=4, pady=6, sticky="ew")

            browse_btn = ctk.CTkButton(
                scroll, text="...", width=32,
                fg_color=COLORS["gray"],
                hover_color=COLORS["accent"],
                text_color=COLORS["text_bright"],
                command=lambda v=var: self._browse(v),
            )
            browse_btn.grid(row=i, column=2, padx=(4, 8), pady=6)

        self._backup_var = ctk.BooleanVar(value=self._config.get("backup_enabled", True))
        backup_check = ctk.CTkCheckBox(
            self, text="Резервное копирование перед обновлением",
            variable=self._backup_var,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            checkmark_color=COLORS["text_bright"],
        )
        backup_check.pack(pady=8)

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(pady=(0, 16))

        save_btn = ctk.CTkButton(
            btn_frame, text="Сохранить",
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["text_bright"],
            command=self._save,
        )
        save_btn.pack(side="left", padx=8)

        cancel_btn = ctk.CTkButton(
            btn_frame, text="Отмена",
            fg_color=COLORS["gray"],
            hover_color=COLORS["border"],
            text_color=COLORS["text"],
            command=self.destroy,
        )
        cancel_btn.pack(side="left", padx=8)

    def _browse(self, var: ctk.StringVar):
        path = filedialog.askdirectory(title="Выберите папку")
        if path:
            var.set(path)

    def _save(self):
        custom_paths = {}
        for target_id, var in self._path_vars.items():
            val = var.get().strip()
            if val:
                custom_paths[target_id] = val

        self._config["custom_paths"] = custom_paths
        self._config["backup_enabled"] = self._backup_var.get()

        if self._on_save:
            self._on_save(self._config)

        self.destroy()
