# Backward-compatible shim — real module at core/database.py
from core.database import *
from core import database as _mod
import sys
sys.modules[__name__] = _mod
