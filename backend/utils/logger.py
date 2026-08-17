from pathlib import Path
import logging

from config.settings import settings


class LoggerService:
    """
    Central logging service used by every component.

    Features
    --------
    ✓ Console logging
    ✓ File logging
    ✓ Automatic log folder creation
    ✓ UTF-8 encoding
    ✓ No duplicate handlers
    ✓ Child loggers
    """

    _initialized = False

    @classmethod
    def initialize(cls):

        if cls._initialized:
            return

        log_dir = Path("logs")
        log_dir.mkdir(parents=True, exist_ok=True)

        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
        )

        root_logger = logging.getLogger("LoqAI")
        root_logger.setLevel(settings.LOG_LEVEL.upper())
        root_logger.propagate = False

        if root_logger.handlers:
            root_logger.handlers.clear()

        # Console Handler
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)

        # File Handler
        file_handler = logging.FileHandler(
            log_dir / "system.log",
            encoding="utf-8"
        )
        file_handler.setFormatter(formatter)

        root_logger.addHandler(console_handler)
        root_logger.addHandler(file_handler)

        cls._initialized = True

    @staticmethod
    def get_logger(name: str) -> logging.Logger:

        LoggerService.initialize()

        return logging.getLogger(f"LoqAI.{name}")


# Initialize once
LoggerService.initialize()

# Default system logger
logger = LoggerService.get_logger("System")