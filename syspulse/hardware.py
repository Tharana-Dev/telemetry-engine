import ctypes
import json
from ctypes import wintypes
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

from .utils import WinHandle, load_dll

HKEY_LOCAL_MACHINE = 0x80000002  # Top-level Registry hive for hardware & OS
KEY_READ = 0x20019               # Read-only access (no Admin needed)
ERROR_SUCCESS = 0
REG_SZ = 1                       # Null-terminated UTF-16 string
REG_EXPAND_SZ = 2
REG_DWORD = 4                    # 32-bit unsigned integer

S_OK = 0
DXGI_ERROR_NOT_FOUND = 0x887A0002  # End of GPU list (remember: mask hr & 0xFFFFFFFF!)
IID_IDXGIFactory1_BYTES = (
    0x770AAE78, 0xF26F, 0x4DBA,
    (0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87),
)  # {770AAE78-F26F-4DBA-A829-253C83D1B387}
DXGI_ADAPTER_FLAG_SOFTWARE = 2  # 0x00000002

_PCI_VENDORS_PATH = Path(__file__).with_name("pci_vendors.json")
_BYTES_TO_MB = 1024 * 1024

_advapi32 = load_dll("advapi32")
_dxgi = load_dll("dxgi")

@dataclass(frozen=True, slots=True)
class GpuDeviceInfo:
    """Static device specs discovered via DXGI."""

    name: str
    vendor: str  # "AMD", "NVIDIA", "Intel", "Qualcomm", etc.
    is_igpu: bool
    vram_total_mb: int
    shared_vram_total_mb: int
    pdh_tag: str  # e.g. "luid_0x00000000_0x0000F657"
    vendor_id: int  # e.g. 0x1002
    device_id: int  # e.g. 0x1681


@dataclass(frozen=True, slots=True)
class HardwareInfo:
    """Static hardware specs — read ONCE at boot."""

    cpu_vendor: str | None = None
    cpu_name: str | None = None
    cpu_base_speed_mhz: int | None = None
    board_vendor: str | None = None
    board_model: str | None = None
    bios_version: str | None = None
    bios_vendor: str | None =  None
    bios_release_date: str | None = None
    igpu_name: str | None = None
    gpus: tuple[GpuDeviceInfo, ...] = ()

class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", wintypes.BYTE * 8),
    ]

class _LUID(ctypes.Structure):
    _fields_ = [
        ("LowPart", wintypes.DWORD),   # 4 bytes
        ("HighPart", wintypes.LONG),   # 4 bytes
    ]

class _DXGI_ADAPTER_DESC1(ctypes.Structure):
    _fields_ = [
        ("Description", ctypes.c_wchar * 128),
        ("VendorId", wintypes.UINT),
        ("DeviceId", wintypes.UINT),
        ("SubSysId", wintypes.UINT),
        ("Revision", wintypes.UINT),
        ("DedicatedVideoMemory", ctypes.c_size_t),
        ("DedicatedSharedMemory", ctypes.c_size_t),
        ("SharedSystemMemory", ctypes.c_size_t),
        ("AdapterLuid", _LUID),
        ("Flags", wintypes.UINT)
    ]

GetDesc1Proto = ctypes.WINFUNCTYPE(
    wintypes.LONG,                          # restype: HRESULT (0 = S_OK)
    ctypes.c_void_p,                        # arg1: adapter (self)
    ctypes.POINTER(_DXGI_ADAPTER_DESC1),     # arg2: byref(desc)
)

CreateDXGIFactory1 = _dxgi.CreateDXGIFactory1
CreateDXGIFactory1.argtypes = [
    ctypes.POINTER(_GUID), #riid -> ctypes.byref(iid_factory)
    ctypes.POINTER(wintypes.LPVOID) #(ppFactory) → ctypes.byref(factory_ptr)
]
CreateDXGIFactory1.restype = wintypes.LONG  

EnumAdapters1Proto = ctypes.WINFUNCTYPE(
    wintypes.LONG,                   # restype: HRESULT
    wintypes.LPVOID,                 # arg1: factory (`self`)
    wintypes.UINT,                   # arg2: index (0, 1, 2...)
    ctypes.POINTER(wintypes.LPVOID), # arg3: byref(adapter_ptr)
)

