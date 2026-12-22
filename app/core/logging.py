"""Central logging configuration module."""

import io
import logging
import sys


def setup_logger(name: str = "perry_music", level: int = logging.INFO) -> logging.Logger:
    """Configures and retrieves the application logger.

    Args:
        name: Name of the logger instance.
        level: Logging level (default INFO).

    Returns:
        logging.Logger: Configured logger.
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(level)

        # Ensure safe UTF-8 output on Windows consoles
        stream = sys.stdout
        if hasattr(sys.stdout, "reconfigure"):
            try:
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
                stream = sys.stdout
            except Exception:
                stream = sys.stdout
        elif hasattr(sys.stdout, "buffer"):
            stream = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

        handler = logging.StreamHandler(stream)
        handler.setLevel(level)
        formatter = logging.Formatter(
            fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger


logger = setup_logger()
