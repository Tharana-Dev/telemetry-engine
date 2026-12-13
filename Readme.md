# Telemetry Engine

A high-performance, cross-platform system telemetry engine written in Python. It extracts deep system metrics by hooking directly into the Linux kernel virtual filesystem (`/proc` and `/sys`), and powers Windows telemetry through **`syspulse`**—a custom, **zero-dependency engine** built on native Win32, PDH, DXGI, WLAN, and `nvml.dll` `ctypes` bindings with **zero Administrator privileges required**.

The project features two frontends:
1. **CLI**: Built using `rich` and a non-blocking Producer/Consumer threading model, ensuring the UI renders smoothly at 4Hz regardless of hardware polling delays.
2. **Telemetry Mission Control (GUI)**: Built with `PySide6` and `pyqtgraph`, featuring a responsive, dynamically themed dark-mode interface with 60FPS live graphs, dual-timer data decoupling, and interactive sparkline cards.

---

## 📅 Version History

| Version | Milestone | Key Additions |
| :--- | :--- | :--- |
| `v0.1.x` | Linux Core | Direct `/proc` parsing for CPU and Memory. Abstract Base Class (HAL). |
| `v0.2.x` | Battery & Thermal | ACPI battery parsing, NVML integration, `lm-sensors` JSON parsing. |
| `v0.3.x` | Disk & Network | `/proc/diskstats` and `/proc/net/dev` delta math. |
| `v0.5.x` | Unified Architecture | Replaced custom Enums with standard exceptions. Centralized error boundary. Rotating file logger. |
| `v0.9.x` | CLI & Threading | `rich.live` dashboard, dynamic progress bars, Producer/Consumer threading. |
| `v1.0.x` | Universal Engine | Initial Windows support via `psutil`, `wmi`, `winreg`, and `WinTmp` with graceful privilege degradation. |
| `v1.1.x` | UI Architecture | Complete PySide6 GUI overhaul. Functional pages, `LiveGraph`s, `StatCard`s, dual-timer data fetching. |
| `v1.2.x` | Theme Packs | 5-color Theme Pack system replacing single-accent theming. |
| `v2.0.0` | **Zero-Dependency `syspulse` & Telemetry Mission Control** | **Replaced all third-party Windows telemetry libraries (`psutil`, `wmi`, `pynvml`, `WinTmp`, `winreg`) with pure `ctypes` Win32/PDH/DXGI/WLAN/NVML bindings (`syspulse/`). Eliminated all UAC Admin requirements. Upgraded the GUI to Telemetry Mission Control with interactive sparkline cards, iGPU/dGPU hot-swap, Wi-Fi SSID/signal & IP/MAC discovery, ICMP link quality, and multi-drive/adapter selectors.** |
| `v3.0.0` | **Tactical Gaming & Desktop HUD Overlay (`hud/`)** | **Added a 60 FPS frameless Win32 desktop companion and AAA click-through game overlay (`hud.py`) featuring 3 procedural vector skins (`OperatorSkin`, `CyberPetSkin`, `ReconDroneSkin`), synthesized in-memory PCM audio (`winsound`), global `Ctrl+Alt+P` click-through locking (`WS_EX_TRANSPARENT`), iGPU/dGPU split telemetry, and auto-expanding critical alert callouts.** |

## 🖥️ Platform Support

- **Backend Engine (`engine/` & `syspulse/`)**: Fully cross-platform.
  - **Windows**: Powered by **`syspulse`**, a 100% zero-dependency native telemetry package written in pure Python `ctypes`—eliminating `psutil`, `wmi`, `pynvml`, `WinTmp`, and `winreg` completely, with **zero Administrator/UAC elevation required**.
  - **Linux**: Hooks directly into `/proc` and `/sys` kernel virtual filesystems with zero external system daemons required.
- **CLI (`cli/`)**: Fully cross-platform. Runs natively on Windows (`Windows Native (syspulse)`), Linux, and macOS.
- **Telemetry Mission Control (`ui/`)**: Optimized for **Windows** (Windows 10/11). Uses the zero-dependency `syspulse` backend and native Win32 system probes (`GetTickCount64`, `MessageBoxW`, `ms-settings:` deep links). Linux/macOS GUI support is planned for a future release.

