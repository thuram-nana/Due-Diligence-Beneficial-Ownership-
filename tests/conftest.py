import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import sigil_dd  # noqa: E402,F401  (puts engine/ on the path)
