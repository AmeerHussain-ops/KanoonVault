# Backward-compatible shim — real module at core/folder_dialog.py
from core.folder_dialog import *
from core import folder_dialog as _mod
import sys
sys.modules[__name__] = _mod
