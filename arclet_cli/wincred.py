"""The CLI credential in Windows Credential Manager, encrypted for the current user."""
import ctypes
from ctypes import wintypes

GENERIC, LOCAL_MACHINE, NOT_FOUND = 1, 2, 1168


class Credential(ctypes.Structure):
    _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
                ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_char)),
                ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
                ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]


def api(name, *types):
    function = getattr(ctypes.WinDLL("advapi32", use_last_error=True), name)
    function.argtypes, function.restype = types, wintypes.BOOL
    return function


def read(target):
    found = ctypes.POINTER(Credential)()
    call = api("CredReadW", wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
               ctypes.POINTER(ctypes.POINTER(Credential)))
    if not call(target, GENERIC, 0, ctypes.byref(found)):
        if ctypes.get_last_error() == NOT_FOUND:
            return ""
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        item = found.contents
        return ctypes.string_at(item.CredentialBlob, item.CredentialBlobSize).decode("ascii", "replace")
    finally:
        free = ctypes.WinDLL("advapi32").CredFree
        free.argtypes, free.restype = [ctypes.c_void_p], None
        free(found)


def save(target, secret):
    blob = ctypes.create_string_buffer(secret.encode("ascii"), len(secret))
    item = Credential(Type=GENERIC, TargetName=target, UserName="arclet", Persist=LOCAL_MACHINE,
                      CredentialBlobSize=len(secret),
                      CredentialBlob=ctypes.cast(blob, ctypes.POINTER(ctypes.c_char)))
    if not api("CredWriteW", ctypes.POINTER(Credential), wintypes.DWORD)(ctypes.byref(item), 0):
        raise ctypes.WinError(ctypes.get_last_error())


def delete(target):
    if not api("CredDeleteW", wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD)(target, GENERIC, 0):
        if ctypes.get_last_error() != NOT_FOUND:
            raise ctypes.WinError(ctypes.get_last_error())
