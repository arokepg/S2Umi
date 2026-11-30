import logging

from .bot import S2Umi
from .config import Config


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = Config.from_env()
    S2Umi(config).run(config.discord_token, log_handler=None)


if __name__ == "__main__":
    main()