---

## 🔥 Key Features

### Zero-Dependency `syspulse` Engine (Windows Native `ctypes`)
- **Zero Third-Party Telemetry Libraries:** Removed `psutil`, `wmi`, `pynvml`, `WinTmp`, and `winreg` entirely. Every Windows metric is queried directly through OS DLLs using strict `ctypes.Structure`/`Union` memory layouts, cached `WinDLL(..., use_last_error=True)` loaders (`load_dll`), and leak-proof `WinHandle` context managers (`__enter__`/`__exit__`) that guard against `None` and `INVALID_HANDLE_VALUE` (`-1`).
- **Zero Administrator Privileges Required:** Eliminated `WinTmp`, `WinRing0` kernel drivers, and `IsUserAnAdmin()` checks. CPU temperatures, live Turbo clocks, motherboard/BIOS metadata, and GPU telemetry all operate in standard non-elevated user sessions.
- **CPU Utilization & Live Turbo Clocks (`kernel32.dll`, `powrprof.dll`, `pdh.dll`):**
  - Computes real-time utilization via 64-bit `FILETIME` bitwise delta math on `GetSystemTimes`.
  - Queries nominal `MaxMhz` across logical cores once at boot via `CallNtPowerInformation` (Level `11`, `_PROCESSOR_POWER_INFORMATION`).
  - Polls `\Processor Information(_Total)\% Processor Performance` via PDH (`PdhOpenQueryW` / `PdhGetFormattedCounterValue`) to compute real-time Turbo Boost and idle downclocking speeds (`Base MHz × PDH % / 100`).
- **Physical Memory (`kernel32.dll`):** Binds `GlobalMemoryStatusEx` (`_MEMORYSTATUSEX`) to report exact OS byte counts (`total`, `available`, `used`, `free`) and percentage utilization with `ctypes.get_last_error()` propagation.
- **Live Battery Wattage & Hardware Health (`powrprof.dll`, `setupapi.dll`, `kernel32.dll`):**
  - Calls `CallNtPowerInformation` (Level `5`, `_SYSTEM_BATTERY_STATE`) for real-time charge percentage, AC/charging/discharging flags, remaining capacity (`mWh`), time remaining, and live charge/discharge wattage (`mW ➔ W`), filtering Windows unknown sentinels (`0xFFFFFFFF`, `0x80000000`).
  - Enumerates ACPI battery device interfaces via `SetupDiGetClassDevsW` ➔ `CreateFileW` ➔ `DeviceIoControl` (`IOCTL_BATTERY_QUERY_TAG` & `IOCTL_BATTERY_QUERY_INFORMATION`) to read `DesignedCapacity`, `FullChargedCapacity`, wear health percentage, chemistry, and cycle counts with zero WMI COM overhead.
- **Native Hardware Discovery & DXGI GPU Enumeration (`advapi32.dll`, `dxgi.dll`):**
  - Queries CPU marketing names, vendors, base speeds (`CentralProcessor\0`), and motherboard/BIOS strings (`System\BIOS`) via native `RegOpenKeyExW` / `RegQueryValueExW` two-pass UTF-16 decoding.
  - Enumerates physical GPUs via raw DXGI COM vtable bindings (`CreateDXGIFactory1`, `vtable[12]` `EnumAdapters1`, `vtable[10]` `GetDesc1`, `vtable[2]` `Release`), masking `DXGI_ADAPTER_FLAG_SOFTWARE` to exclude Microsoft Basic Render Driver, resolving PCI vendor IDs (`pci_vendors.json`), formatting `AdapterLuid` tags (`luid_0xXXXXXXXX_0xXXXXXXXX`), and applying zero-false-positive iGPU vs. dGPU classification rules.
