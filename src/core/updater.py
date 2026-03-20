"""Update orchestration — applies AIRAC packages to selected targets."""

import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional

from .package_reader import PackageInfo, get_compatible_targets
from .scanner import DetectedTarget

logger = logging.getLogger(__name__)


@dataclass
class UpdateResult:
    target_name: str
    target_id: str
    success: bool
    message: str
    backup_path: Optional[Path] = None


class UpdateManager:
    """Manages the AIRAC update process."""

    def __init__(self):
        self._running = False
        self._thread: Optional[threading.Thread] = None

    @property
    def is_running(self) -> bool:
        return self._running

    def run_update(
        self,
        package: PackageInfo,
        targets: List[DetectedTarget],
        backup_enabled: bool = True,
        on_progress: Optional[Callable[[str, float], None]] = None,
        on_complete: Optional[Callable[[List[UpdateResult]], None]] = None,
    ) -> None:
        """Start the update process in a background thread.

        Args:
            package: The AIRAC package to install.
            targets: List of detected targets to update.
            backup_enabled: Whether to backup existing navdata first.
            on_progress: Callback(target_name, progress_0_to_1).
            on_complete: Callback(results) when all updates are done.
        """
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(
            target=self._do_update,
            args=(package, targets, backup_enabled, on_progress, on_complete),
            daemon=True,
        )
        self._thread.start()

    def _do_update(
        self,
        package: PackageInfo,
        targets: List[DetectedTarget],
        backup_enabled: bool,
        on_progress: Optional[Callable],
        on_complete: Optional[Callable],
    ) -> None:
        results: List[UpdateResult] = []
        compatible = get_compatible_targets(package.package_type)

        for i, detected in enumerate(targets):
            target = detected.target
            name = target.name

            if on_progress:
                on_progress(name, 0.0)

            # Check compatibility
            if target.identifier not in compatible:
                results.append(UpdateResult(
                    target_name=name,
                    target_id=target.identifier,
                    success=False,
                    message="Пакет несовместим с этой целью",
                ))
                continue

            # Backup
            backup_path = None
            if backup_enabled:
                try:
                    if on_progress:
                        on_progress(name, 0.05)
                    backup_path = target.backup_current()
                    if backup_path:
                        logger.info(f"Backup created: {backup_path}")
                except Exception as e:
                    logger.warning(f"Backup failed for {name}: {e}")

            # Apply update
            try:
                def progress_cb(p: float):
                    if on_progress:
                        # Scale 0.1-1.0 for the actual copy
                        on_progress(name, 0.1 + p * 0.9)

                success = target.apply_update(package.extracted_path, progress_cb)

                if success:
                    results.append(UpdateResult(
                        target_name=name,
                        target_id=target.identifier,
                        success=True,
                        message="Обновление успешно установлено",
                        backup_path=backup_path,
                    ))
                else:
                    results.append(UpdateResult(
                        target_name=name,
                        target_id=target.identifier,
                        success=False,
                        message="Не удалось применить обновление",
                        backup_path=backup_path,
                    ))
            except Exception as e:
                logger.error(f"Update failed for {name}: {e}")
                results.append(UpdateResult(
                    target_name=name,
                    target_id=target.identifier,
                    success=False,
                    message=f"Ошибка: {str(e)}",
                    backup_path=backup_path,
                ))

            if on_progress:
                on_progress(name, 1.0)

        self._running = False
        if on_complete:
            on_complete(results)
