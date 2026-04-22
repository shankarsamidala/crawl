"""
Logging configuration — Rich-powered pretty output for the console.
"""

import logging

from rich.logging import RichHandler

from app.core.log_ui import console


def setup_logging(level: str = "INFO") -> None:
    """Route stdlib logging through a RichHandler."""
    for handler in logging.root.handlers[:]:
        logging.root.removeHandler(handler)

    handler = RichHandler(
        console=console,
        show_time=True,
        show_level=True,
        show_path=False,
        rich_tracebacks=True,
        markup=True,
        log_time_format="[%H:%M:%S]",
    )
    handler.setFormatter(logging.Formatter("%(message)s"))

    logging.root.setLevel(level)
    logging.root.addHandler(handler)

    # Tone down noisy libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
