"""
OCR functionality using tesseract to find text locations on screen.
"""

import pytesseract
from PIL import Image
import pyautogui
import os
from typing import List, Tuple, Optional


class OCRHandler:
    """Handles OCR operations for finding text locations."""
    
    def __init__(self, tesseract_path: Optional[str] = None):
        """Initialize OCR handler with optional tesseract path."""
        if tesseract_path:
            if not os.path.exists(tesseract_path):
                raise FileNotFoundError(f"Tesseract not found at specified path: {tesseract_path}")
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
        
        # Test tesseract availability
        try:
            pytesseract.get_tesseract_version()
        except Exception as e:
            raise RuntimeError(f"Tesseract not available or not properly installed: {e}")
    
    def find_text_location(self, screenshot: Image.Image, target_text: str) -> Optional[Tuple[int, int]]:
        """
        Find the location of text in a screenshot.
        
        Args:
            screenshot: PIL Image of the screen
            target_text: Text to search for
            
        Returns:
            Tuple of (x, y) coordinates if found, None otherwise
        """
        try:
            # Get text data with bounding boxes
            data = pytesseract.image_to_data(screenshot, output_type=pytesseract.Output.DICT)
            
            # Find matching text
            for i, text in enumerate(data['text']):
                if target_text.lower() in text.lower() and data['conf'][i] > 30:
                    x = data['left'][i] + data['width'][i] // 2
                    y = data['top'][i] + data['height'][i] // 2
                    return (x, y)
            
            return None
        except Exception as e:
            print(f"OCR error: {e}")
            return None
    
    def find_closest_text(self, screenshot: Image.Image, click_x: int, click_y: int, 
                         search_radius: int = 100) -> Optional[str]:
        """
        Find the closest text to a click location.
        
        Args:
            screenshot: PIL Image of the screen
            click_x: X coordinate of click
            click_y: Y coordinate of click
            search_radius: Radius to search around click point
            
        Returns:
            Closest text string if found, None otherwise
        """
        try:
            data = pytesseract.image_to_data(screenshot, output_type=pytesseract.Output.DICT)
            
            closest_text = None
            min_distance = float('inf')
            
            for i, text in enumerate(data['text']):
                if text.strip() and data['conf'][i] > 30:
                    text_x = data['left'][i] + data['width'][i] // 2
                    text_y = data['top'][i] + data['height'][i] // 2
                    
                    distance = ((text_x - click_x) ** 2 + (text_y - click_y) ** 2) ** 0.5
                    
                    if distance <= search_radius and distance < min_distance:
                        min_distance = distance
                        closest_text = text.strip()
            
            return closest_text
        except Exception as e:
            print(f"OCR error: {e}")
            return None