- **Universal Multi-Vendor GPU, ACPI Thermal & Eco Mode Hot-Swap (`pdh.dll`, `nvml.dll`):**
  - Polls `\GPU Engine(*)\Utilization Percentage` (`3D`, `VideoDecode`), `\GPU Adapter Memory(*)\Dedicated Usage` & `Shared Usage`, and `\Thermal Zone Information(*)\Temperature` (Kelvin-to-Celsius conversion with session-wide `cpu_temp_max` tracking) in a single `PdhCollectQueryData` pass across Intel, AMD, NVIDIA, and Qualcomm hardware.
  - Dynamically binds `nvml.dll` via `ctypes` (`nvmlUtilization_t`, `nvmlMemory_t`) for NVIDIA discrete GPU core temperature, board power (`W`), fan speed (`%`), and core/memory clocks (`MHz`).
  - Automatically detects hybrid laptop **Eco Mode** (when `nvml.dll` is installed but the dGPU is powered off) and re-probes every 3 seconds to support mid-session **Eco ⇄ Standard** GPU hot-swapping without restarting the app.
- **Hotplug-Resilient Multi-Drive Storage (`kernel32.dll`, `pdh.dll`):**
  - Enumerates mounted volumes and queries capacity via `GetDiskFreeSpaceExW` with native `OSError` subclass preservation (`FileNotFoundError`, `PermissionError`).
  - Polls `\LogicalDisk(*)\Disk Read Bytes/sec` and `Disk Write Bytes/sec` via `PdhGetFormattedCounterArrayW`, gracefully handling USB hotplug/unplug warning codes (`0x800007D1`–`0x800007D8`) and unmounted `HarddiskVolume*` partitions.
- **Deep Network, Wi-Fi SSID/Signal & ICMP Link Quality (`iphlpapi.dll`, `ws2_32.dll`, `wlanapi.dll`):**
  - Enumerates physical NICs via `GetIfTable2` / `FreeMibTable` (`MIB_IF_ROW2`, filtering `HardwareInterface` + Ethernet/Wi-Fi `IfType`) for real-time `bps` throughput, byte/packet counters, and error/drop counters.
  - Runs a non-blocking daemon `PingMonitor` (`IcmpCreateFile`, `IcmpSendEcho`, `IcmpCloseHandle`) to measure RTT latency (`ms`), rolling RFC-style jitter (`ms`), and packet loss (`%`), pausing automatically when all interfaces are `DOWN`.
  - Runs an event-driven background address worker (`GetAdaptersAddresses` + `SendARP`) to resolve local IPv4, adapter MAC, default gateway IPv4, and gateway ARP MAC—refreshing immediately on link-state transitions and every 30 minutes for DHCP updates while masking link-local APIPA (`169.254.*`) addresses.
  - Queries connected Wi-Fi SSID and `wlanSignalQuality` (`0–100%`) strictly on `UP` `IEEE80211` interfaces via `WlanOpenHandle` / `WlanQueryInterface`, surfacing a one-time Win32 `MessageBoxW` prompt to open `ms-settings:privacy-location` if Windows 11 Location Services blocks access (`ERROR_ACCESS_DENIED`).

### Cross-Platform HAL & Linux Core
- **Hardware Abstraction Layer (`engine/`):** Built on `BaseSystemCollector` (ABC) and strict `@dataclass` contracts (`engine/models.py`). Both Linux and Windows adapters expose identical data schemas and lifecycle `close()` hooks to the CLI and GUI layers.
- **Linux Kernel-Direct Hooking:** Reads natively from `/proc/stat`, `/proc/meminfo`, `/proc/diskstats`, `/proc/net/dev`, and `/sys/class/power_supply/` with unified error boundaries and rotating file logs.

