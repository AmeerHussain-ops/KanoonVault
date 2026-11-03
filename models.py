# Backward-compatible shim — real module at core/models.py
from core.models import *
from core import models as _mod
import sys
sys.modules[__name__] = _mod
