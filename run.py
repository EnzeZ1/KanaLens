"""Windows entry point: python run.py [--demo]."""
from __future__ import annotations

import sys


def main() -> int:
    if "--version" in sys.argv:
        from pathlib import Path
        from kana_lens import __version__
        print(f"Kana Lens {__version__}")
        print("Entry: " + str(Path(__file__).resolve()))
        return 0
    try:
        from kana_lens.app import launch
    except ImportError as exc:
        message = (
            "Kana Lens dependencies are missing. Run setup.bat first.\n"
            "缺少 Kana Lens 运行依赖，请先运行 setup.bat。\n\n" + str(exc)
        )
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, message, "Kana Lens", 0x10)
        print(message, file=sys.stderr)
        return 1
    try:
        return launch(demo="--demo" in sys.argv)
    except Exception:
        import traceback
        traceback.print_exc()
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                None,
                "Startup failed. Run start_debug.bat to see the error.\n"
                "启动失败。请运行 start_debug.bat 查看错误信息。",
                "Kana Lens", 0x10)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
