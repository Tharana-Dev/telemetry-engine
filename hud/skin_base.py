from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from PySide6.QtCore import QPoint, QRectF
from PySide6.QtGui import QPainter


class NetworkStatus(Enum):
    """Network connectivity state."""

    CONNECTED = "CONNECTED"
    DISCONNECTED = "DISCONNECTED"

@dataclass
class TelemetryState:
    """Live system telemetry snapshot passed to the active skin during rendering."""

    cpu_pct: int = 0
    cpu_temp: int = 0
    gpu_pct: int = 0
    igpu_pct: int = 0
    dgpu_pct: int = 0
    dgpu_active: bool = False
    ram_pct: int = 0
    battery_pct: int = 100
    network_status: NetworkStatus = NetworkStatus.CONNECTED
    mode: str = "NOMINAL"  # "NOMINAL", "ECO_MODE", or "HIGH_LOAD"
    alert_banner: str | None = None


class BaseSkin(ABC):
    """Strategy interface for pluggable HUD skins (e.g., CyberPet, ReconDrone)."""

    @abstractmethod
    def tick(self, cursor_pos: QPoint, is_hovered: bool, is_locked: bool) -> None:
        """Advance procedural animation math at 60 FPS (16 ms interval)."""

    @abstractmethod
    def paint(
        self,
        painter: QPainter,
        rect: QRectF,
        telemetry: TelemetryState,
        is_hovered: bool,
        is_locked: bool,
    ) -> None:
        """Render the character, telemetry HUD panel, and status indicators."""

    @abstractmethod
    def on_left_click(self) -> None:
        """React to a left-click on the character in desktop mode."""

    @abstractmethod
    def trigger_action(self, action_name: str) -> None:
        """Trigger a named visual emote or animation (e.g., 'WAVE', 'BOOP', 'SCAN')."""

    @abstractmethod
    def get_menu_actions(self) -> list[tuple[str, Callable[[], None]]]:
        """Return skin-specific (label, callback) items for the right-click context menu."""
