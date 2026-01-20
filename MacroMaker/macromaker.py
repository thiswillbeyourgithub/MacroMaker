"""
Core MacroMaker class for recording and playing back mouse automation sequences.
"""

import time
import pyautogui
from pynput import mouse, keyboard
from pynput.mouse import Button, Listener as MouseListener
from pynput.keyboard import Key, Listener as KeyboardListener
from PIL import Image
from typing import List, Dict, Any, Optional, Tuple
import threading
import os
from datetime import datetime

from .utils.notification import NotificationHandler
from .utils.ocr import OCRHandler
from .utils.io import SequenceIO


class MacroMaker:
    """Main class for recording and playing back mouse automation sequences."""
    
    def __init__(self, failsafe: bool = True, tesseract_path: Optional[str] = None):
        """
        Initialize MacroMaker.
        
        Args:
            failsafe: Enable corner detection failsafe
            tesseract_path: Path to tesseract installation
        """
        self.failsafe = failsafe
        self.recording = False
        self.clicks = []
        self.screenshots = []
        self.start_time = None
        
        try:
            self.screen_size = pyautogui.size()
        except Exception as e:
            raise RuntimeError(f"Failed to get screen size: {e}")
        
        # Initialize handlers with error handling
        try:
            self.notification_handler = NotificationHandler()
        except Exception as e:
            print(f"Warning: Notification system unavailable: {e}")
            self.notification_handler = None
        
        try:
            self.ocr_handler = OCRHandler(tesseract_path)
        except Exception as e:
            print(f"Warning: OCR system unavailable: {e}")
            self.ocr_handler = None
        
        try:
            self.sequence_io = SequenceIO()
        except Exception as e:
            raise RuntimeError(f"Failed to initialize sequence I/O: {e}")
        
        # Listeners
        self.mouse_listener = None
        self.keyboard_listener = None
        
        # Failsafe settings
        pyautogui.FAILSAFE = failsafe
        if failsafe:
            pyautogui.PAUSE = 0.1
    
    def _is_corner_position(self, x: int, y: int) -> bool:
        """Check if position is in a screen corner."""
        corner_threshold = 10
        width, height = self.screen_size
        
        return (
            (x <= corner_threshold and y <= corner_threshold) or  # Top-left
            (x >= width - corner_threshold and y <= corner_threshold) or  # Top-right
            (x <= corner_threshold and y >= height - corner_threshold) or  # Bottom-left
            (x >= width - corner_threshold and y >= height - corner_threshold)  # Bottom-right
        )
    
    def _on_click(self, x: int, y: int, button: Button, pressed: bool):
        """Handle mouse click events during recording."""
        if not self.recording or not pressed:
            return
        
        # Check failsafe corner detection
        if self.failsafe and self._is_corner_position(x, y):
            self._stop_recording()
            return
        
        # Record click with relative coordinates and timing
        current_time = time.time()
        relative_x = x / self.screen_size[0]
        relative_y = y / self.screen_size[1]
        
        click_data = {
            'timestamp': current_time - self.start_time,
            'button': button.name,
            'relative_x': relative_x,
            'relative_y': relative_y,
            'absolute_x': x,
            'absolute_y': y
        }
        
        self.clicks.append(click_data)
        
        # Take screenshot for OCR processing later
        screenshot = pyautogui.screenshot()
        self.screenshots.append((screenshot, len(self.clicks) - 1))
        
        print(f"Recorded click {len(self.clicks)} at ({x}, {y}) - relative ({relative_x:.3f}, {relative_y:.3f})")
    
    def _on_key_press(self, key):
        """Handle keyboard events during recording."""
        if not self.recording:
            return
        
        # Stop recording on ESC key
        if key == Key.esc:
            self._stop_recording()
    
    def _stop_recording(self):
        """Stop the recording process."""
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
        
        print(f"Recording stopped. Captured {len(self.clicks)} clicks.")
    
    def record(self, use_ocr: bool = False) -> str:
        """
        Start recording mouse clicks and timing.
        
        Args:
            use_ocr: Whether to use OCR for text detection
            
        Returns:
            Filename of saved sequence
        """
        self.recording = True
        self.clicks = []
        self.screenshots = []
        self.start_time = time.time()
        
        # Show notification
        if self.notification_handler:
            self.notification_handler.notify_recording_start()
        
        print(f"Screen size: {self.screen_size}")
        print("Recording started. Click anywhere to record. Move to corner or press ESC to stop.")
        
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
            if self.ocr_handler:
                print("Processing OCR data...")
                self._process_ocr_data()
            else:
                print("Warning: OCR requested but OCR handler unavailable")
        
        # Save sequence
        filename = self._save_sequence()
        print(f"Sequence saved to: {filename}")
        
        return filename
    
    def _process_ocr_data(self):
        """Process screenshots with OCR to find text near clicks."""
        if not self.ocr_handler:
            print("Warning: OCR handler not available")
            return
            
        for screenshot, click_index in self.screenshots:
            try:
                click = self.clicks[click_index]
                
                # Find closest text to click location
                closest_text = self.ocr_handler.find_closest_text(
                    screenshot, 
                    click['absolute_x'], 
                    click['absolute_y']
                )
                
                if closest_text:
                    click['ocr_text'] = closest_text
                    print(f"Click {click_index + 1}: Found text '{closest_text}' near click")
            except Exception as e:
                print(f"Warning: OCR processing failed for click {click_index + 1}: {e}")
    
    def _save_sequence(self) -> str:
        """Save recorded sequence to YAML file."""
        from . import __version__
        VERSION = __version__
        
        # Generate filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"sequence_{timestamp}.yaml"
        
        # Create sequence data
        sequence_data = self.sequence_io.create_sequence_data(
            version=VERSION,
            screen_size=self.screen_size,
            clicks=self.clicks
        )
        
        # Save to file
        self.sequence_io.save_sequence(filename, sequence_data)
        
        return filename
    
    def run(self, filename: str, variables: Optional[Dict[str, str]] = None):
        """
        Run a sequence from a YAML file.
        
        Args:
            filename: Path to sequence file
            variables: Runtime variables for substitution
        """
        try:
            # Load sequence
            sequence_data = self.sequence_io.load_sequence(filename)
        except Exception as e:
            raise RuntimeError(f"Failed to load sequence file '{filename}': {e}")
        
        # Validate sequence structure
        if 'sequence' not in sequence_data or 'metadata' not in sequence_data:
            raise ValueError(f"Invalid sequence file format in '{filename}': missing required sections")
        
        # Substitute variables if provided
        if variables:
            try:
                sequence_data = self.sequence_io.substitute_variables(sequence_data, variables)
            except Exception as e:
                raise RuntimeError(f"Failed to substitute variables: {e}")
        
        # Get sequence info
        clicks = sequence_data['sequence']
        metadata = sequence_data['metadata']
        
        if not clicks:
            raise ValueError(f"No clicks found in sequence file '{filename}'")
        
        print(f"Running sequence: {filename}")
        print(f"Version: {metadata.get('version', 'unknown')}")
        print(f"Created: {metadata.get('created', 'unknown')}")
        print(f"Steps: {len(clicks)}")
        
        if self.notification_handler:
            self.notification_handler.notify_playback_start(filename)
        
        # Execute sequence
        last_timestamp = 0
        
        for i, click in enumerate(clicks):
            # Calculate wait time
            wait_time = click['timestamp'] - last_timestamp
            last_timestamp = click['timestamp']
            
            if wait_time > 0:
                print(f"Waiting {wait_time:.2f}s...")
                time.sleep(wait_time)
            
            # Calculate absolute coordinates
            abs_x = int(click['relative_x'] * self.screen_size[0])
            abs_y = int(click['relative_y'] * self.screen_size[1])
            
            # Prepare action description
            action_desc = f"Click at ({abs_x}, {abs_y})"
            if 'ocr_text' in click:
                action_desc += f" near '{click['ocr_text']}'"
            
            # Show step notification
            if self.notification_handler:
                self.notification_handler.notify_playback_step(
                    i + 1, len(clicks), action_desc
                )
            
            # Perform click
            button_map = {'left': Button.left, 'right': Button.right, 'middle': Button.middle}
            button = button_map.get(click['button'], Button.left)
            
            print(f"Step {i + 1}/{len(clicks)}: {action_desc}")
            
            # Check failsafe
            if self.failsafe and self._is_corner_position(abs_x, abs_y):
                print("Failsafe triggered - stopping playback")
                return
            
            try:
                pyautogui.click(abs_x, abs_y, button=button.name)
            except Exception as e:
                print(f"Warning: Failed to perform click at ({abs_x}, {abs_y}): {e}")
                continue
        
        if self.notification_handler:
            self.notification_handler.notify_playback_complete()
        print("Sequence completed successfully!")