### Telemetry Mission Control (GUI)
- **Interactive Mission-Control Dashboard:** A 3×2 grid of clickable `DashboardCard`s wired to page navigation, featuring dynamic status pills (`NOMINAL`, `HIGH`, `AC POWER`, `CONNECTED`, `HYBRID`, `DISCRETE`), `QPainter` rolling sparklines with gradient fills, 3 telemetry sub-rows per card, and an interactive **`iGPU ⇄ dGPU`** flip toggle on hybrid systems.
- **Dual-Timer Decoupling & Responsive Scroll Layout:** A 30ms timer renders `PyQtGraph` charts at 60FPS while a 1000ms timer updates text `StatCard`s once per second. Pages are wrapped in theme-aware `QScrollArea`s (`900×620` minimum bounds, auto-maximized on `≤ 1440×900` displays) so graphs and cards never clip on smaller screens.
- **Multi-GPU, Multi-Drive & Multi-Adapter Selectors:** Theme-aware `QComboBox` selectors on the GPU, Disk, and Network pages backed by independent 60-second rolling history buffers for instant switching, plus 1-second rolling I/O averaging on Disk to capture sub-second NVMe bursts.
- **5-Color Theme Pack System:** The `Personalization` singleton broadcasts `theme_changed` signals when selecting a theme from the sidebar, instantly recoloring every SVG, graph pen, QSS stylesheet, and scrollbar across the app.
- **Clean Multi-Page & Handle Teardown:** Graph widgets are bound to class scope to avoid PySide6 C++ GC crashes, while `WelcomeWindow.closeEvent()` shuts down all page workers and closes underlying PDH/NVML/ICMP handles cleanly.

## 🎮 Tactical Desktop & Gaming HUD Overlay (`v3.0`)

Launched via `python hud.py`, the **Tactical Overlay HUD** provides an always-on-top, zero-clutter desktop companion and in-game hardware monitor backed by the zero-dependency `syspulse` engine.

### Core Capabilities
- **Startup Boot Splash (`StartupSplash`):** Displays a frameless dark-mode initialization card that probes live host, CPU, RAM, and active network adapter details via `GetData().collect()` before smoothly revealing the HUD.
- **3 Pluggable Procedural Vector Skins (`QPainter` at 60 FPS):**
  - **Cyber Operator (`OperatorSkin`):** Stylized netrunner bust with cursor-tracking AR visor optics, breathing kinematics, and nod/visor-scan emotes.
  - **CyberPet (`CyberPetSkin`):** Organic floating cyber-companion with squash-and-stretch physics, cursor eye tracking, animated sweat drops under load, and wave/boop interactions.
  - **Recon Drone (`ReconDroneSkin`):** Stealth quad-rotor drone with banking physics, counter-rotating gimbal reticles, laser scan cones, thermal exhaust particles, and a live CPU load progress bar.
- **AAA Click-Through Game Mode (`Ctrl + Alt + P`):** Registers a system-wide Win32 hotkey (`RegisterHotKey`) that toggles `WS_EX_LAYERED | WS_EX_TRANSPARENT` window styles (`SetWindowLongW`) and pins the HUD to the top-right corner—allowing mouse clicks to pass straight through to full-screen or borderless games.
- **Zero-Asset Synthesized Audio Engine (`hud/audio.py`):** Generates 16-bit mono PCM WAV effects in memory (`sine`, `square`, and `triangle` oscillators with swell/decay envelopes) and plays them asynchronously via daemon threads (`winsound.SND_MEMORY`).
- **Smart Alert Callouts & Auto-Expand:** Monitors `CPU`, `iGPU`, `dGPU`, `RAM` (`> 85%`), and network connectivity at **4 Hz** on an isolated `QThread`. When a threshold is breached or connectivity drops, the HUD fires a double-beep alert chime, auto-expands for 4 seconds, and isolates the single highest-usage metric in a crimson alert banner.
- **Seamless Mission Control Integration:** Right-clicking the HUD opens a themed context menu to trigger skin emotes, switch skins, toggle Game Lock, or launch the full **Telemetry Mission Control** dashboard (`gui.py`) within the same `QApplication` event loop.


## ⚠️ Known Limitations & Hardware/Firmware Constraints

