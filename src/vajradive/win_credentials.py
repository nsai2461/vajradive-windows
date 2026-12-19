"""Native Windows Credential Manager integration via advapi32.dll (ctypes).

Stores and retrieves API keys securely in the Windows Credential Vault under
target names like ``VajraDive/anthropic``, ``VajraDive/openai``, etc.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2
CRED_PREFIX = "VajraDive/"

KNOWN_PROVIDERS = ("anthropic", "openai", "gemini", "openrouter", "deepseek", "local")


class _CREDENTIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_byte)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


_PCREDENTIAL = ctypes.POINTER(_CREDENTIAL)


def _advapi32():
    dll = ctypes.WinDLL("advapi32", use_last_error=True)
    dll.CredWriteW.argtypes = [_PCREDENTIAL, wintypes.DWORD]
    dll.CredWriteW.restype = wintypes.BOOL
    dll.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(_PCREDENTIAL)]
    dll.CredReadW.restype = wintypes.BOOL
    dll.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    dll.CredDeleteW.restype = wintypes.BOOL
    dll.CredFree.argtypes = [ctypes.c_void_p]
    dll.CredFree.restype = None
    return dll


def target_name(provider: str) -> str:
    return f"{CRED_PREFIX}{provider.strip().lower()}"


def set_credential(provider: str, secret: str, username: str = "vajradive") -> bool:
    """Save or update a credential in Windows Credential Manager."""
    if not secret:
        return delete_credential(provider)
    dll = _advapi32()
    blob = secret.encode("utf-16-le")
    buf = (ctypes.c_byte * len(blob)).from_buffer_copy(blob)
    cred = _CREDENTIAL()
    cred.Flags = 0
    cred.Type = CRED_TYPE_GENERIC
    cred.TargetName = target_name(provider)
    cred.Comment = "VajraDive 2.0 API Credential"
    cred.CredentialBlobSize = len(blob)
    cred.CredentialBlob = ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte))
    cred.Persist = CRED_PERSIST_LOCAL_MACHINE
    cred.UserName = username
    return bool(dll.CredWriteW(ctypes.byref(cred), 0))


def get_credential(provider: str) -> str | None:
    """Read a credential from Windows Credential Manager, or None if missing."""
    dll = _advapi32()
    pcred = _PCREDENTIAL()
    ok = dll.CredReadW(target_name(provider), CRED_TYPE_GENERIC, 0, ctypes.byref(pcred))
    if not ok:
        return None
    try:
        cred = pcred.contents
        if not cred.CredentialBlob or cred.CredentialBlobSize == 0:
            return None
        raw = bytes(ctypes.cast(cred.CredentialBlob, ctypes.POINTER(ctypes.c_ubyte * cred.CredentialBlobSize)).contents)
        return raw.decode("utf-16-le", errors="replace").rstrip("\x00")
    finally:
        dll.CredFree(pcred)


def delete_credential(provider: str) -> bool:
    """Remove a credential from Windows Credential Manager."""
    dll = _advapi32()
    return bool(dll.CredDeleteW(target_name(provider), CRED_TYPE_GENERIC, 0))


def list_configured_providers() -> dict[str, bool]:
    """Return a map of known providers -> whether a credential is stored."""
    return {p: bool(get_credential(p)) for p in KNOWN_PROVIDERS}
