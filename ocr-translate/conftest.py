"""pytest 根配置：确保 `screentranslate` 包可被 import。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