- **Hardware & Firmware Sensor Visibility (`Firmware Limitation`):**
  - **Embedded Controller (EC) & Fan Tachometers:** On almost all laptops, physical cooling fans are governed directly by the motherboard's Embedded Controller (EC) rather than standard OS or GPU driver interfaces. Both `nvml.dll` and Windows PDH counters cleanly display `Firmware Limitation` for laptop GPU fan speeds rather than failing.
  - **Integrated & Mobile GPU Clocks / Board Power:** Windows PDH (`\GPU Engine(*)` & `\GPU Adapter Memory(*)`) exposes universal utilization and memory allocation across all vendors, but does not expose core/memory clock frequencies (`MHz`), die temperatures (`°C`), or board wattage (`W`) for integrated GPUs (Intel UHD/Iris/Arc iGPUs, AMD Radeon Graphics, Qualcomm Adreno) or non-NVIDIA discrete GPUs. Additionally, some laptop OEMs lock power-draw or clock telemetry in VBIOS even on NVIDIA dGPUs (`> 250.0W` spurious readings are automatically filtered out).
  - **Battery Cycle Count & Electrical Rate:** Depending on OEM ACPI `_BIX` / `_BIF` firmware tables, some laptop batteries do not report `CycleCount` or instantaneous charge/discharge wattage (`rate_mw` returned as `0x80000000` unknown sentinel), causing those specific rows to display `Firmware limitation`.
- **Windows ACPI Thermal Zone Granularity (Zero-Admin Trade-Off):**
  - Because `v2.0` completely removed `WinTmp` and `WinRing0` kernel drivers to eliminate Administrator/UAC requirements and antivirus false positives, Windows CPU temperatures are read natively via PDH ACPI Thermal Zones (`\Thermal Zone Information(*)\Temperature`).
  - ACPI thermal zones reflect motherboard/chassis thermal sensors exposed by OEM BIOS firmware rather than direct per-core CPU MSR die diodes, which typically read **10–20°C lower** than peak die temperatures—or display `Firmware Limitation` if the motherboard ACPI table exposes no active thermal zones.
- **Hybrid Laptop GPU Routing & Eco Mode:**
  - **NVIDIA Optimus / Windows Graphics Routing:** On hybrid laptops, Windows silently routes standard desktop and OpenGL/DirectX workloads to the iGPU to conserve battery, causing the dGPU to show `0%` utilization until a 3D workload is explicitly assigned to the high-performance GPU in Windows Graphics Settings.
  - **Eco Mode Power-Off Behavior:** When a laptop MUX/utility (such as Armoury Crate or G-Helper) switches to **Eco Mode**, Windows completely cuts PCIe power to the discrete GPU. `syspulse` detects this state (`Eco Mode`), marks the dGPU as powered off, and automatically re-probes every **3 seconds** so switching back to **Standard Mode** restores live dGPU telemetry mid-session without restarting the app.
- **Windows 11 Wi-Fi SSID Location Permission (`ERROR_ACCESS_DENIED`):**
  - Starting with Windows 11 24H2, Microsoft restricts `WlanQueryInterface` (`wlanapi.dll`) from returning the connected Wi-Fi SSID and signal strength unless **Location Services** is enabled for desktop applications.
  - If blocked, `syspulse` gracefully degrades (`SSID` and `Signal Strength` rows stay hidden while throughput, ping, and IP/MAC metrics continue normally) and triggers a non-blocking prompt once per session offering to open `ms-settings:privacy-location`.
- **Network Link-Local & Virtual Adapter Filtering:**
  - `InterfaceMonitor` strictly filters for physical hardware adapters (`HardwareInterface == True` and Ethernet/Wi-Fi `IfType`), intentionally excluding virtual adapters (WSL, Hyper-V, VPN tunnels, Loopback, and Bluetooth PAN).
  - Disconnected adapters or interfaces holding link-local APIPA addresses (`169.254.*`) automatically mask their IPv4 and gateway fields to prevent stale network values from displaying.
- **Telemetry Mission Control (`ui/`)**: **Windows only** (Windows 10/11). Built directly around the native `syspulse` engine and Win32 system APIs (`GetTickCount64`, `MessageBoxW`, `ms-settings:` deep links).


## 🏗️ Project Layout

