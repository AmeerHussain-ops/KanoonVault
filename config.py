# Backward-compatible shim — real module at core/config.py
from core.config import *
from core import config as _mod
import sys
sys.modules[__name__] = _mod
