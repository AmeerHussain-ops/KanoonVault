# Backward-compatible shim — real module at core/credentials.py
from core.credentials import *
from core import credentials as _mod
import sys
sys.modules[__name__] = _mod
