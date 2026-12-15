"""Isolate host x87 instruction history using libc and NumPy, without Rastropy."""

import ctypes as c
import json
import os
import platform
import sys
import time
from collections import Counter

import numpy as np

if (
    platform.system() != "Linux"
    or platform.machine() != "x86_64"
    or platform.libc_ver()[0] != "glibc"
):
    raise SystemExit("requires Linux x86_64 glibc")
if "rastropy" in sys.modules:
    raise RuntimeError("expected an independent process")
lib = c.CDLL("libm.so.6")
Env = c.c_ubyte * 32
lib.fegetenv.argtypes = lib.fesetenv.argtypes = [c.POINTER(Env)]
before, prepared, after = Env(), Env(), Env()
values = np.array([0.25, 0.75], np.longdouble)


def load(image):
    if lib.fesetenv(c.byref(image)):
        raise RuntimeError("fesetenv failed")


def save(image):
    if lib.fegetenv(c.byref(image)):
        raise RuntimeError("fegetenv failed")


save(before)
try:
    np.add(values, values)
    save(prepared)
    if not any(prepared[12:16]):
        raise RuntimeError("No initial x87 instruction pointer")
    result = {}
    for kind in ["direct", "yield", "sleep"]:
        counts = Counter()
        for _ in range(256):
            load(prepared)
            if kind == "yield":
                os.sched_yield()
            if kind == "sleep":
                time.sleep(0.001)
            save(after)
            different = [i for i in range(32) if prepared[i] != after[i]]
            if not different:
                counts["same"] += 1
            elif set(different) <= set(range(12, 26)) and not any(after[12:16]):
                counts["ip_cleared_changes_limited_to_bytes_12_through_25"] += 1
            else:
                counts["other_differences"] += 1
        result[kind] = counts
finally:
    load(before)
print(json.dumps(result, indent=2))
