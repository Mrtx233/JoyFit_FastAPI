"""统一 UTC 控制台日志；不记录配置对象、输入值或凭据。"""

import logging
import time


def configure_logging(level: str) -> None:
    formatter = logging.Formatter(
        "%(asctime)sZ %(levelname)s %(name)s %(message)s", datefmt="%Y-%m-%dT%H:%M:%S"
    )
    formatter.converter = time.gmtime
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    logger = logging.getLogger("joyfit")
    logger.setLevel(level)
    logger.handlers = [handler]
    logger.propagate = False
