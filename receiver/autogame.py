"""Perfil automatico: mira que juego esta en primer plano (solo en Windows).

El receptor no toca el juego: solo lee el nombre del ejecutable de la ventana
activa y, si lo conoce, carga el perfil que le corresponde.
"""

from __future__ import annotations

import re
import sys

#: Ejecutable (en minusculas) -> id de perfil.
DEFAULT_GAMES = {
    "eurotrucks2.exe": "truck",
    "amtrucks.exe": "truck",
    "f1_22.exe": "f1",
    "f1_23.exe": "f1",
    "f1_24.exe": "f1",
    "f1_25.exe": "f1",
    "forzahorizon4.exe": "forza",
    "forzahorizon5.exe": "forza",
    "gta5.exe": "gta",
    "robloxplayerbeta.exe": "roblox",
}

#: Ventanas que no son un juego: no se ofrecen para asociarlas a un perfil.
NOT_GAMES = {
    "appgiroscopio.exe", "applicationframehost.exe", "brave.exe", "chrome.exe",
    "cmd.exe", "conhost.exe", "explorer.exe", "firefox.exe", "msedge.exe",
    "msedgewebview2.exe", "opera.exe", "powershell.exe", "python.exe",
    "pythonw.exe", "searchhost.exe", "windowsterminal.exe",
}

EXE_VALIDO = re.compile(r"[\w .()+-]{1,64}\.exe")


def foreground_exe() -> str | None:
    """Nombre del ejecutable de la ventana activa, o None si no se puede saber."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    window = user32.GetForegroundWindow()
    if not window:
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    # PROCESS_QUERY_LIMITED_INFORMATION: basta para el nombre y no pide permisos.
    handle = kernel32.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return None
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buffer))
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return None
        return buffer.value.rsplit("\\", 1)[-1].lower()
    finally:
        kernel32.CloseHandle(handle)
