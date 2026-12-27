"""Launch the installed offline snapshot or the development checkout."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
skill = Path(__file__).resolve().parents[1]
core = skill / "core"
if not core.is_dir():
    core = skill.parent.parent
if not (core / "mind/__main__.py").is_file():
    sys.exit("未找到 Graphics Mind 核心，请安装完整离线包")
sys.path.insert(0, str(core))
from mind.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