```text
telemetry-engine/
├── cli/                         # CLI Application
│   ├── __init__.py
│   ├── dashboard.py             # Pure UI rendering (rich Tables, ProgressBars)
│   ├── data_collector.py        # Data layer orchestrator (gather_snapshots)
│   └── formatters.py            # Unit conversion and string formatting
├── engine/                      # Cross-Platform Hardware Abstraction Layer
│   ├── __init__.py
│   ├── base_sampler.py          # Abstract Base Class (HAL contract)
│   ├── models.py                # Dataclasses for strict type enforcement
│   ├── logger.py                # Rotating file logger configuration
│   ├── linux_*.py               # Linux-specific /proc and /sys parsers
│   ├── linux_sampler.py         # Linux adapter and unified error boundary
│   ├── psutil_sampler.py        # Universal platform collector driver
│   └── universal_impl/          # Windows syspulse adapter modules
│       ├── universal_cpu.py
│       ├── universal_memory.py
│       ├── universal_battery.py
│       ├── universal_thermal.py
│       ├── universal_disk.py
│       └── universal_network.py
├── syspulse/                    # Zero-Dependency Windows Native Telemetry Engine
│   ├── __init__.py
│   ├── utils.py                 # Cached WinDLL loader & WinHandle context manager
│   ├── hardware.py              # DXGI COM GPU enumeration & native Registry discovery
│   ├── cpu.py                   # GetSystemTimes, CallNtPowerInformation & PDH clocks
│   ├── memory.py                # GlobalMemoryStatusEx virtual memory telemetry
│   ├── battery.py               # PowrProf live wattage & SetupAPI battery health/specs
│   ├── disk.py                  # GetDiskFreeSpaceExW capacity & volume enumeration
│   ├── disk_io.py               # PDH wildcard LogicalDisk I/O throughput
│   ├── gpu.py                   # PDH GPU engines/VRAM, ACPI thermal zones & nvml.dll
│   ├── network.py               # Unified NetworkMonitor with async ping & address threads
│   ├── net_interfaces.py        # GetIfTable2 physical NIC enumeration & throughput
│   ├── net_ping.py              # IcmpSendEcho latency, jitter & packet loss monitor
│   ├── net_address.py           # GetAdaptersAddresses & SendARP IP/MAC resolution
│   ├── net_ssid.py              # WlanQueryInterface Wi-Fi SSID & signal strength
│   ├── net_types.py             # Win32 networking & WLAN ctypes structures
│   └── pci_vendors.json         # PCI Vendor ID lookup table
├── ui/                          # Telemetry Mission Control (PySide6 GUI)
│   ├── data/                    # Background QThread workers
│   │   ├── cpu_worker.py
│   │   ├── memory_worker.py
│   │   ├── battery_worker.py
│   │   ├── gpu_worker.py
│   │   ├── disk_worker.py
│   │   ├── network_worker.py
│   │   └── dashboard_worker.py
│   ├── models/                  # Shared dataclasses & sampler factory
│   │   ├── worker_return_models.py
│   │   └── get_sampler.py
│   ├── pages/                   # UI Pages
│   │   ├── dashboard_page.py
│   │   ├── cpu_page.py
│   │   ├── memory_page.py
│   │   ├── battery_page.py
│   │   ├── gpu_page.py
│   │   ├── disk_page.py
│   │   └── network_page.py
│   ├── widgets/                 # Reusable components
│   │   ├── live_graph.py        # PyQtGraph wrapper with theme-aware redraws
│   │   ├── stat_card.py         # Standard key-value card
│   │   └── dashboard_card.py    # Interactive summary card with QPainter sparklines
│   ├── theme.py                 # Global QSS stylesheets, scrollbars & color proxy
│   ├── personalization.py       # 5-color ThemePack singleton + monogram helpers
│   ├── sidebar.py               # Navigation bar with theme swatch previews
│   ├── launchpad_panel.py       # Home page guide, roadmap & native engine status
│   ├── identity_panel.py        # Home page hardware specs card
│   └── system_probe.py          # Zero-dependency Win32 system profile probe
├── screenshots/                 # Telemetry Mission Control Gallery (ss1.png – ss9.png)
├── benchmark.py                 # Automated performance profiler
├── gui.py                       # GUI Entry point
├── main.py                      # CLI Entry point
├── README.md
└── requirements.txt
├── hud/                         # Tactical Desktop & Gaming Overlay HUD (v3.0)
│   ├── __init__.py
│   ├── audio.py                 # In-memory 16-bit PCM WAV synthesizer & async playback
│   ├── hud_window.py            # Frameless Win32 host window, click-through & global hotkey
│   ├── skin_base.py             # BaseSkin strategy interface & TelemetryState model
│   ├── operator_skin.py         # Cyber Operator vector skin with AR visor tracking
│   ├── pet_skin.py              # CyberPet procedural companion skin
│   ├── drone_skin.py            # Recon Drone tactical skin with gimbal & scan cone
│   └── telemetry_worker.py      # 4 Hz background QThread polling syspulse sensors
├── hud.py                       # HUD Entry point with StartupSplash boot screen


---

## 🖥️ Expected Output (Telemetry Mission Control)

**Telemetry Mission Control** launches as a responsive dark-mode interface with a persistent left sidebar, dynamic 5-Color Theme Packs, and **7 dedicated telemetry pages** (plus dual-adapter GPU switching):

<table>
  <tr>
    <td align="center" width="33%">
      <a href="screenshots/ss1.png"><img src="screenshots/ss1.png" width="280" alt="Home & Launchpad"/></a><br/>
      <sub><b>1. Home & Launchpad</b><br/>Native engine status, specs & system guide</sub>
    </td>
    <td align="center" width="33%">
      <a href="screenshots/ss2.png"><img src="screenshots/ss2.png" width="280" alt="Telemetry Mission Control Dashboard"/></a><br/>
      <sub><b>2. Mission Control Dashboard</b><br/>Sparkline cards & iGPU ⇄ dGPU toggle</sub>
    </td>
    <td align="center" width="33%">
      <a href="screenshots/ss3.png"><img src="screenshots/ss3.png" width="280" alt="CPU Telemetry"/></a><br/>
      <sub><b>3. CPU Telemetry</b><br/>60FPS load, Turbo clocks & session peak temp</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <a href="screenshots/ss4.png"><img src="screenshots/ss4.png" width="280" alt="Battery Telemetry"/></a><br/>
      <sub><b>4. Battery & Power Rate</b><br/>Charge %, live wattage (W) & wear health</sub>
    </td>
    <td align="center" width="33%">
      <a href="screenshots/ss5.png"><img src="screenshots/ss5.png" width="280" alt="Memory Telemetry"/></a><br/>
      <sub><b>5. Memory Telemetry</b><br/>Real-time utilization & GB allocation</sub>
    </td>
    <td align="center" width="33%">
      <a href="screenshots/ss6.png"><img src="screenshots/ss6.png" width="280" alt="Discrete GPU Telemetry"/></a><br/>
      <sub><b>6. GPU Telemetry (dGPU)</b><br/>NVIDIA RTX 4050 temp, clocks, power & VRAM</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <a href="screenshots/ss7.png"><img src="screenshots/ss7.png" width="280" alt="Integrated GPU Telemetry"/></a><br/>
      <sub><b>7. GPU Telemetry (iGPU)</b><br/>AMD Radeon iGPU load, VRAM & firmware badges</sub>
    </td>
    <td align="center" width="33%">
      <a href="screenshots/ss8.png"><img src="screenshots/ss8.png" width="280" alt="Disk I/O Telemetry"/></a><br/>
      <sub><b>8. Multi-Drive Disk I/O</b><br/>Drive selector, capacity & live read/write</sub>
    </td>
    <td align="center" width="33%">
      <a href="screenshots/ss9.png"><img src="screenshots/ss9.png" width="280" alt="Network & Link Quality"/></a><br/>
      <sub><b>9. Network & Link Quality</b><br/>SSID, signal %, IP/MAC, ping, jitter & loss</sub>
    </td>
  </tr>
</table>

*(Click any thumbnail above to view full-resolution.)*

---

## 🖥️ Expected Output (CLI - Windows)

When running on Windows, the CLI uses the native zero-dependency `syspulse` backend with no Administrator privileges required:
```text
 SYSTEM & HARDWARE                     I/O & NETWORK                 
 ─────────────────────────────         ───────────────────────────── 
 Engine Mode:  Windows Native (syspulse)                             
                                       DISK SPACE                    
 CPU & MEMORY                            Total:      475.82 GB        
 CPU Usage:  ██████░░░░░░░░░░░ 77.8%     Used:       20.3% (96.7 GB)  
 Memory:     ███████░░░░░░░░░░ 74.1%     Free:       379.12 GB        
                                                                     
 BATTERY                               DISK I/O                      
 Status:     Charging                    C::                         
 Capacity:   ████████████████ 80%          Read:  0.0 B/s            
 Power:      24.50 W                       Write: 311.35 KB/s        
 Time Est:   Wall Power (AC)                                         
                                       NETWORK                       
 THERMAL & GPU                           Wi-Fi: CONNECTED            
 CPU:        AMD Ryzen 7 170 (3194 MHz)    ↓ / ↑: 0.80 Kbps | 0.80 Kbps
 Motherboard:ASUSTeK COMPUTER INC. FA607NUQ                          
 iGPU:       AMD Radeon(TM) Graphics                                 
 CPU Temp:   58.0°C (Max: 64.0°C)                                    
 GPU:    NVIDIA GeForce RTX 4050 Laptop GPU                      
   54°C | 0% | 14.38W                                                
