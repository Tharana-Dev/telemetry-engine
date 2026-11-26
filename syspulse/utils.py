"""Shared Win32 DLL loading and RAII handle management utilities."""

import ctypes
from ctypes import wintypes
from functools import lru_cache

INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value

@lru_cache(maxsize=None)
def load_dll(dll: str) -> ctypes.WinDLL:
    try:
        return ctypes.WinDLL(dll, use_last_error=True)
    except OSError as e:
        raise RuntimeError(f"Failed to load DLL '{dll}': {e}") from e

class WinHandle:
    def __init__(self, handle, close_fn):
        self.handle = getattr(handle, "value", handle)
        self.close_fn = close_fn

    def close(self):
        if self.handle and self.handle != INVALID_HANDLE_VALUE:
            self.close_fn(self.handle)
            self.handle = None

    def __enter__(self):
        return self.handle

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False