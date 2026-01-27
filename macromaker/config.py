"""
Configuration dataclass for MacroMaker.

This module defines the Config dataclass that holds all configurable parameters
for MacroMaker. These values can be overridden via CLI options, allowing users
to customize behavior without modifying code.

Design rationale: Using a dataclass provides type safety, default values,
and easy serialization. The config is passed through the application rather
than using global state, making testing and customization straightforward.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Config:
    """
    Configuration settings for MacroMaker.

    This dataclass holds all tunable parameters that affect MacroMaker's
    behavior during recording and playback. Default values are chosen to
    work well for most use cases, but can be adjusted via CLI flags.

    Attributes
    ----------
    failsafe : bool
        Enable corner detection failsafe. When True, moving the mouse to
        any screen corner will stop recording/playback. Default: True.
    corner_threshold : int
        Distance in pixels from screen corner to trigger failsafe.
        Smaller values require more precise corner positioning.
        Default: 10 pixels.
    pause_delay : float
        Delay in seconds between pyautogui actions when failsafe is enabled.
        Allows time for failsafe detection. Default: 0.1 seconds.
    ocr_confidence : int
        Minimum confidence threshold (0-100) for OCR text detection.
        Higher values reduce false positives but may miss valid text.
        Default: 70 (increased from 30 to improve targeting accuracy).
    ocr_search_radius : int
        Radius in pixels to search for text near a click location.
        Larger values find more distant text. Default: 300 pixels.
    notification_timeout : int
        Duration in seconds for desktop notifications. Default: 3 seconds.
    tesseract_path : Optional[str]
        Custom path to tesseract executable. If None, uses system PATH.
        Default: None.
    fuzzy_match_threshold : float
        Similarity threshold (0.0-1.0) for fuzzy text matching during playback.
        Used when exact OCR text match fails; rapidfuzz finds best match above
        this threshold. Higher values require closer matches. Default: 0.8 (80%).
    """

    failsafe: bool = True
    corner_threshold: int = 10
    pause_delay: float = 0.1
    ocr_confidence: int = 70
    ocr_search_radius: int = 300
    notification_timeout: int = 3
    tesseract_path: Optional[str] = None
    fuzzy_match_threshold: float = 0.8


# Default configuration instance for convenience
# This allows importing `from macromaker.config import DEFAULT_CONFIG`
DEFAULT_CONFIG: Config = Config()
