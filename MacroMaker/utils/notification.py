"""
Cross-platform notification handling using plyer.
"""

from plyer import notification
from typing import Optional


class NotificationHandler:
    """Handles cross-platform notifications."""
    
    def __init__(self, app_name: str = "MacroMaker"):
        """Initialize notification handler."""
        self.app_name = app_name
    
    def show_notification(self, title: str, message: str, timeout: int = 3):
        """
        Show a cross-platform notification.
        
        Args:
            title: Notification title
            message: Notification message
            timeout: Timeout in seconds
        """
        try:
            notification.notify(
                title=title,
                message=message,
                app_name=self.app_name,
                timeout=timeout
            )
        except Exception as e:
            # Fallback to console output if notifications fail
            print(f"[{self.app_name}] {title}: {message}")
    
    def notify_recording_start(self):
        """Notify that recording has started."""
        self.show_notification(
            "MacroMaker Recording",
            "Recording started. Move to corner or press ESC to stop."
        )
    
    def notify_recording_stop(self):
        """Notify that recording has stopped."""
        self.show_notification(
            "MacroMaker Recording",
            "Recording stopped. Processing sequence..."
        )
    
    def notify_playback_start(self, filename: str):
        """Notify that playback has started."""
        self.show_notification(
            "MacroMaker Playback",
            f"Starting playback of {filename}"
        )
    
    def notify_playback_step(self, step_num: int, total_steps: int, action: str):
        """Notify about current playback step."""
        self.show_notification(
            f"Step {step_num}/{total_steps}",
            action,
            timeout=2
        )
    
    def notify_playback_complete(self):
        """Notify that playback is complete."""
        self.show_notification(
            "MacroMaker Playback",
            "Sequence completed successfully!"
        )
