"""开发启动入口：python -m app（默认单 worker，不依赖 cwd 读取配置）。"""

import sys

import uvicorn
from pydantic import ValidationError
from pydantic_settings import SettingsError

from app.core.config import Settings
from app.main import create_app


def main() -> int:
    try:
        settings = Settings()
    except ValidationError as error:
        # 不输出 error.errors() 的 input，也不打印配置对象或真实密钥。
        fields = sorted({str(item["loc"][0]) for item in error.errors() if item["loc"]})
        print(
            "配置无效：" + ", ".join(fields) + "；请检查 backend/.env 或环境变量", file=sys.stderr
        )
        return 2
    except SettingsError:
        print("配置无效：环境变量格式错误；请检查 backend/.env 或环境变量", file=sys.stderr)
        return 2
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