_RegOpenKeyExW = _advapi32.RegOpenKeyExW
_RegOpenKeyExW.argtypes = [
    wintypes.HKEY,                    # hKey
    wintypes.LPCWSTR,                 # lpSubKey
    wintypes.DWORD,                   # ulOptions
    wintypes.DWORD,                   # samDesired (REGSAM)
    ctypes.POINTER(wintypes.HKEY),    # phkResult
]
_RegOpenKeyExW.restype = wintypes.LONG # LSTATUS

_RegQueryValueExW = _advapi32.RegQueryValueExW
_RegQueryValueExW.argtypes = [
    wintypes.HANDLE,                   # hKey
    wintypes.LPCWSTR,                  # lpValueName
    wintypes.LPDWORD,                  # lpReserved (pass None)
    wintypes.LPDWORD,                  # lpType
    ctypes.c_void_p,                   # lpData (accepts None or create_string_buffer)
    wintypes.LPDWORD,                  # lpcbData
]
_RegQueryValueExW.restype = wintypes.LONG # LSTATUS

_RegCloseKey = _advapi32.RegCloseKey
_RegCloseKey.argtypes = [
    wintypes.HKEY,                    # hKey
]
_RegCloseKey.restype = wintypes.LONG  # LSTATUS

@lru_cache(maxsize=1)
def _get_gpu_vendors(json_path: Path = _PCI_VENDORS_PATH) -> dict[int, str]:
    with open(json_path, "r", encoding="utf-8") as f:
        raw: dict[str, str] = json.load(f)
    return {int(vendor_id, 16): name for vendor_id, name in raw.items()}

def _com_release(object_ptr: wintypes.LPVOID) -> None:
    if not object_ptr:
        return
    vtable = ctypes.cast(object_ptr, ctypes.POINTER(ctypes.POINTER(wintypes.LPVOID))).contents
    release_proto = ctypes.WINFUNCTYPE(wintypes.ULONG, wintypes.LPVOID)
    release_fn = release_proto(vtable[2])
    release_fn(object_ptr)