```

## 🧪 Testing Status (`0` Active Tests — Scheduled for `v2.1`)

Following the complete architectural rewrite from third-party libraries (`psutil`, `wmi`, `pynvml`, `WinTmp`, `winreg`) to the pure `ctypes` **`syspulse`** engine in **`v2.0`**, the legacy mock suite has been retired (`0` active tests).

A brand-new test suite targeting `syspulse` is planned for **`v2.1.0`**, covering:
- **`ctypes` Struct & ABI Alignment:** Validating Win32/PDH/DXGI/WLAN structure byte offsets (`ctypes.sizeof`) against Windows SDK definitions.
- **Native DLL Mocking:** Simulating `kernel32`, `powrprof`, `pdh`, `setupapi`, `iphlpapi`, `wlanapi`, `dxgi`, and `nvml` return codes, sentinel masks (`0xFFFFFFFF`, `0x80000000`), and USB/GPU hotplug transitions.
- **Worker & Lifecycle Verification:** Testing `QThread` buffer draining, `WinHandle` cleanup, and `closeEvent()` resource teardown without deadlocks.

---

## ⚡ Performance Architecture (`syspulse` Native Engine)

Replacing COM/WMI wrappers (`wmi`) and external drivers (`WinTmp`) with cached `WinDLL` bindings and single-pass PDH queries drastically reduces startup and polling overhead:

| Subsystem | Native Win32 / PDH Mechanism | Threading & Execution Model |
| :--- | :--- | :--- |
| **CPU & Live Clocks** | `GetSystemTimes` + `PdhCollectQueryData` (`% Processor Performance`) | Polled at **4 Hz** (`0.25s`) on background `CpuWorker` `QThread`. |
| **Memory & Disk Space** | `GlobalMemoryStatusEx` + `GetDiskFreeSpaceExW` | Direct kernel struct reads; space cached at **1 Hz** per volume. |
| **Disk I/O** | `PdhGetFormattedCounterArrayW` (`\LogicalDisk(*)`) | Single wildcard PDH query across all volumes with hotplug resilience. |
| **Battery & Health** | `CallNtPowerInformation` (Level `5`) + cached `SetupDi` `DeviceIoControl` | Static battery specs cached at boot; live wattage polled via `powrprof`. |
| **GPU & Thermal Zones** | DXGI COM + `PdhCollectQueryData` (`\GPU Engine`, `\Thermal Zone`) + `nvml.dll` | Single PDH pass for all GPUs & ACPI temps; 3s Eco ⇄ Standard hot-swap probe. |
| **Network, Ping & Wi-Fi** | `GetIfTable2` + async `IcmpSendEcho` + event-driven `SendARP` / `WlanQueryInterface` | ICMP & ARP/WLAN run on isolated daemon threads so `snapshot()` never blocks. |

*(Because all hardware polling runs on isolated background `QThread`s and daemon threads, Telemetry Mission Control maintains a locked **60 FPS** graph refresh rate at all times.)*

---

## 👨‍💻 Developer

Created by **Tharana Nimsara**

- **GitHub**: [https://github.com](https://github.com)
- **Website**: [https://vercel.app](https://vercel.app)
