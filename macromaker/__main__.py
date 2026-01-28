"""
CLI entry point for MacroMaker.

This module provides the command-line interface for MacroMaker using click.
It supports two main commands (record and run) with various configuration
options that map to the Config dataclass.

Usage examples:
    macromaker record --ocr
    macromaker run sequence.yaml --name "John"
    macromaker record --corner-threshold 20 --ocr-confidence 50
"""

import sys
from typing import Dict, Optional, Tuple

import click
from loguru import logger

from . import __version__
from .config import Config
from .settings import ensure_tesseract_available, get_tesseract_path

# Version string used by click's --version flag
VERSION: str = __version__


def configure_logging(verbose: bool) -> None:
    """
    Configure loguru logging based on verbosity level.

    Parameters
    ----------
    verbose : bool
        If True, sets DEBUG level. Otherwise, INFO level.
    """
    # Remove default handler and add custom one
    logger.remove()

    level = "DEBUG" if verbose else "INFO"
    logger.add(
        sys.stderr,
        level=level,
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
    )


def build_config(
    failsafe: bool,
    corner_threshold: int,
    pause_delay: float,
    ocr_confidence: int,
    ocr_search_radius: int,
    notification_timeout: int,
    tesseract_path: Optional[str],
    fuzzy_threshold: float,
) -> Config:
    """
    Build a Config object from CLI options.

    Parameters
    ----------
    failsafe : bool
        Enable corner detection failsafe.
    corner_threshold : int
        Distance in pixels from corner to trigger failsafe.
    pause_delay : float
        Delay between pyautogui actions when failsafe enabled.
    ocr_confidence : int
        Minimum OCR confidence threshold (0-100).
    ocr_search_radius : int
        Radius in pixels to search for text near clicks.
    notification_timeout : int
        Duration for desktop notifications in seconds.
    tesseract_path : Optional[str]
        Custom path to tesseract executable.
    fuzzy_threshold : float
        Similarity threshold (0.0-1.0) for fuzzy text matching.

    Returns
    -------
    Config
        Configured Config object.
    """
    return Config(
        failsafe=failsafe,
        corner_threshold=corner_threshold,
        pause_delay=pause_delay,
        ocr_confidence=ocr_confidence,
        ocr_search_radius=ocr_search_radius,
        notification_timeout=notification_timeout,
        tesseract_path=tesseract_path,
        fuzzy_match_threshold=fuzzy_threshold,
    )


# Common options shared between commands
# These are the configurable constants exposed via CLI
common_options = [
    click.option(
        "--failsafe/--no-failsafe",
        default=True,
        help="Enable corner detection failsafe. Default: enabled.",
    ),
    click.option(
        "--corner-threshold",
        type=int,
        default=10,
        show_default=True,
        help="Distance in pixels from screen corner to trigger failsafe.",
    ),
    click.option(
        "--pause-delay",
        type=float,
        default=0.1,
        show_default=True,
        help="Delay in seconds between pyautogui actions (when failsafe enabled).",
    ),
    click.option(
        "--ocr-confidence",
        type=int,
        default=70,
        show_default=True,
        help="Minimum OCR confidence threshold (0-100).",
    ),
    click.option(
        "--ocr-search-radius",
        type=int,
        default=300,
        show_default=True,
        help="Radius in pixels to search for text near click locations.",
    ),
    click.option(
        "--notification-timeout",
        type=int,
        default=3,
        show_default=True,
        help="Duration in seconds for desktop notifications.",
    ),
    click.option(
        "--tesseract-path",
        type=click.Path(exists=True),
        default=None,
        help="Custom path to tesseract executable.",
    ),
    click.option(
        "--fuzzy-threshold",
        type=float,
        default=0.8,
        show_default=True,
        help="Similarity threshold (0.0-1.0) for fuzzy OCR text matching during playback.",
    ),
    click.option(
        "-v",
        "--verbose",
        is_flag=True,
        default=False,
        help="Enable verbose (DEBUG) logging.",
    ),
]


def add_options(options):
    """
    Decorator to add multiple options to a command.

    This helper allows defining shared options once and applying them
    to multiple commands without repetition.
    """

    def decorator(func):
        for option in reversed(options):
            func = option(func)
        return func

    return decorator


@click.group()
@click.version_option(version=VERSION, prog_name="MacroMaker")
def cli() -> None:
    """
    MacroMaker - Record and replay mouse automation sequences.

    Use 'macromaker record' to capture mouse clicks and timing.
    Use 'macromaker run' to replay a saved sequence.
    """
    pass


