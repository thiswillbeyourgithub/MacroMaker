"""
OCR functionality using tesseract to find text locations on screen.

This module provides OCR capabilities for MacroMaker, allowing it to identify
text near click locations. This enables more meaningful sequence documentation
and potential text-based click targeting in the future.

Design decisions:
- Uses pytesseract as a wrapper around Tesseract OCR
- Confidence thresholds and search radii are configurable to balance
  accuracy vs. false positives
- Graceful degradation: if tesseract is unavailable, the handler raises
  an exception at init time so the caller can handle it
"""

import os
from typing import Optional, Tuple

import pytesseract
from loguru import logger
from PIL import Image


class OCRHandler:
    """
    Handles OCR operations for finding text locations.

    This class wraps pytesseract to provide text detection capabilities.
    It can find specific text in screenshots or identify the closest text
    to a given coordinate.

    Attributes
    ----------
    confidence_threshold : int
        Minimum confidence (0-100) for accepting OCR results.
    search_radius : int
        Default radius in pixels for proximity searches.
    """

    def __init__(
        self,
        tesseract_path: Optional[str] = None,
        confidence_threshold: int = 30,
        search_radius: int = 100,
    ) -> None:
        """
        Initialize OCR handler with optional tesseract path.

        Parameters
        ----------
        tesseract_path : Optional[str]
            Custom path to tesseract executable. If None, uses system PATH.
        confidence_threshold : int
            Minimum confidence (0-100) for accepting OCR results. Default: 30.
        search_radius : int
            Default radius in pixels for proximity searches. Default: 100.

        Raises
        ------
        FileNotFoundError
            If tesseract_path is specified but doesn't exist.
        RuntimeError
            If tesseract is not available or not properly installed.
        """
        self.confidence_threshold = confidence_threshold
        self.search_radius = search_radius

        if tesseract_path:
            if not os.path.exists(tesseract_path):
                raise FileNotFoundError(
                    f"Tesseract not found at specified path: {tesseract_path}"
                )
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
            logger.debug(f"Using custom tesseract path: {tesseract_path}")

        # Test tesseract availability
        try:
            version = pytesseract.get_tesseract_version()
            logger.debug(f"Tesseract version: {version}")
        except Exception as e:
            raise RuntimeError(
                f"Tesseract not available or not properly installed: {e}"
            )

    def find_text_location(
        self, screenshot: Image.Image, target_text: str
    ) -> Optional[Tuple[int, int]]:
        """
        Find the location of text in a screenshot.

        Searches for the target text in the screenshot using OCR and returns
        the center coordinates of the first match with sufficient confidence.

        Parameters
        ----------
        screenshot : Image.Image
            PIL Image of the screen to search.
        target_text : str
            Text to search for (case-insensitive partial match).

        Returns
        -------
        Optional[Tuple[int, int]]
            Tuple of (x, y) center coordinates if found, None otherwise.
        """
        try:
            # Get text data with bounding boxes
            data = pytesseract.image_to_data(
                screenshot, output_type=pytesseract.Output.DICT
            )

            # Find matching text
            for i, text in enumerate(data["text"]):
                confidence = data["conf"][i]
                if (
                    target_text.lower() in text.lower()
                    and confidence > self.confidence_threshold
                ):
                    x = data["left"][i] + data["width"][i] // 2
                    y = data["top"][i] + data["height"][i] // 2
                    logger.debug(
                        f"Found '{target_text}' at ({x}, {y}) with confidence {confidence}"
                    )
                    return (x, y)

            return None
        except Exception as e:
            logger.error(f"OCR error during text location search: {e}")
            return None

    def find_closest_text(
        self,
        screenshot: Image.Image,
        click_x: int,
        click_y: int,
        search_radius: Optional[int] = None,
    ) -> Optional[str]:
        """
        Find the closest text to a click location.

        Searches for all text in the screenshot and returns the text
        closest to the specified coordinates, within the search radius.

        Parameters
        ----------
        screenshot : Image.Image
            PIL Image of the screen to search.
        click_x : int
            X coordinate of the click location.
        click_y : int
            Y coordinate of the click location.
        search_radius : Optional[int]
            Radius in pixels to search around click point.
            If None, uses the instance's default search_radius.

        Returns
        -------
        Optional[str]
            Closest text string if found within radius, None otherwise.
        """
        if search_radius is None:
            search_radius = self.search_radius

        try:
            data = pytesseract.image_to_data(
                screenshot, output_type=pytesseract.Output.DICT
            )

            closest_text = None
            min_distance = float("inf")

            for i, text in enumerate(data["text"]):
                confidence = data["conf"][i]
                if text.strip() and confidence > self.confidence_threshold:
                    # Calculate center of text bounding box
                    text_x = data["left"][i] + data["width"][i] // 2
                    text_y = data["top"][i] + data["height"][i] // 2

                    # Euclidean distance to click location
                    distance = ((text_x - click_x) ** 2 + (text_y - click_y) ** 2) ** 0.5

                    if distance <= search_radius and distance < min_distance:
                        min_distance = distance
                        closest_text = text.strip()

            if closest_text:
                logger.debug(
                    f"Found closest text '{closest_text}' at distance {min_distance:.1f}px"
                )

            return closest_text
        except Exception as e:
            logger.error(f"OCR error during closest text search: {e}")
            return None
