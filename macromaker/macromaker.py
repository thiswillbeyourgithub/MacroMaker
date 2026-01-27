"""
Core MacroMaker class for recording and playing back mouse automation sequences.

This module contains the main MacroMaker class which orchestrates mouse event
recording and playback. It uses relative coordinates (0.0-1.0) to support
multi-monitor setups and different screen resolutions.

Design decisions:
- Relative coordinates allow sequences to be portable across different screens
- Screenshots are captured during recording but OCR is deferred to avoid
  interrupting the user's workflow
- Failsafe corner detection provides an escape hatch during recording/playback
"""

import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import pyautogui
from loguru import logger
from PIL import Image
from pynput.keyboard import Key
from pynput.keyboard import Listener as KeyboardListener
from pynput.mouse import Button
from pynput.mouse import Listener as MouseListener

from .config import Config, DEFAULT_CONFIG
from .utils.io import SequenceIO
from .utils.notification import NotificationHandler
from .utils.ocr import OCRHandler


class MacroMaker:
    """
    Main class for recording and playing back mouse automation sequences.

    This class handles the full lifecycle of mouse automation: capturing clicks
    with timing information, optionally processing OCR data, saving to YAML,
    and replaying sequences with proper timing and coordinate translation.

    Attributes
    ----------
    config : Config
        Configuration object with all tunable parameters.
    recording : bool
        Whether recording is currently active.
    clicks : List[Dict[str, Any]]
        List of recorded click events with coordinates and timing.
    screenshots : List[Tuple[Image.Image, int]]
        Screenshots captured during recording, paired with click indices.
    screen_size : Tuple[int, int]
        Current screen dimensions (width, height).
    """

    def __init__(
        self,
        config: Optional[Config] = None,
        failsafe: Optional[bool] = None,
        tesseract_path: Optional[str] = None,
    ) -> None:
        """
        Initialize MacroMaker.

        Parameters
        ----------
        config : Optional[Config]
            Configuration object. If None, uses DEFAULT_CONFIG as base.
        failsafe : Optional[bool]
            Override for failsafe setting. Deprecated: use config instead.
        tesseract_path : Optional[str]
            Override for tesseract path. Deprecated: use config instead.
        """
        # Build config from provided config or defaults, with legacy overrides
        if config is not None:
            self.config = config
        else:
            self.config = Config(
                failsafe=failsafe if failsafe is not None else DEFAULT_CONFIG.failsafe,
                tesseract_path=tesseract_path or DEFAULT_CONFIG.tesseract_path,
                corner_threshold=DEFAULT_CONFIG.corner_threshold,
                pause_delay=DEFAULT_CONFIG.pause_delay,
                ocr_confidence=DEFAULT_CONFIG.ocr_confidence,
                ocr_search_radius=DEFAULT_CONFIG.ocr_search_radius,
                notification_timeout=DEFAULT_CONFIG.notification_timeout,
            )

        self.recording = False
        self.clicks: List[Dict[str, Any]] = []
        self.screenshots: List[tuple] = []
        self.start_time: Optional[float] = None

        # Get screen size
        try:
            self.screen_size = pyautogui.size()
            logger.debug(f"Screen size detected: {self.screen_size}")
        except Exception as e:
            logger.error(f"Failed to get screen size: {e}")
            raise RuntimeError(f"Failed to get screen size: {e}")

        # Initialize handlers with graceful degradation
        self._init_notification_handler()
        self._init_ocr_handler()
        self._init_sequence_io()

        # Listeners (initialized when recording starts)
        self.mouse_listener: Optional[MouseListener] = None
        self.keyboard_listener: Optional[KeyboardListener] = None

        # Configure pyautogui failsafe
        pyautogui.FAILSAFE = self.config.failsafe
        if self.config.failsafe:
            pyautogui.PAUSE = self.config.pause_delay

    def _init_notification_handler(self) -> None:
        """Initialize notification handler with graceful degradation."""
        try:
            self.notification_handler = NotificationHandler(
                timeout=self.config.notification_timeout
            )
            logger.debug("Notification handler initialized")
        except Exception as e:
            logger.warning(f"Notification system unavailable: {e}")
            self.notification_handler = None

    def _init_ocr_handler(self) -> None:
        """Initialize OCR handler with graceful degradation."""
        try:
            self.ocr_handler = OCRHandler(
                tesseract_path=self.config.tesseract_path,
                confidence_threshold=self.config.ocr_confidence,
                search_radius=self.config.ocr_search_radius,
            )
            logger.debug("OCR handler initialized")
        except Exception as e:
            logger.warning(f"OCR system unavailable: {e}")
            self.ocr_handler = None

    def _init_sequence_io(self) -> None:
        """Initialize sequence I/O handler."""
        try:
            self.sequence_io = SequenceIO()
            logger.debug("Sequence I/O initialized")
        except Exception as e:
            logger.error(f"Failed to initialize sequence I/O: {e}")
            raise RuntimeError(f"Failed to initialize sequence I/O: {e}")

    def _is_corner_position(self, x: int, y: int) -> bool:
        """
        Check if position is in a screen corner.

        Parameters
        ----------
        x : int
            X coordinate in pixels.
        y : int
            Y coordinate in pixels.

        Returns
        -------
        bool
            True if position is within corner_threshold of any screen corner.
        """
        threshold = self.config.corner_threshold
        width, height = self.screen_size

        return (
            (x <= threshold and y <= threshold)  # Top-left
            or (x >= width - threshold and y <= threshold)  # Top-right
            or (x <= threshold and y >= height - threshold)  # Bottom-left
            or (x >= width - threshold and y >= height - threshold)  # Bottom-right
        )

    def _on_click(self, x: int, y: int, button: Button, pressed: bool) -> None:
        """
        Handle mouse click events during recording.

        Parameters
        ----------
        x : int
            X coordinate of click.
        y : int
            Y coordinate of click.
        button : Button
            Mouse button that was clicked.
        pressed : bool
            True if button was pressed, False if released.
        """
        if not self.recording or not pressed:
            return

        # Check failsafe corner detection
        if self.config.failsafe and self._is_corner_position(x, y):
            logger.info("Corner detected, stopping recording")
            self._stop_recording()
            return

        # Record click with relative coordinates and timing
        current_time = time.time()
        relative_x = x / self.screen_size[0]
        relative_y = y / self.screen_size[1]

        click_data = {
            "timestamp": current_time - self.start_time,
            "button": button.name,
            "relative_x": relative_x,
            "relative_y": relative_y,
            "absolute_x": x,
            "absolute_y": y,
        }

        self.clicks.append(click_data)

        # Capture screenshot for later OCR processing
        screenshot = pyautogui.screenshot()
        self.screenshots.append((screenshot, len(self.clicks) - 1))

        logger.info(
            f"Recorded click {len(self.clicks)} at ({x}, {y}) - "
            f"relative ({relative_x:.3f}, {relative_y:.3f})"
        )

    def _on_key_press(self, key) -> None:
        """
        Handle keyboard events during recording.

        Parameters
        ----------
        key
            The key that was pressed.
        """
        if not self.recording:
            return

        # Stop recording on ESC key
        if key == Key.esc:
            logger.info("ESC pressed, stopping recording")
            self._stop_recording()

    def _stop_recording(self) -> None:
        """Stop the recording process and clean up listeners."""
        if not self.recording:
            return

        self.recording = False
        if self.notification_handler:
            self.notification_handler.notify_recording_stop()

        # Stop listeners
        if self.mouse_listener:
            self.mouse_listener.stop()
        if self.keyboard_listener:
            self.keyboard_listener.stop()

        logger.info(f"Recording stopped. Captured {len(self.clicks)} clicks.")

    def record(self, use_ocr: bool = False) -> str:
        """
        Start recording mouse clicks and timing.

        Captures mouse clicks with their coordinates (both absolute and relative),
        timing information, and optionally performs OCR to identify nearby text.
        Recording stops when the user presses ESC or moves to a screen corner
        (if failsafe is enabled).

        Parameters
        ----------
        use_ocr : bool
            Whether to use OCR for text detection near clicks. Default: False.

        Returns
        -------
        str
            Filename of the saved sequence YAML file.
        """
        self.recording = True
        self.clicks = []
        self.screenshots = []
        self.start_time = time.time()

        # Show notification
        if self.notification_handler:
            self.notification_handler.notify_recording_start()

        logger.info(f"Screen size: {self.screen_size}")
        logger.info(
            "Recording started. Click anywhere to record. "
            "Move to corner or press ESC to stop."
        )

        # Start listeners
        self.mouse_listener = MouseListener(on_click=self._on_click)
        self.keyboard_listener = KeyboardListener(on_press=self._on_key_press)

        self.mouse_listener.start()
        self.keyboard_listener.start()

        # Wait for recording to finish
        try:
            while self.recording:
                time.sleep(0.1)
        except KeyboardInterrupt:
            self._stop_recording()

        # Process OCR if requested
        if use_ocr and self.screenshots:
            if not self.ocr_handler:
                raise RuntimeError(
                    "OCR requested with --ocr flag but OCR handler unavailable. "
                    "Ensure tesseract is installed and accessible."
                )
            logger.info("Processing OCR data...")
            self._process_ocr_data()

        # Save sequence
        filename = self._save_sequence()
        logger.info(f"Sequence saved to: {filename}")

        return filename

    def _process_ocr_data(self) -> None:
        """
        Process screenshots with OCR to find text near clicks.

        For each click, finds the closest text line and stores:
        - ocr_text: the detected text string
        - text_center_x, text_center_y: center of the text bounding box
        - offset_from_text: [dx, dy] offset from text center to actual click position

        These fields enable OCR-based click targeting during playback. The offset
        allows clicking at precise positions relative to the detected text.

        Raises
        ------
        RuntimeError
            If OCR handler is not available or OCR processing fails.
        """
        if not self.ocr_handler:
            raise RuntimeError("OCR handler not available")

        for screenshot, click_index in self.screenshots:
            click = self.clicks[click_index]
            click_x = click["absolute_x"]
            click_y = click["absolute_y"]

            # Find closest text to click location - let exceptions propagate
            # Returns TextMatch with text and bounding box center coordinates
            text_match = self.ocr_handler.find_closest_text(
                screenshot=screenshot,
                click_x=click_x,
                click_y=click_y,
            )

            if text_match:
                # Store text and its bounding box center
                click["ocr_text"] = text_match.text
                click["text_center_x"] = text_match.center_x
                click["text_center_y"] = text_match.center_y

                # Compute offset from text center to actual click position
                # This allows reproducing the exact click position relative to text
                offset_x = click_x - text_match.center_x
                offset_y = click_y - text_match.center_y
                click["offset_from_text"] = [offset_x, offset_y]

                logger.debug(
                    f"Click {click_index + 1}: Found text '{text_match.text}' "
                    f"at ({text_match.center_x}, {text_match.center_y}), "
                    f"offset [{offset_x}, {offset_y}]"
                )
            else:
                logger.warning(
                    f"Click {click_index + 1}: No text found near click at "
                    f"({click_x}, {click_y})"
                )

    def _save_sequence(self) -> str:
        """
        Save recorded sequence to YAML file.

        Returns
        -------
        str
            Filename of the saved sequence.
        """
        from . import __version__

        # Generate filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"sequence_{timestamp}.yaml"

        # Create sequence data
        sequence_data = self.sequence_io.create_sequence_data(
            version=__version__,
            screen_size=self.screen_size,
            clicks=self.clicks,
        )

        # Save to file
        self.sequence_io.save_sequence(filename=filename, sequence_data=sequence_data)

        return filename

    def run(
        self, filename: str, variables: Optional[Dict[str, str]] = None
    ) -> None:
        """
        Run a sequence from a YAML file.

        Loads a previously recorded sequence and replays it with proper timing.
        Coordinates are translated from relative to absolute based on the
        current screen size, allowing sequences to work across different
        screen configurations.

        Parameters
        ----------
        filename : str
            Path to sequence YAML file.
        variables : Optional[Dict[str, str]]
            Runtime variables for $$VARNAME substitution.

        Raises
        ------
        RuntimeError
            If the sequence file cannot be loaded.
        ValueError
            If the sequence file has invalid format or no clicks.
        """
        try:
            sequence_data = self.sequence_io.load_sequence(filename=filename)
        except Exception as e:
            logger.error(f"Failed to load sequence file '{filename}': {e}")
            raise RuntimeError(f"Failed to load sequence file '{filename}': {e}")

        # Validate sequence structure
        if "sequence" not in sequence_data or "metadata" not in sequence_data:
            raise ValueError(
                f"Invalid sequence file format in '{filename}': missing required sections"
            )

        # Substitute variables if provided
        if variables:
            try:
                sequence_data = self.sequence_io.substitute_variables(
                    sequence_data=sequence_data, variables=variables
                )
            except Exception as e:
                logger.error(f"Failed to substitute variables: {e}")
                raise RuntimeError(f"Failed to substitute variables: {e}")

        # Get sequence info
        clicks = sequence_data["sequence"]
        metadata = sequence_data["metadata"]

        if not clicks:
            raise ValueError(f"No clicks found in sequence file '{filename}'")

        logger.info(f"Running sequence: {filename}")
        logger.info(f"Version: {metadata.get('version', 'unknown')}")
        logger.info(f"Created: {metadata.get('created', 'unknown')}")
        logger.info(f"Steps: {len(clicks)}")

        if self.notification_handler:
            self.notification_handler.notify_playback_start(filename=filename)

        # Execute sequence
        last_timestamp = 0

        for i, click in enumerate(clicks):
            # Calculate wait time
            wait_time = click["timestamp"] - last_timestamp
            last_timestamp = click["timestamp"]

            if wait_time > 0:
                logger.debug(f"Waiting {wait_time:.2f}s...")
                time.sleep(wait_time)

            # Calculate absolute coordinates from relative
            abs_x = int(click["relative_x"] * self.screen_size[0])
            abs_y = int(click["relative_y"] * self.screen_size[1])

            # Prepare action description
            action_desc = f"Click at ({abs_x}, {abs_y})"
            if "ocr_text" in click:
                action_desc += f" near '{click['ocr_text']}'"

            # Show step notification
            if self.notification_handler:
                self.notification_handler.notify_playback_step(
                    step_num=i + 1, total_steps=len(clicks), action=action_desc
                )

            # Map button name to Button enum
            button_map = {
                "left": Button.left,
                "right": Button.right,
                "middle": Button.middle,
            }
            button = button_map.get(click["button"], Button.left)

            logger.info(f"Step {i + 1}/{len(clicks)}: {action_desc}")

            # Check failsafe before clicking
            if self.config.failsafe and self._is_corner_position(abs_x, abs_y):
                logger.warning("Failsafe triggered - stopping playback")
                return

            try:
                pyautogui.click(x=abs_x, y=abs_y, button=button.name)
            except Exception as e:
                logger.warning(f"Failed to perform click at ({abs_x}, {abs_y}): {e}")
                continue

        if self.notification_handler:
            self.notification_handler.notify_playback_complete()
        logger.info("Sequence completed successfully!")
