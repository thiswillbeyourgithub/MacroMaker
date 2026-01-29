"""
Settings management for MacroMaker.

This module handles persistent user settings and macro storage. Uses a robust
folder approach that falls back to ~/.macromaker if platformdirs fails (which
can happen on some corporate/restricted installations).

Design decisions:
- Uses YAML for settings file (consistent with sequence files)
- Primary storage: ~/.macromaker (simple, reliable, works everywhere)
- Fallback: platformdirs if home dir approach fails
- Provides functions to validate tesseract availability
- Falls back gracefully when settings file doesn't exist
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

import pytesseract
import yaml
from loguru import logger


# Application name
APP_NAME: str = "macromaker"

# Settings filename
SETTINGS_FILENAME: str = "settings.yaml"

# Subfolders within the data directory
MACROS_SUBFOLDER: str = "macros"


def get_data_directory() -> Path:
    """
    Get the MacroMaker data directory using a robust approach.

    Uses ~/.macromaker as primary location (simple, reliable, works on
    corporate/restricted systems). Falls back to platformdirs if the
    home directory approach fails.

    Returns
    -------
    Path
        Path to the data directory (created if needed).
    """
    # Primary: ~/.macromaker (works reliably across all systems)
    home = Path.home()
    data_dir = home / f".{APP_NAME}"

    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        # Test write access by creating a test file
        test_file = data_dir / ".write_test"
        test_file.touch()
        test_file.unlink()
        logger.debug(f"Using data directory: {data_dir}")
        return data_dir
    except (OSError, PermissionError) as e:
        logger.warning(f"Cannot use ~/.{APP_NAME}: {e}, trying platformdirs")

    # Fallback: platformdirs (might work on some restricted systems)
    try:
        import platformdirs
        data_dir = Path(platformdirs.user_data_dir(appname=APP_NAME))
        data_dir.mkdir(parents=True, exist_ok=True)
        logger.debug(f"Using platformdirs data directory: {data_dir}")
        return data_dir
    except Exception as e:
        logger.error(f"Cannot create data directory: {e}")
        # Last resort: current directory
        data_dir = Path.cwd() / f".{APP_NAME}"
        data_dir.mkdir(parents=True, exist_ok=True)
        logger.warning(f"Using current directory fallback: {data_dir}")
        return data_dir


def get_macros_directory() -> Path:
    """
    Get the directory where recorded macros are stored.

    Returns
    -------
    Path
        Path to the macros directory (created if needed).
    """
    macros_dir = get_data_directory() / MACROS_SUBFOLDER
    macros_dir.mkdir(parents=True, exist_ok=True)
    return macros_dir


def get_settings_path() -> Path:
    """
    Get the path to the settings file.

    Returns
    -------
    Path
        Path to the settings file (directory created if needed).
    """
    return get_data_directory() / SETTINGS_FILENAME


def open_data_directory() -> bool:
    """
    Open the data directory in the system file manager.

    Returns
    -------
    bool
        True if successful, False otherwise.
    """
    data_dir = get_data_directory()

    try:
        if sys.platform == "win32":
            os.startfile(str(data_dir))
        elif sys.platform == "darwin":
            subprocess.run(["open", str(data_dir)], check=True)
        else:
            # Linux - try xdg-open first, then common file managers
            try:
                subprocess.run(["xdg-open", str(data_dir)], check=True)
            except FileNotFoundError:
                # Fallback to common file managers
                for fm in ["nautilus", "dolphin", "thunar", "pcmanfm", "nemo"]:
                    if shutil.which(fm):
                        subprocess.run([fm, str(data_dir)], check=True)
                        break
                else:
                    logger.warning("No file manager found")
                    return False
        return True
    except Exception as e:
        logger.error(f"Failed to open data directory: {e}")
        return False


def load_settings() -> dict:
    """
    Load settings from the settings file.

    Returns
    -------
    dict
        Settings dictionary, or empty dict if file doesn't exist.
    """
    settings_path = get_settings_path()
    if not settings_path.exists():
        return {}

    try:
        with open(settings_path, "r") as f:
            settings = yaml.safe_load(f) or {}
            logger.debug(f"Loaded settings from {settings_path}")
            return settings
    except Exception as e:
        logger.warning(f"Failed to load settings: {e}")
        return {}


def save_settings(settings: dict) -> None:
    """
    Save settings to the settings file.

    Parameters
    ----------
    settings : dict
        Settings dictionary to save.
    """
    settings_path = get_settings_path()
    try:
        with open(settings_path, "w") as f:
            yaml.safe_dump(settings, f, default_flow_style=False)
        logger.debug(f"Saved settings to {settings_path}")
    except Exception as e:
        logger.error(f"Failed to save settings: {e}")


def get_tesseract_path() -> Optional[str]:
    """
    Get the configured tesseract path from settings.

    Returns
    -------
    Optional[str]
        Tesseract path if configured, None otherwise.
    """
    settings = load_settings()
    return settings.get("tesseract_path")


def set_tesseract_path(path: str) -> None:
    """
    Save the tesseract path to settings.

    Parameters
    ----------
    path : str
        Path to the tesseract executable.
    """
    settings = load_settings()
    settings["tesseract_path"] = path
    save_settings(settings)
    logger.info(f"Tesseract path saved: {path}")


def get_ocr_enabled() -> bool:
    """
    Get the OCR enabled setting.

    Returns
    -------
    bool
        True if OCR is enabled by default, False otherwise.
    """
    settings = load_settings()
    return settings.get("ocr_enabled", False)


def set_ocr_enabled(enabled: bool) -> None:
    """
    Save the OCR enabled setting.

    Parameters
    ----------
    enabled : bool
        Whether OCR should be enabled by default.
    """
    settings = load_settings()
    settings["ocr_enabled"] = enabled
    save_settings(settings)


def validate_tesseract_at_path(path: str) -> bool:
    """
    Validate that tesseract exists and works at the given path.

    Parameters
    ----------
    path : str
        Path to the tesseract executable.

    Returns
    -------
    bool
        True if tesseract is valid and working, False otherwise.
    """
    if not os.path.exists(path):
        logger.debug(f"Tesseract path does not exist: {path}")
        return False

    # Temporarily set the path and try to get version
    old_cmd = pytesseract.pytesseract.tesseract_cmd
    try:
        pytesseract.pytesseract.tesseract_cmd = path
        version = pytesseract.get_tesseract_version()
        logger.debug(f"Tesseract at {path} is version {version}")
        return True
    except Exception as e:
        logger.debug(f"Tesseract validation failed at {path}: {e}")
        return False
    finally:
        pytesseract.pytesseract.tesseract_cmd = old_cmd


def find_tesseract() -> Optional[str]:
    """
    Try to find a working tesseract installation.

    Checks in order:
    1. System PATH (default pytesseract behavior)
    2. Configured path from settings
    3. Common installation locations

    Returns
    -------
    Optional[str]
        Path to working tesseract executable, or None if not found.
    """
    # Try system PATH first (pytesseract default)
    try:
        version = pytesseract.get_tesseract_version()
        logger.debug(f"Found tesseract in PATH, version {version}")
        return "tesseract"  # Return the command name, not full path
    except Exception:
        pass

    # Try configured path from settings
    configured_path = get_tesseract_path()
    if configured_path and validate_tesseract_at_path(configured_path):
        logger.debug(f"Using configured tesseract path: {configured_path}")
        return configured_path

    # Try common installation locations
    common_paths = [
        # Linux
        "/usr/bin/tesseract",
        "/usr/local/bin/tesseract",
        # macOS (Homebrew)
        "/opt/homebrew/bin/tesseract",
        "/usr/local/opt/tesseract/bin/tesseract",
        # Windows
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]

    for path in common_paths:
        if validate_tesseract_at_path(path):
            logger.debug(f"Found tesseract at common location: {path}")
            return path

    # Also try shutil.which as a fallback
    which_result = shutil.which("tesseract")
    if which_result and validate_tesseract_at_path(which_result):
        logger.debug(f"Found tesseract via which: {which_result}")
        return which_result

    logger.debug("No working tesseract installation found")
    return None


def ensure_tesseract_available(cli_path: Optional[str] = None) -> str:
    """
    Ensure tesseract is available, raising an error if not.

    Checks tesseract availability in order:
    1. CLI-provided path (if given)
    2. System PATH
    3. Configured path from settings
    4. Common installation locations

    Parameters
    ----------
    cli_path : Optional[str]
        Path provided via CLI --tesseract-path option.

    Returns
    -------
    str
        Path to working tesseract executable.

    Raises
    ------
    RuntimeError
        If tesseract cannot be found or is not working.
    """
    # If CLI path provided, use it (and validate)
    if cli_path:
        if validate_tesseract_at_path(cli_path):
            return cli_path
        raise RuntimeError(
            f"Tesseract not found or not working at specified path: {cli_path}"
        )

    # Try to find tesseract automatically
    found_path = find_tesseract()
    if found_path:
        return found_path

    # Not found - raise helpful error
    raise RuntimeError(
        "Tesseract OCR is required for OCR functionality but was not found.\n"
        "Please install tesseract:\n"
        "  - Linux: sudo apt install tesseract-ocr\n"
        "  - macOS: brew install tesseract\n"
        "  - Windows: Download from https://github.com/UB-Mannheim/tesseract/wiki\n"
        "Or specify the path with --tesseract-path"
    )
