import ctypes
import os
import sys
import threading

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QScrollArea,
    QStackedWidget,
    QWidget,
)

from ui.identity_panel import IdentityPanel
from ui.launchpad_panel import LaunchpadPanel
from ui.pages.battery_page import BatteryPage
from ui.pages.cpu_page import CpuPage

# Pages
from ui.pages.dashboard_page import DashboardPage
from ui.pages.disk_page import DiskPage
from ui.pages.gpu_page import GpuPage
from ui.pages.memory_page import MemoryPage
from ui.pages.network_page import NetworkPage
from ui.personalization import personalization

# UI Components
from ui.sidebar import Sidebar
from ui.system_probe import GetData
from ui.theme import StyleSheets


class WelcomeWindow(QMainWindow):
    launch_dashboard = Signal(object, str, bool)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Telemetry Mission Control")
        self.setMinimumSize(900, 620)
        self.setStyleSheet(StyleSheets.get_main_stylesheet())

        self.profile = GetData().collect()

        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # --- Sidebar ---
        self.sidebar = Sidebar(self)
        self.sidebar.page_requested.connect(self.switch_page)
        main_layout.addWidget(self.sidebar)

        # --- Page Stack inside a responsive ScrollArea ---
        self.page_scroll = QScrollArea(self)
        self.page_scroll.setWidgetResizable(True)
        self.page_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.page_scroll.setStyleSheet("QScrollArea { background: transparent; }")

        self.page_stack = QStackedWidget(self)
        self.page_stack.setStyleSheet("background: transparent;")
        self.page_scroll.setWidget(self.page_stack)

        main_layout.addWidget(self.page_scroll)

        self.page_indices = {}

        # -- Home Page --
        home_widget = QWidget(self)
        home_layout = QHBoxLayout(home_widget)
        home_layout.setContentsMargins(32, 32, 32, 32)
        home_layout.setSpacing(32)

        self.identity_panel = IdentityPanel(profile=self.profile, parent=self)
        self.launchpad_panel = LaunchpadPanel(profile=self.profile, parent=self)

        home_layout.addWidget(self.identity_panel, stretch=35)
        home_layout.addWidget(self.launchpad_panel, stretch=65)

        self.page_indices["home"] = self.page_stack.addWidget(home_widget)

        # -- Telemetry Pages --
        self.dashboard_page = DashboardPage(self.profile, self)
        self.page_indices["dashboard"] = self.page_stack.addWidget(self.dashboard_page)

        self.cpu_page = CpuPage(self)
        self.page_indices["cpu"] = self.page_stack.addWidget(self.cpu_page)

        self.battery_page = BatteryPage(self)
        self.page_indices["battery"] = self.page_stack.addWidget(self.battery_page)

        self.memory_page = MemoryPage(self)
        self.page_indices["memory"] = self.page_stack.addWidget(self.memory_page)

        self.gpu_page = GpuPage(self)
        self.page_indices["gpu"] = self.page_stack.addWidget(self.gpu_page)

        self.disk_page = DiskPage(self)
        self.page_indices["disk"] = self.page_stack.addWidget(self.disk_page)

        self.network_page = NetworkPage(self)
        self.page_indices["network"] = self.page_stack.addWidget(self.network_page)

        # --- Connect Signals ---
        self.launchpad_panel.start_requested.connect(self.switch_page)
        self.launchpad_panel.restart_admin_requested.connect(self._restart_as_admin)
        self.dashboard_page.page_requested.connect(self.switch_page)

        personalization().theme_changed.connect(self._on_theme_changed)

        # Set Default Page
        self.switch_page("home")

        # Location Access Prompt Flag
        self._location_prompted = False
        self.network_page.location_denied.connect(self._prompt_location_access)
            
    def switch_page(self, page_id: str) -> None:
        self.page_stack.setCurrentIndex(self.page_indices[page_id])
        self.sidebar.set_active_page(page_id)
        self.page_scroll.verticalScrollBar().setValue(0)
        self.page_scroll.horizontalScrollBar().setValue(0)

    def _on_theme_changed(self) -> None:
        """Called when the user clicks a theme swatch in the sidebar."""
        self.setStyleSheet(StyleSheets.get_main_stylesheet())

        self.sidebar.refresh_theme()
        self.identity_panel.refresh_theme()
        self.launchpad_panel.refresh_theme()

        self.dashboard_page.refresh_theme()
        self.cpu_page.refresh_theme()
        self.battery_page.refresh_theme()
        self.memory_page.refresh_theme()
        self.gpu_page.refresh_theme()
        self.disk_page.refresh_theme()
        self.network_page.refresh_theme()

    # Promt user to enable location access on Windows if they try to access the network page
    def _prompt_location_access(self) -> None:
        if self._location_prompted or sys.platform != "win32":
            return
        self._location_prompted = True

        def _show_box() -> None:
            MB_YESNO = 0x00000004
            MB_ICONINFORMATION = 0x00000040
            MB_SETFOREGROUND = 0x00010000
            MB_TOPMOST = 0x00040000
            IDYES = 6

            res = ctypes.windll.user32.MessageBoxW(
                None,
                "Windows Location Services is needed to read the Wi-Fi SSID.\n\nOpen Location settings now?",
                "Location Access Required",
                MB_YESNO | MB_ICONINFORMATION | MB_SETFOREGROUND | MB_TOPMOST,
            )
            if res == IDYES:
                ctypes.windll.shell32.ShellExecuteW(
                    None, "open", "ms-settings:privacy-location", None, None, 1
                )

        threading.Thread(target=_show_box, daemon=True).start()
    def _restart_as_admin(self) -> None:
        if sys.platform != "win32":
            return

        executable = sys.executable
        if executable.lower().endswith("python.exe"):
            pythonw = executable[:-10] + "pythonw.exe"
            if os.path.exists(pythonw):
                executable = pythonw

        params = " ".join(f'"{arg}"' for arg in sys.argv)
        result = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", executable, params, None, 1
        )
        if result > 32:
            QApplication.quit()

    def closeEvent(self, event):
        self.battery_page.closeEvent(event)
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon("telemetry.ico"))

    window = WelcomeWindow()

    window.launch_dashboard.connect(
        lambda profile, sector, skip: print(
            f"Opening sector '{sector}' on {profile.hostname} "
            f"(Admin: {profile.is_admin}, Skip next time: {skip})"
        )
    )

    screen_rect = app.primaryScreen().availableGeometry()
    if screen_rect.width() <= 1440 or screen_rect.height() <= 900:
        window.showMaximized()
    else:
        window.resize(1200, 850)
        window.show()

    sys.exit(app.exec())