@cli.command()
@click.option(
    "--ocr",
    is_flag=True,
    default=False,
    help="Enable OCR text detection during recording.",
)
@add_options(common_options)
def record(
    ocr: bool,
    failsafe: bool,
    corner_threshold: int,
    pause_delay: float,
    ocr_confidence: int,
    ocr_search_radius: int,
    notification_timeout: int,
    tesseract_path: Optional[str],
    fuzzy_threshold: float,
    verbose: bool,
) -> None:
    """
    Record mouse clicks and timing to a sequence file.

    Captures mouse clicks with coordinates and timing information.
    Recording stops when you press ESC or move the mouse to any
    screen corner (if failsafe is enabled).

    The sequence is saved to a timestamped YAML file in the current
    directory.

    Examples:

        macromaker record

        macromaker record --ocr

        macromaker record --corner-threshold 20 --verbose
    """
    configure_logging(verbose=verbose)

    # If OCR is enabled, validate tesseract is available before proceeding
    # This gives immediate feedback rather than failing during recording
    effective_tesseract_path = tesseract_path
    if ocr:
        try:
            effective_tesseract_path = ensure_tesseract_available(
                cli_path=tesseract_path
            )
            logger.debug(f"Using tesseract at: {effective_tesseract_path}")
        except RuntimeError as e:
            logger.error(str(e))
            sys.exit(1)

    config = build_config(
        failsafe=failsafe,
        corner_threshold=corner_threshold,
        pause_delay=pause_delay,
        ocr_confidence=ocr_confidence,
        ocr_search_radius=ocr_search_radius,
        notification_timeout=notification_timeout,
        tesseract_path=effective_tesseract_path,
        fuzzy_threshold=fuzzy_threshold,
    )

    # Import here to avoid circular imports and speed up --help
    from .macromaker import MacroMaker

    try:
        logger.info("Starting recording mode...")
        macro_maker = MacroMaker(config=config)
        filename = macro_maker.record(use_ocr=ocr)
        logger.info(f"Recording saved to: {filename}")
    except KeyboardInterrupt:
        logger.info("Operation cancelled by user.")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Error: {e}")
        sys.exit(1)


@cli.command()
@click.argument("filename", type=click.Path(exists=True))
@click.option(
    "--var",
    "-V",
    multiple=True,
    type=(str, str),
    help="Runtime variable for substitution. Format: -V NAME value",
)
@add_options(common_options)
def run(
    filename: str,
    var: Tuple[Tuple[str, str], ...],
    failsafe: bool,
    corner_threshold: int,
    pause_delay: float,
    ocr_confidence: int,
    ocr_search_radius: int,
    notification_timeout: int,
    tesseract_path: Optional[str],
    fuzzy_threshold: float,
    verbose: bool,
) -> None:
    """
    Run a sequence from a YAML file.

    Replays a previously recorded sequence with proper timing.
    Coordinates are automatically translated for the current screen size.

    Variables can be passed using the -V flag for $$VARNAME substitution
    in the sequence file.

    Examples:

        macromaker run sequence.yaml

        macromaker run sequence.yaml -V NAME "John Doe" -V EMAIL "john@example.com"

        macromaker run sequence.yaml --no-failsafe --verbose
    """
    configure_logging(verbose=verbose)

    config = build_config(
        failsafe=failsafe,
        corner_threshold=corner_threshold,
        pause_delay=pause_delay,
        ocr_confidence=ocr_confidence,
        ocr_search_radius=ocr_search_radius,
        notification_timeout=notification_timeout,
        tesseract_path=tesseract_path,
        fuzzy_threshold=fuzzy_threshold,
    )

    # Convert tuple of tuples to dict
    variables: Dict[str, str] = dict(var)

    # Import here to avoid circular imports and speed up --help
    from .macromaker import MacroMaker

    try:
        logger.info(f"Running sequence from {filename}...")
        macro_maker = MacroMaker(config=config)
        macro_maker.run(filename=filename, variables=variables if variables else None)
    except KeyboardInterrupt:
        logger.info("Operation cancelled by user.")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Error: {e}")
        sys.exit(1)


@cli.command()
def gui() -> None:
    """
    Launch the MacroMaker graphical user interface.

    Opens a window with controls for recording and playing back macros.
    Recorded macros are saved to the user's data directory.

    Examples:

        macromaker gui
    """
    # Import here to avoid loading GUI dependencies for other commands
    from .gui import launch_gui

    launch_gui()


def main() -> None:
    """Main entry point for MacroMaker CLI."""
    cli()


if __name__ == "__main__":
    main()
