"""支持 python3 -m glassagent 直接启动。"""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
