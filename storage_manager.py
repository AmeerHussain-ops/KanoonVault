# Backward-compatible shim — real module at core/storage_manager.py
from core.storage_manager import *
from core import storage_manager as _mod
import sys
sys.modules[__name__] = _mod