def _read_reg_value(subkey: str, value_name: str) -> str | int | None:
    hkey = wintypes.HKEY()
    status = _RegOpenKeyExW(
        HKEY_LOCAL_MACHINE, subkey, 0, KEY_READ, ctypes.byref(hkey)
    )

    if status != ERROR_SUCCESS:
        return None

    with WinHandle(hkey, _RegCloseKey) as reg_handle:
        reg_type = wintypes.DWORD(0)
        size = wintypes.DWORD(0)

        # Call #1: Get required size
        status = _RegQueryValueExW(
            reg_handle,
            value_name,
            None,
            ctypes.byref(reg_type),
            None,
            ctypes.byref(size),
        )
        if status != ERROR_SUCCESS or size.value == 0:
            return None

        # Call #2: Read data into buffer (works cleanly with c_void_p)
        buf = ctypes.create_string_buffer(size.value)
        status = _RegQueryValueExW(
            reg_handle,
            value_name,
            None,
            ctypes.byref(reg_type),
            buf,
            ctypes.byref(size),
        )
        if status != ERROR_SUCCESS:
            return None

        if reg_type.value in (REG_SZ, REG_EXPAND_SZ):
            return ctypes.wstring_at(buf, size.value // 2).rstrip("\x00").strip()
        if reg_type.value == REG_DWORD:
            return wintypes.DWORD.from_buffer(buf).value

        return None

def _is_integrated_gpu(vendor_id: int, name: str, dedicated_vram_mb: int) -> bool:
    """Determine if a GPU is integrated (iGPU) or discrete (dGPU) with zero false positives on older 2GB dGPUs."""
    # 1. NVIDIA is ALWAYS discrete (even 1GB/2GB 750 Ti, 1050, GT 710)
    if vendor_id == 0x10DE:
        return False

    # 2. Qualcomm is ALWAYS integrated
    if vendor_id in (0x5143, 0x4D4F4351):
        return True

    # 3. For AMD (0x1002) and Intel (0x8086):
    upper = name.upper()

    # Intel discrete cards are branded "Arc"
    if vendor_id == 0x8086:
        return "ARC " not in upper

    # AMD discrete cards are branded "Radeon RX", "Radeon Pro", etc.
    if vendor_id == 0x1002:
        if any(tag in upper for tag in ("RX ", "PRO ", "FIREPRO")):
            return False
        # If it's just "AMD Radeon(TM) Graphics" or has typical <= 512MB carveout
        return dedicated_vram_mb <= 1024

    return False

def _get_gpus():
    gpu_info_list: list[GpuDeviceInfo] = []

    iid_factory = _GUID(*IID_IDXGIFactory1_BYTES)
    factory_ptr = wintypes.LPVOID()

    hresult = CreateDXGIFactory1(
        ctypes.byref(iid_factory), ctypes.byref(factory_ptr)
    )

    if hresult != S_OK:
        raise ctypes.WinError(hresult)

    with WinHandle(factory_ptr, _com_release) as factory:
        factory_vtable = ctypes.cast(factory, ctypes.POINTER(ctypes.POINTER(wintypes.LPVOID))).contents
        enum_adapters1 = EnumAdapters1Proto(factory_vtable[12])

        index = 0
        while True:
            adapter_ptr = wintypes.LPVOID()
            h_result = enum_adapters1(factory, index, ctypes.byref(adapter_ptr))

            if (h_result & 0xFFFFFFFF) == DXGI_ERROR_NOT_FOUND:
                break
            if h_result != S_OK:
                raise ctypes.WinError(h_result)
            
            index += 1  # Increment early so 'continue' never causes an infinite loop

            with WinHandle(adapter_ptr.value, _com_release) as adapter:
                adapter_vtable = ctypes.cast(adapter, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                get_desc1 = GetDesc1Proto(adapter_vtable[10])
                
                desc = _DXGI_ADAPTER_DESC1()
                hr = get_desc1(adapter, ctypes.byref(desc))
                if hr != S_OK:
                    raise ctypes.WinError(hr)

                if desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE:
                    continue

                name = desc.Description
                vendor_id = desc.VendorId
                pdh_tag = f"luid_0x{desc.AdapterLuid.HighPart & 0xFFFFFFFF:08X}_0x{desc.AdapterLuid.LowPart:08X}"
                vendor = _get_gpu_vendors().get(vendor_id, "Unknown")
                vram_total_mb = int(desc.DedicatedVideoMemory // _BYTES_TO_MB)
                shared_vram_total_mb = int(desc.SharedSystemMemory // _BYTES_TO_MB)

                gpu_info = GpuDeviceInfo(
                    name= name,
                    vendor= vendor,
                    is_igpu= _is_integrated_gpu(vendor_id, name, vram_total_mb),
                    vram_total_mb= vram_total_mb,
                    shared_vram_total_mb= shared_vram_total_mb,
                    pdh_tag= pdh_tag,
                    vendor_id= vendor_id,
                    device_id= desc.DeviceId
                )

                gpu_info_list.append(gpu_info)

    return tuple(gpu_info_list)

def build_hardware_info() -> HardwareInfo:
    gpus = _get_gpus()
    cpu_subkey = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
    bios_subkey = r"HARDWARE\DESCRIPTION\System\BIOS"

    return HardwareInfo(
        cpu_vendor=_read_reg_value(cpu_subkey, "VendorIdentifier"),
        cpu_name=_read_reg_value(cpu_subkey, "ProcessorNameString"),
        cpu_base_speed_mhz=_read_reg_value(cpu_subkey, "~MHz"),
        board_vendor=_read_reg_value(bios_subkey, "BaseBoardManufacturer"),
        board_model=_read_reg_value(bios_subkey, "BaseBoardProduct"),
        bios_version=_read_reg_value(bios_subkey, "BIOSVersion"),
        bios_vendor=_read_reg_value(bios_subkey, "BIOSVendor"),
        bios_release_date=_read_reg_value(bios_subkey, "BIOSReleaseDate"),
        igpu_name=next((gpu.name for gpu in gpus if gpu.is_igpu), None),
        gpus=gpus
    )

if __name__ == "__main__":
    print(json.dumps(asdict(build_hardware_info()), indent=2))

