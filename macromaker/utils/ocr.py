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
        Find the line of text closest to a click location.

        Searches for all text in a wide rectangle around the click point,
        groups words by line (similar Y coordinates), and returns the full
        line of text that the click is on or closest to.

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
            Full line of text closest to click, None otherwise.

        Raises
        ------
        RuntimeError
            If OCR processing fails.
        """
        if search_radius is None:
            search_radius = self.search_radius

        data = pytesseract.image_to_data(
            screenshot, output_type=pytesseract.Output.DICT
        )

        # Collect all words within the search rectangle
        words_in_area = []
        line_height_tolerance = 20  # pixels tolerance for same-line grouping

        for i, text in enumerate(data["text"]):
            confidence = data["conf"][i]
            if text.strip() and confidence > self.confidence_threshold:
                word_left = data["left"][i]
                word_right = word_left + data["width"][i]
                word_top = data["top"][i]
                word_bottom = word_top + data["height"][i]
                word_center_x = word_left + data["width"][i] // 2
                word_center_y = word_top + data["height"][i] // 2

                # Check if word is within the search rectangle
                if (
                    abs(word_center_x - click_x) <= search_radius
                    and abs(word_center_y - click_y) <= search_radius
                ):
                    words_in_area.append(
                        {
                            "text": text.strip(),
                            "left": word_left,
                            "center_y": word_center_y,
                            "top": word_top,
                        }
                    )

        if not words_in_area:
            logger.debug(f"No text found within {search_radius}px of click")
            return None

        # Group words by line (similar Y coordinate)
        lines = []
        words_in_area.sort(key=lambda w: (w["center_y"], w["left"]))

        current_line = [words_in_area[0]]
        current_line_y = words_in_area[0]["center_y"]

        for word in words_in_area[1:]:
            if abs(word["center_y"] - current_line_y) <= line_height_tolerance:
                current_line.append(word)
            else:
                lines.append(current_line)
                current_line = [word]
                current_line_y = word["center_y"]
        lines.append(current_line)

        # Find the line closest to the click Y coordinate
        closest_line = None
        min_y_distance = float("inf")

        for line in lines:
            line_y = sum(w["center_y"] for w in line) / len(line)
            y_distance = abs(line_y - click_y)
            if y_distance < min_y_distance:
                min_y_distance = y_distance
                closest_line = line

        if closest_line:
            # Sort words left-to-right and join
            closest_line.sort(key=lambda w: w["left"])
            line_text = " ".join(w["text"] for w in closest_line)
            logger.debug(
                f"Found line text '{line_text}' at Y distance {min_y_distance:.1f}px"
            )
            return line_text

        return None
