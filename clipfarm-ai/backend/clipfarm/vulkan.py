"""Asks the Vulkan driver which devices exist. python -m clipfarm.vulkan prints them as JSON.

Run in its own process, because a faulty graphics driver can take the calling program down with it.
"""
from __future__ import annotations

import ctypes as c
import json
import subprocess
import sys
from pathlib import Path

KINDS = {0: "other", 1: "integrated", 2: "discrete", 3: "virtual", 4: "processor"}


def _enumerate() -> list[dict]:
    vk = c.WinDLL("vulkan-1.dll") if sys.platform == "win32" else c.CDLL("libvulkan.so.1")

    class InstanceInfo(c.Structure):
        _fields_ = [("sType", c.c_uint32), ("pNext", c.c_void_p), ("flags", c.c_uint32), ("app", c.c_void_p),
                    ("layers", c.c_uint32), ("ppLayers", c.c_void_p), ("exts", c.c_uint32), ("ppExts", c.c_void_p)]
    vk.vkEnumeratePhysicalDevices.argtypes = [c.c_void_p, c.POINTER(c.c_uint32), c.c_void_p]
    vk.vkGetPhysicalDeviceProperties.argtypes = [c.c_void_p, c.c_void_p]
    vk.vkGetPhysicalDeviceProperties.restype = None
    vk.vkCreateInstance.argtypes = [c.c_void_p, c.c_void_p, c.c_void_p]
    inst = c.c_void_p()
    r = vk.vkCreateInstance(c.byref(InstanceInfo(sType=1)), None, c.byref(inst))
    if r == -9:  # VK_ERROR_INCOMPATIBLE_DRIVER: the loader found no driver at all
        return []
    if r != 0:
        raise OSError(f"vkCreateInstance returned {r}")
    n = c.c_uint32()
    vk.vkEnumeratePhysicalDevices(inst, c.byref(n), None)
    if not n.value:
        return []
    devs = (c.c_void_p * n.value)()
    vk.vkEnumeratePhysicalDevices(inst, c.byref(n), devs)
    out = []
    for d in devs[: n.value]:
        props = c.create_string_buffer(4096)  # VkPhysicalDeviceProperties: type at byte 16, name at byte 20
        vk.vkGetPhysicalDeviceProperties(d, props)
        out.append({"name": props.raw[20:276].split(b"\0")[0].decode("utf-8", "replace"), "kind": KINDS.get(int.from_bytes(props.raw[16:20], "little"), "other")})
    return out


_found: list = []


def devices() -> list[dict] | None:
    """None when the question could not be answered."""
    if not _found:
        from .media import popen_kw
        try:
            r = subprocess.run([sys.executable, "-X", "utf8", "-m", "clipfarm.vulkan"], cwd=Path(__file__).resolve().parents[1],
                               capture_output=True, stdin=subprocess.DEVNULL, timeout=30, **popen_kw())
            _found.append(json.loads(r.stdout))
        except (OSError, ValueError, subprocess.TimeoutExpired):
            _found.append(None)
    return _found[0]


if __name__ == "__main__":
    print(json.dumps(_enumerate()))
