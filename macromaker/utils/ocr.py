"""
OCR functionality using tesseract to find text locations on screen.

This module provides OCR capabilities for MacroMaker, allowing it to identify
text near click locations. This enables both meaningful sequence documentation
and OCR-based click targeting during playback.

Design decisions:
- Uses pytesseract as a wrapper around Tesseract OCR
- Confidence thresholds and search radii are configurable to balance
  accuracy vs. false positives
- Graceful degradation: if tesseract is unavailable, the handler raises
  an exception at init time so the caller can handle it
- find_closest_text() returns rich result with bbox info to enable
  computing click offset from text center for playback targeting
- find_text_location_fuzzy() provides fallback matching using rapidfuzz
  when exact text doesn't match (handles minor text changes)
"""

import os
from dataclasses import dataclass
from typing import List, Optional, Tuple

import pytesseract
from loguru import logger
from PIL import Image
from rapidfuzz import fuzz


@dataclass
class TextMatch:
    """
    Result from OCR text search containing text and bounding box info.

    This dataclass holds the complete information about a detected text match,
    including the text string and its bounding box center coordinates. The center
    coordinates are for the specific word closest to the click (not the line center),
    enabling precise click offset computation for playback targeting.

    Attributes
    ----------
    text : str
        The detected text string (full line for matching context).
    center_x : int
        X coordinate of the closest word's bounding box center.
    center_y : int
        Y coordinate of the closest word's bounding box center.
    confidence : float
        OCR confidence score (0-100) for this match.
    word : str
        The specific word closest to the click point. Used during playback
        to find the exact word within the matched line.
    """

    text: str
    center_x: int
    center_y: int
    confidence: float
    word: str = ""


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
        self,
        screenshot: Image.Image,
        target_text: str,
        target_word: Optional[str] = None,
    ) -> Optional[Tuple[int, int]]:
        """
        Find the location of text in a screenshot.

        Searches for the target text in the screenshot using OCR. Since OCR text
        is stored as grouped lines (from find_closest_text), this method also
        searches through grouped lines rather than individual words to ensure
        multi-word text like "Submit Button" can be found.

        The search is case-insensitive and uses substring matching, so
        target_text="Submit" will match a line containing "Submit Button".

        When target_word is provided, finds the specific word within the matched
        line and returns its center coordinates. This enables precise click
        targeting when the user clicked on a specific word within a longer line.

        Parameters
        ----------
        screenshot : Image.Image
            PIL Image of the screen to search.
        target_text : str
            Text to search for (case-insensitive partial match).
        target_word : Optional[str]
            Specific word within the line to locate. If provided, returns
            the center of this word instead of the line center.

        Returns
        -------
        Optional[Tuple[int, int]]
            Tuple of (x, y) center coordinates if found, None otherwise.
        """
        try:
            # If we have a target_word, we need word-level positions
            # Use _extract_all_words_with_lines for precise word targeting
            if target_word:
                return self._find_word_in_line(
                    screenshot=screenshot,
                    target_text=target_text,
                    target_word=target_word,
                )

            # No target_word - use line-level matching (backward compatibility)
            all_lines = self._extract_all_lines(screenshot=screenshot)

            if not all_lines:
                logger.debug("No text found in screenshot")
                return None

            # Search for exact substring match (case-insensitive)
            target_lower = target_text.lower()
            for line in all_lines:
                if target_lower in line.text.lower():
                    logger.debug(
                        f"Found '{target_text}' in line '{line.text}' "
                        f"at ({line.center_x}, {line.center_y}) "
                        f"with confidence {line.confidence:.1f}"
                    )
                    return (line.center_x, line.center_y)

            logger.debug(f"No exact match found for '{target_text}'")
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
    ) -> Optional[TextMatch]:
        """
        Find the line of text closest to a click location.

        Searches for all text in a wide rectangle around the click point,
        groups words by line (similar Y coordinates), and returns a TextMatch
        containing the full line of text and its bounding box center coordinates.

        The bounding box center is computed as the horizontal center of the entire
        line (leftmost to rightmost word) and the average vertical center of all
        words in the line. This enables computing precise click offsets for
        playback targeting.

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
        Optional[TextMatch]
            TextMatch with text and bbox center coordinates if found, None otherwise.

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
        # Store additional bbox info for computing line center
        words_in_area = []
        line_height_tolerance = 20  # pixels tolerance for same-line grouping

        for i, text in enumerate(data["text"]):
            confidence = data["conf"][i]
            if text.strip() and confidence > self.confidence_threshold:
                word_left = data["left"][i]
                word_width = data["width"][i]
                word_right = word_left + word_width
                word_top = data["top"][i]
                word_height = data["height"][i]
                word_center_x = word_left + word_width // 2
                word_center_y = word_top + word_height // 2

                # Check if word is within the search rectangle
                if (
                    abs(word_center_x - click_x) <= search_radius
                    and abs(word_center_y - click_y) <= search_radius
                ):
                    words_in_area.append(
                        {
                            "text": text.strip(),
                            "left": word_left,
                            "right": word_right,
                            "center_y": word_center_y,
                            "top": word_top,
                            "confidence": confidence,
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

            # Find the word closest to the click point within this line
            # This gives us a precise anchor for offset calculation, rather than
            # using the line center which can be far from where the user clicked
            closest_word = None
            min_word_distance = float("inf")
            for word in closest_line:
                word_center_x = (word["left"] + word["right"]) // 2
                dx = word_center_x - click_x
                dy = word["center_y"] - click_y
                distance = (dx * dx + dy * dy) ** 0.5
                if distance < min_word_distance:
                    min_word_distance = distance
                    closest_word = word

            # Use the closest word's center for precise offset calculation
            word_center_x = (closest_word["left"] + closest_word["right"]) // 2
            word_center_y = closest_word["center_y"]
            avg_confidence = sum(w["confidence"] for w in closest_line) / len(closest_line)

            logger.debug(
                f"Found line text '{line_text}', closest word '{closest_word['text']}' "
                f"at ({word_center_x}, {word_center_y}), "
                f"Y distance {min_y_distance:.1f}px, avg confidence {avg_confidence:.1f}"
            )
            return TextMatch(
                text=line_text,
                center_x=word_center_x,
                center_y=word_center_y,
                confidence=avg_confidence,
                word=closest_word["text"],
            )

        return None

    def _extract_all_lines(
        self, screenshot: Image.Image
    ) -> List[TextMatch]:
        """
        Extract all text lines from a screenshot with their bounding box info.

        This helper method performs OCR on the entire screenshot and groups
        words into lines, returning TextMatch objects for each line. This is
        used by find_text_location_fuzzy() to get all candidate lines for
        fuzzy matching.

        Parameters
        ----------
        screenshot : Image.Image
            PIL Image of the screen to search.

        Returns
        -------
        List[TextMatch]
            List of TextMatch objects, one per detected text line.
        """
        data = pytesseract.image_to_data(
            screenshot, output_type=pytesseract.Output.DICT
        )

        # Collect all words meeting confidence threshold
        all_words = []
        line_height_tolerance = 20  # pixels tolerance for same-line grouping

        for i, text in enumerate(data["text"]):
            confidence = data["conf"][i]
            if text.strip() and confidence > self.confidence_threshold:
                word_left = data["left"][i]
                word_width = data["width"][i]
                word_right = word_left + word_width
                word_top = data["top"][i]
                word_height = data["height"][i]
                word_center_y = word_top + word_height // 2

                all_words.append(
                    {
                        "text": text.strip(),
                        "left": word_left,
                        "right": word_right,
                        "center_y": word_center_y,
                        "confidence": confidence,
                    }
                )

        if not all_words:
            return []

        # Group words by line (similar Y coordinate)
        all_words.sort(key=lambda w: (w["center_y"], w["left"]))
        lines = []
        current_line = [all_words[0]]
        current_line_y = all_words[0]["center_y"]

        for word in all_words[1:]:
            if abs(word["center_y"] - current_line_y) <= line_height_tolerance:
                current_line.append(word)
            else:
                lines.append(current_line)
                current_line = [word]
                current_line_y = word["center_y"]
        lines.append(current_line)

        # Convert each line to a TextMatch
        results = []
        for line in lines:
            line.sort(key=lambda w: w["left"])
            line_text = " ".join(w["text"] for w in line)
            line_left = min(w["left"] for w in line)
            line_right = max(w["right"] for w in line)
            line_center_x = (line_left + line_right) // 2
            line_center_y = int(sum(w["center_y"] for w in line) / len(line))
            avg_confidence = sum(w["confidence"] for w in line) / len(line)

            results.append(
                TextMatch(
                    text=line_text,
                    center_x=line_center_x,
                    center_y=line_center_y,
                    confidence=avg_confidence,
                )
            )

        return results

    def _find_word_in_line(
        self,
        screenshot: Image.Image,
        target_text: str,
        target_word: str,
    ) -> Optional[Tuple[int, int]]:
        """
        Find a specific word within a line of text.

        Searches the screenshot for lines containing target_text, then locates
        the specific target_word within that line and returns its center.
        This enables precise click targeting when the user clicked on a specific
        word within a longer line.

        Parameters
        ----------
        screenshot : Image.Image
            PIL Image of the screen to search.
        target_text : str
            Line text to search for (case-insensitive partial match).
        target_word : str
            Specific word within the line to locate.

        Returns
        -------
        Optional[Tuple[int, int]]
            Tuple of (x, y) center of the word if found, None otherwise.
        """
        # Get raw OCR data to access word-level positions
        data = pytesseract.image_to_data(
            screenshot, output_type=pytesseract.Output.DICT
        )

        # Collect all words meeting confidence threshold with position info
        all_words = []
        line_height_tolerance = 20

        for i, text in enumerate(data["text"]):
            confidence = data["conf"][i]
            if text.strip() and confidence > self.confidence_threshold:
                word_left = data["left"][i]
                word_width = data["width"][i]
                word_right = word_left + word_width
                word_top = data["top"][i]
                word_height = data["height"][i]
                word_center_x = (word_left + word_right) // 2
                word_center_y = word_top + word_height // 2

                all_words.append({
                    "text": text.strip(),
                    "left": word_left,
                    "right": word_right,
                    "center_x": word_center_x,
                    "center_y": word_center_y,
                    "confidence": confidence,
                })

        if not all_words:
            logger.debug("No words found in screenshot")
            return None

        # Group words by line (similar Y coordinate)
        all_words.sort(key=lambda w: (w["center_y"], w["left"]))
        lines = []
        current_line = [all_words[0]]
        current_line_y = all_words[0]["center_y"]

        for word in all_words[1:]:
            if abs(word["center_y"] - current_line_y) <= line_height_tolerance:
                current_line.append(word)
            else:
                lines.append(current_line)
                current_line = [word]
                current_line_y = word["center_y"]
        lines.append(current_line)

        # Find line containing target_text
        target_lower = target_text.lower()
        target_word_lower = target_word.lower()

        for line_words in lines:
            line_words.sort(key=lambda w: w["left"])
            line_text = " ".join(w["text"] for w in line_words)

            if target_lower in line_text.lower():
                # Found the line - now find the specific word
                for word in line_words:
                    if word["text"].lower() == target_word_lower:
                        logger.debug(
                            f"Found word '{target_word}' in line '{line_text}' "
                            f"at ({word['center_x']}, {word['center_y']})"
                        )
                        return (word["center_x"], word["center_y"])

                # Word not found exactly - try partial match (word contains target)
                for word in line_words:
                    if target_word_lower in word["text"].lower():
                        logger.debug(
                            f"Found word '{word['text']}' (partial match for '{target_word}') "
                            f"in line '{line_text}' at ({word['center_x']}, {word['center_y']})"
                        )
                        return (word["center_x"], word["center_y"])

                # Word not found in line - fall back to line center
                line_left = min(w["left"] for w in line_words)
                line_right = max(w["right"] for w in line_words)
                line_center_x = (line_left + line_right) // 2
                line_center_y = int(sum(w["center_y"] for w in line_words) / len(line_words))
                logger.debug(
                    f"Word '{target_word}' not found in line '{line_text}', "
                    f"using line center ({line_center_x}, {line_center_y})"
                )
                return (line_center_x, line_center_y)

        logger.debug(f"No line found containing '{target_text}'")
        return None

    def _refine_match_to_word(
        self,
        screenshot: Image.Image,
        match: TextMatch,
        target_word: str,
    ) -> TextMatch:
        """
        Refine a line-level TextMatch to word-level precision.

        Given a TextMatch for a line, finds the specific target_word within
        that line and returns a new TextMatch with the word's center coordinates.

        Parameters
        ----------
        screenshot : Image.Image
            PIL Image of the screen to search.
        match : TextMatch
            The line-level match to refine.
        target_word : str
            Specific word to locate within the matched line.

        Returns
        -------
        TextMatch
            TextMatch with center_x/center_y pointing to the word if found,
            otherwise returns the original match unchanged.
        """
        # Use _find_word_in_line to get word-level position
        word_pos = self._find_word_in_line(
            screenshot=screenshot,
            target_text=match.text,
            target_word=target_word,
        )

        if word_pos:
            logger.debug(
                f"Refined fuzzy match to word '{target_word}' "
                f"at ({word_pos[0]}, {word_pos[1]})"
            )
            return TextMatch(
                text=match.text,
                center_x=word_pos[0],
                center_y=word_pos[1],
                confidence=match.confidence,
                word=target_word,
            )

        # Word not found, return original match
        logger.debug(
            f"Could not refine to word '{target_word}', using line center"
        )
        return match

    def find_text_location_fuzzy(
        self,
        screenshot: Image.Image,
        target_text: str,
        fuzzy_threshold: float = 0.8,
        fallback_x: Optional[int] = None,
        fallback_y: Optional[int] = None,
        target_word: Optional[str] = None,
    ) -> Optional[TextMatch]:
        """
        Find text using fuzzy matching, with optional proximity prioritization.

        Extracts all text from the screenshot using OCR, then uses rapidfuzz
        to find the best fuzzy match above the threshold. When multiple matches
        have similar scores, matches closer to the fallback coordinates are
        preferred.

        When target_word is provided, after finding the matching line, locates
        the specific word (or closest fuzzy match) within that line and returns
        its center coordinates for precise click targeting.

        This method is used during playback when exact OCR text matching fails,
        providing resilience against minor text changes (typos, dynamic content,
        slight UI modifications).

        Parameters
        ----------
        screenshot : Image.Image
            PIL Image of the screen to search.
        target_text : str
            Text to search for (fuzzy matched).
        fuzzy_threshold : float
            Minimum similarity ratio (0.0-1.0) for accepting a match.
            Default: 0.8 (80% similarity).
        fallback_x : Optional[int]
            X coordinate to prefer for proximity when scores are similar.
            If None, proximity is not considered.
        fallback_y : Optional[int]
            Y coordinate to prefer for proximity when scores are similar.
            If None, proximity is not considered.
        target_word : Optional[str]
            Specific word within the line to locate. If provided and found,
            returns the center of this word instead of the line center.

        Returns
        -------
        Optional[TextMatch]
            TextMatch with best fuzzy match if found above threshold, None otherwise.
            If target_word is provided and found, center_x/center_y point to the word.
        """
        all_lines = self._extract_all_lines(screenshot=screenshot)
        if not all_lines:
            logger.debug("No text found in screenshot for fuzzy matching")
            return None

        # Score each line using rapidfuzz token_set_ratio
        # (handles word order differences and partial matches well)
        scored_lines = []
        for line in all_lines:
            # token_set_ratio returns 0-100, normalize to 0.0-1.0
            score = fuzz.token_set_ratio(target_text.lower(), line.text.lower()) / 100.0
            if score >= fuzzy_threshold:
                scored_lines.append((line, score))

        if not scored_lines:
            logger.debug(
                f"No fuzzy matches found above threshold {fuzzy_threshold:.1%} "
                f"for '{target_text}'"
            )
            return None

        # Sort by score descending
        scored_lines.sort(key=lambda x: x[1], reverse=True)
        best_score = scored_lines[0][1]

        # If we have fallback coordinates and multiple good matches,
        # prefer matches closer to the fallback position
        # (within 5% of best score is considered "similar")
        if fallback_x is not None and fallback_y is not None:
            similar_matches = [
                (line, score) for line, score in scored_lines
                if score >= best_score - 0.05
            ]
            if len(similar_matches) > 1:
                # Sort by distance to fallback coordinates
                def distance_to_fallback(item):
                    line, _ = item
                    dx = line.center_x - fallback_x
                    dy = line.center_y - fallback_y
                    return (dx * dx + dy * dy) ** 0.5

                similar_matches.sort(key=distance_to_fallback)
                best_match, best_score = similar_matches[0]
                logger.debug(
                    f"Fuzzy match: selected '{best_match.text}' (score {best_score:.1%}) "
                    f"based on proximity to ({fallback_x}, {fallback_y})"
                )
                # If target_word provided, find word position within matched line
                if target_word:
                    return self._refine_match_to_word(
                        screenshot=screenshot,
                        match=best_match,
                        target_word=target_word,
                    )
                return best_match

        best_match, best_score = scored_lines[0]
        logger.debug(
            f"Fuzzy match: found '{best_match.text}' with score {best_score:.1%} "
            f"at ({best_match.center_x}, {best_match.center_y})"
        )
        # If target_word provided, find word position within matched line
        if target_word:
            return self._refine_match_to_word(
                screenshot=screenshot,
                match=best_match,
                target_word=target_word,
            )
        return best_match
