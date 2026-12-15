# SPDX-License-Identifier: AGPL-3.0-or-later
"""Isolasi sys.path dan sys.modules mesin/ antar-tes pytest (banyak tes menyalin mesin/ ke TEMP lalu mengimpornya)."""
import sys
from pathlib import Path

import pytest

_REPO_MESIN = (Path(__file__).resolve().parent.parent / "mesin").resolve()
_MESIN_MODS = frozenset(p.stem for p in _REPO_MESIN.glob("*.py"))


@pytest.fixture(autouse=True)
def _isolasi_mesin(request):
    if request.module.__name__ == "uji_invarian":
        yield
        return
    path_awal = list(sys.path)
    disimpan = {nm: sys.modules.pop(nm) for nm in list(sys.modules) if nm in _MESIN_MODS}
    try:
        yield
    finally:
        sys.path[:] = path_awal
        for nm in list(sys.modules):
            if nm in _MESIN_MODS:
                del sys.modules[nm]
        sys.modules.update(disimpan)
