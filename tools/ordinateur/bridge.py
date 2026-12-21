"""Private synchronous calls to the Exolune window that launched this process."""

import ctypes as C
import mmap
import os
import threading
from ctypes import wintypes as W
from pathlib import Path


def data_dir():
    override = os.getenv("EXOLUNE_COMPUTER_DATA")
    return Path(override) if override else Path(os.environ["LOCALAPPDATA"]) / "Exolune" / "computer"


class Packet(C.Structure):
    _fields_ = [("protocol", C.c_size_t), ("size", W.DWORD), ("data", C.c_void_p)]


class Bridge:
    def __init__(self, window, ticket):
        self.window = int(window)
        self.ticket = ticket.encode("ascii") + b"\t"
        self.mapping = mmap.mmap(
            -1, 32768, tagname="Local\\ExoluneComputer" + ticket, access=mmap.ACCESS_READ
        )
        self.lock = threading.Lock()
        self.send = C.WinDLL("user32", use_last_error=True).SendMessageTimeoutW
        self.send.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT, C.POINTER(C.c_size_t)]
        self.send.restype = C.c_ssize_t

    def call(self, message):
        data = C.create_string_buffer(self.ticket + message.encode("utf-8"))
        packet = Packet(0x45584331, len(data) - 1, C.addressof(data))
        if packet.size >= len(self.mapping):
            raise ValueError("Flight computer message too large")
        # A single outstanding call owns the reply slot until the game thread acknowledges it.
        with self.lock:
            length = C.c_size_t()
            # Loading a new surface can stop the render thread pumping messages for
            # several seconds. Keep the listener connected through a cold load.
            polling = message in ("poll", "poll_voice")
            sent = self.send(self.window, 0x004A, 0, C.addressof(packet),
                             0 if polling else 2, 30000 if polling else 5000, C.byref(length))
            if not sent or not 0 < length.value < len(self.mapping):
                raise ConnectionError("Exolune ne répond plus.")
            return self.mapping[: length.value].decode("utf-8")


class Credential(C.Structure):
    _fields_ = [
        ("flags", W.DWORD),
        ("type", W.DWORD),
        ("name", W.LPWSTR),
        ("comment", W.LPWSTR),
        ("written", W.FILETIME),
        ("size", W.DWORD),
        ("blob", C.c_void_p),
        ("persist", W.DWORD),
        ("count", W.DWORD),
        ("attrs", C.c_void_p),
        ("alias", W.LPWSTR),
        ("user", W.LPWSTR),
    ]


def vault_key(target):
    vault = C.WinDLL("advapi32", use_last_error=True)
    ptr = C.POINTER(Credential)()
    vault.CredReadW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.POINTER(C.POINTER(Credential))]
    vault.CredFree.argtypes = [C.c_void_p]
    if vault.CredReadW(target, 1, 0, C.byref(ptr)):
        try:
            return C.string_at(ptr.contents.blob, ptr.contents.size).decode("utf-16-le")
        finally:
            vault.CredFree(ptr)
    return None


def store_key(target, key):
    value = key.encode("utf-16-le")
    if not value or len(value) > 2560:
        raise ValueError("La longueur de la clé dépasse la capacité du coffre Windows.")
    blob = C.create_string_buffer(value)
    cred = Credential(type=1, name=target, size=len(value), blob=C.addressof(blob), persist=2)
    vault = C.WinDLL("advapi32", use_last_error=True)
    vault.CredWriteW.argtypes = [C.POINTER(Credential), W.DWORD]
    try:
        if not vault.CredWriteW(C.byref(cred), 0):
            raise OSError("Windows n’a pas pu enregistrer cette clé.")
    finally:
        C.memset(blob, 0, len(blob))
