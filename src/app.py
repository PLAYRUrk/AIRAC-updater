"""Main application window."""

import logging
import shutil
import threading
import time
from datetime import date
from pathlib import Path
from tkinter import messagebox
from typing import Dict, List, Optional

import customtkinter as ctk

from .core.airac_cycle import cycle_from_date, cycle_effective_date, cycle_expiry_date
from .core.config import load_config, save_config
from .core.scanner import DetectedTarget, scan_all
from .core.sources import (
    AiracSource, SourceFile,
    check_all_sources, download_file, find_file_for_target,
)
from .ui.settings_dialog import SettingsDialog
from .ui.widgets import COLORS, SectionHeader, SimCard

logger = logging.getLogger(__name__)


class App(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.title("AIRAC Updater")
        self.geometry("1050x720")
        self.minsize(900, 600)
        self.configure(fg_color=COLORS["bg_dark"])

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._config = load_config()
        self._detected: List[DetectedTarget] = []
        self._sources: List[AiracSource] = []
        self._active_source: Optional[AiracSource] = None
        self._sim_cards: List[SimCard] = []
        self._selected_targets: Dict[str, bool] = {}
        self._temp_dirs: List[Path] = []

        self._build_layout()

        self.after(200, self._run_scan)
        self.after(400, self._check_sources)

    def _build_layout(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_sidebar()

        self._content = ctk.CTkFrame(self, fg_color=COLORS["bg_dark"], corner_radius=0)
        self._content.grid(row=0, column=1, sticky="nsew")
        self._content.grid_columnconfigure(0, weight=1)
        self._content.grid_rowconfigure(2, weight=1)

        self._build_source_panel()
        self._build_sim_panel()
        self._build_update_panel()

    # ── Sidebar ──

    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, width=230, fg_color=COLORS["bg_sidebar"], corner_radius=0)
        sb.grid(row=0, column=0, sticky="nsew")
        sb.grid_propagate(False)

        logo = ctk.CTkFrame(sb, fg_color="transparent")
        logo.pack(fill="x", padx=20, pady=(24, 0))
        ctk.CTkLabel(logo, text="AIRAC", font=ctk.CTkFont(size=24, weight="bold"),
                     text_color=COLORS["text_bright"], anchor="w").pack(anchor="w")
        ctk.CTkLabel(logo, text="Updater", font=ctk.CTkFont(size=14),
                     text_color=COLORS["text_dim"], anchor="w").pack(anchor="w")

        ctk.CTkFrame(sb, fg_color=COLORS["border"], height=1).pack(fill="x", padx=16, pady=(16, 12))

        current_cycle = cycle_from_date(date.today())
        eff = cycle_effective_date(current_cycle)
        exp = cycle_expiry_date(current_cycle)

        info = ctk.CTkFrame(sb, fg_color=COLORS["bg_card"], corner_radius=8,
                            border_width=1, border_color=COLORS["border"])
        info.pack(fill="x", padx=12, pady=(0, 12))
        ctk.CTkLabel(info, text="Текущий цикл", font=ctk.CTkFont(size=11),
                     text_color=COLORS["text_dim"]).pack(pady=(10, 0))
        ctk.CTkLabel(info, text=current_cycle, font=ctk.CTkFont(size=26, weight="bold"),
                     text_color=COLORS["green"]).pack()
        ctk.CTkLabel(info, text=f"{eff:%d.%m.%Y} — {exp:%d.%m.%Y}",
                     font=ctk.CTkFont(size=10), text_color=COLORS["text_dim"]).pack(pady=(0, 10))

        ctk.CTkFrame(sb, fg_color=COLORS["border"], height=1).pack(fill="x", padx=16, pady=(4, 12))

        self._scan_btn = ctk.CTkButton(
            sb, text="Сканировать", fg_color=COLORS["bg_card"],
            hover_color=COLORS["border"], text_color=COLORS["text"],
            font=ctk.CTkFont(size=13), height=36, anchor="w", command=self._run_scan)
        self._scan_btn.pack(fill="x", padx=12, pady=2)

        self._check_btn = ctk.CTkButton(
            sb, text="Проверить обновления", fg_color=COLORS["bg_card"],
            hover_color=COLORS["border"], text_color=COLORS["text"],
            font=ctk.CTkFont(size=13), height=36, anchor="w", command=self._check_sources)
        self._check_btn.pack(fill="x", padx=12, pady=2)

        ctk.CTkButton(
            sb, text="Настройки", fg_color=COLORS["bg_card"],
            hover_color=COLORS["border"], text_color=COLORS["text"],
            font=ctk.CTkFont(size=13), height=36, anchor="w", command=self._open_settings,
        ).pack(fill="x", padx=12, pady=2)

        ctk.CTkFrame(sb, fg_color="transparent").pack(expand=True)

    # ── Source Panel ──

    def _build_source_panel(self):
        panel = ctk.CTkFrame(self._content, fg_color=COLORS["bg_card"], corner_radius=8,
                             border_width=1, border_color=COLORS["border"])
        panel.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 4))
        panel.grid_columnconfigure(1, weight=1)

        SectionHeader(panel, "Источник AIRAC данных").grid(
            row=0, column=0, columnspan=3, padx=16, pady=(12, 8), sticky="w")

        # Source selector
        ctk.CTkLabel(panel, text="Источник:", font=ctk.CTkFont(size=12),
                     text_color=COLORS["text_dim"], anchor="w").grid(
            row=1, column=0, padx=(16, 8), pady=(0, 4), sticky="w")

        self._source_var = ctk.StringVar(value="Проверка...")
        self._source_menu = ctk.CTkOptionMenu(
            panel, variable=self._source_var, values=["Проверка..."],
            fg_color=COLORS["bg_input"], button_color=COLORS["gray"],
            button_hover_color=COLORS["accent"], text_color=COLORS["text"],
            dropdown_fg_color=COLORS["bg_card"], dropdown_hover_color=COLORS["border"],
            dropdown_text_color=COLORS["text"], width=400, height=32,
            command=self._on_source_changed,
        )
        self._source_menu.grid(row=1, column=1, padx=0, pady=(0, 4), sticky="w")

        self._source_detail = ctk.CTkLabel(
            panel, text="", font=ctk.CTkFont(size=11),
            text_color=COLORS["text_dim"], anchor="w")
        self._source_detail.grid(row=2, column=0, columnspan=2, padx=16, pady=(0, 12), sticky="w")

        self._download_all_btn = ctk.CTkButton(
            panel, text="Скачать и обновить",
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["text_bright"], font=ctk.CTkFont(size=13, weight="bold"),
            width=180, height=36, state="disabled",
            command=self._download_and_update_all)
        self._download_all_btn.grid(row=1, column=2, rowspan=2, padx=16, pady=(0, 12))

    # ── Sim Panel ──

    def _build_sim_panel(self):
        SectionHeader(self._content, "Обнаруженные симуляторы",
                      subtitle="Отметьте цели для обновления").grid(
            row=1, column=0, sticky="nw", padx=16, pady=(12, 4))

        self._sim_scroll = ctk.CTkScrollableFrame(
            self._content, fg_color="transparent",
            scrollbar_button_color=COLORS["gray"],
            scrollbar_button_hover_color=COLORS["accent"])
        self._sim_scroll.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0, 4))
        self._sim_scroll.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self._sim_scroll, text="Сканирование...",
                     font=ctk.CTkFont(size=13), text_color=COLORS["text_dim"]
                     ).grid(row=0, column=0, pady=40)

    # ── Update Panel ──

    def _build_update_panel(self):
        panel = ctk.CTkFrame(self._content, fg_color=COLORS["bg_card"], corner_radius=8,
                             border_width=1, border_color=COLORS["border"])
        panel.grid(row=3, column=0, sticky="ew", padx=16, pady=(4, 16))
        panel.grid_columnconfigure(0, weight=1)

        self._progress_bar = ctk.CTkProgressBar(
            panel, fg_color=COLORS["bg_dark"], progress_color=COLORS["accent"],
            height=6, corner_radius=3)
        self._progress_bar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(12, 4))
        self._progress_bar.set(0)

        self._progress_label = ctk.CTkLabel(
            panel, text="Готов", font=ctk.CTkFont(size=11),
            text_color=COLORS["text_dim"], anchor="w")
        self._progress_label.grid(row=1, column=0, padx=16, pady=(0, 12), sticky="w")

    # ── Check Sources ──

    def _check_sources(self):
        self._check_btn.configure(state="disabled", text="Проверка...")
        self._source_detail.configure(text="Проверка источников...", text_color=COLORS["text_dim"])

        def do_check():
            sources = check_all_sources()
            self.after(0, lambda: self._on_sources_checked(sources))

        threading.Thread(target=do_check, daemon=True).start()

    def _on_sources_checked(self, sources: List[AiracSource]):
        self._check_btn.configure(state="normal", text="Проверить обновления")
        self._sources = sources

        if not sources:
            self._source_var.set("Источники недоступны")
            self._source_detail.configure(text="Проверьте интернет-соединение", text_color=COLORS["red"])
            return

        # Build menu options
        names = [f"{s.name} — AIRAC {s.cycle}" if s.cycle else s.name for s in sources]
        self._source_menu.configure(values=names)
        self._source_var.set(names[0])
        self._active_source = sources[0]

        self._source_detail.configure(text=sources[0].description, text_color=COLORS["text_dim"])
        self._update_download_btn()

    def _on_source_changed(self, choice: str):
        for s in self._sources:
            label = f"{s.name} — AIRAC {s.cycle}" if s.cycle else s.name
            if label == choice:
                self._active_source = s
                self._source_detail.configure(text=s.description, text_color=COLORS["text_dim"])
                self._update_download_btn()
                break

    def _update_download_btn(self):
        if not self._active_source or not self._detected:
            self._download_all_btn.configure(state="disabled")
            return

        has_updatable = False
        for det in self._detected:
            if det.status == "not_found":
                continue
            if not self._selected_targets.get(det.target.name, False):
                continue
            f = find_file_for_target(self._active_source, det.target.identifier)
            if f:
                has_updatable = True
                break

        self._download_all_btn.configure(state="normal" if has_updatable else "disabled")

    # ── Download & Update ──

    def _download_and_update_all(self):
        src = self._active_source
        if not src:
            return

        selected = []
        for det in self._detected:
            if det.status == "not_found":
                continue
            if not self._selected_targets.get(det.target.name, False):
                continue
            f = find_file_for_target(src, det.target.identifier)
            if f:
                selected.append((det, f))

        if not selected:
            messagebox.showinfo("AIRAC Updater", "Нет целей для обновления.")
            return

        names = "\n".join(f"  {det.target.name}  <-  {sf.name} ({sf.size / 1024 / 1024:.1f} MB)"
                          for det, sf in selected)
        if not messagebox.askyesno(
            "Подтверждение",
            f"Скачать и установить AIRAC {src.cycle} для:\n\n{names}\n\nИсточник: {src.name}\nПродолжить?"
        ):
            return

        self._download_all_btn.configure(state="disabled")
        self._progress_bar.set(0)
        self._progress_label.configure(text="Начинаем...", text_color=COLORS["text_dim"])

        def do_work():
            results = []
            total = len(selected)

            # Throttle UI updates: packages may contain tens of thousands of
            # files, and scheduling an after() per file floods the Tk event
            # loop and freezes the window.
            throttle = {"value": -1.0, "ts": 0.0}

            def set_progress(v):
                now = time.monotonic()
                if v >= 1.0 or v - throttle["value"] >= 0.005 or now - throttle["ts"] >= 0.1:
                    throttle["value"] = v
                    throttle["ts"] = now
                    self.after(0, lambda: self._progress_bar.set(v))

            for i, (det, sf) in enumerate(selected):
                target = det.target
                step_base = i / total
                step_size = 1.0 / total

                self.after(0, lambda n=target.name: self._progress_label.configure(
                    text=f"Скачивание: {n}..."))

                def dl_progress(p, base=step_base, size=step_size):
                    set_progress(base + p * size * 0.6)

                extracted = download_file(src, sf, dl_progress)

                if not extracted:
                    results.append((target.name, False, "Ошибка загрузки"))
                    continue

                self._temp_dirs.append(extracted)

                self.after(0, lambda n=target.name: self._progress_label.configure(
                    text=f"Установка: {n}..."))

                # Replaced files are moved into the backup dir during the
                # install itself (per-file rename — no extra disk I/O)
                backup_dir = None
                if self._config.get("backup_enabled", True):
                    backup_dir = target.make_backup_path()

                try:
                    def inst_progress(p, base=step_base, size=step_size):
                        set_progress(base + size * (0.7 + p * 0.3))

                    success = target.apply_update(extracted, inst_progress, backup_dir=backup_dir)
                    if backup_dir and backup_dir.exists():
                        logger.info(f"Backup of replaced files: {backup_dir}")
                    results.append((target.name, success,
                                    "OK" if success else "Не удалось применить"))
                except Exception as e:
                    results.append((target.name, False, str(e)))

            self.after(0, lambda: self._on_all_done(results))

        threading.Thread(target=do_work, daemon=True).start()

    def _on_all_done(self, results):
        self._progress_bar.set(1.0)
        self._download_all_btn.configure(state="normal")

        successes = [(n, m) for n, ok, m in results if ok]
        failures = [(n, m) for n, ok, m in results if not ok]

        parts = []
        if successes:
            parts.append("Успешно обновлены:\n" + "\n".join(f"  {n}" for n, _ in successes))
        if failures:
            parts.append("Ошибки:\n" + "\n".join(f"  {n}: {m}" for n, m in failures))

        msg = "\n\n".join(parts)
        if failures:
            messagebox.showwarning("Результат", msg)
            self._progress_label.configure(text="Завершено с ошибками", text_color=COLORS["yellow"])
        else:
            messagebox.showinfo("Результат", msg)
            self._progress_label.configure(text="Все обновления установлены", text_color=COLORS["green"])

        for d in self._temp_dirs:
            shutil.rmtree(d, ignore_errors=True)
        self._temp_dirs.clear()
        self.after(500, self._run_scan)

    # ── Scan ──

    def _run_scan(self):
        self._scan_btn.configure(state="disabled", text="Сканирование...")

        def do_scan():
            results = scan_all(self._config)
            self.after(0, lambda: self._on_scan_complete(results))

        threading.Thread(target=do_scan, daemon=True).start()

    def _on_scan_complete(self, results: List[DetectedTarget]):
        self._detected = results
        self._scan_btn.configure(state="normal", text="Сканировать")

        for w in self._sim_scroll.winfo_children():
            w.destroy()

        self._sim_cards.clear()
        self._selected_targets.clear()

        found = [d for d in results if d.status != "not_found"]

        if not found:
            ctk.CTkLabel(self._sim_scroll,
                         text="Симуляторы не обнаружены.\nУкажите пути в настройках.",
                         font=ctk.CTkFont(size=13), text_color=COLORS["text_dim"],
                         justify="center").grid(row=0, column=0, pady=40)
            return

        for i, det in enumerate(found):
            path_str = str(det.navdata_path or det.install_path or "—")
            card = SimCard(
                self._sim_scroll, name=det.target.name, path=path_str,
                cycle=det.current_cycle, status=det.status,
                selected=det.status in ("outdated", "unknown"),
                on_toggle=self._on_target_toggle)
            card.grid(row=i, column=0, sticky="ew", padx=8, pady=3)
            self._sim_cards.append(card)
            self._selected_targets[det.target.name] = det.status in ("outdated", "unknown")

        self._update_download_btn()

    def _on_target_toggle(self, name: str, selected: bool):
        self._selected_targets[name] = selected
        self._update_download_btn()

    # ── Settings ──

    def _open_settings(self):
        SettingsDialog(self, self._config, on_save=self._on_settings_save)

    def _on_settings_save(self, new_config):
        self._config = new_config
        save_config(self._config)
        self._run_scan()

    def on_closing(self):
        for d in self._temp_dirs:
            shutil.rmtree(d, ignore_errors=True)
        self.destroy()
