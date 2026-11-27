"""支持从任意cwd直接执行此文件，复用同一个安全启动入口。"""

from app.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
