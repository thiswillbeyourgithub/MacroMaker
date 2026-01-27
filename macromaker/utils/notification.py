"""
Cross-platform notification handling using plyer.

This module provides desktop notifications for MacroMaker events like
recording start/stop and playback progress. It uses plyer for cross-platform
compatibility and falls back to logging if notifications fail.

Design decisions:
- Uses plyer for cross-platform notification support (Linux, macOS, Windows)
- Falls back to loguru logging if notification system is unavailable,
  ensuring the user still gets feedback
- Timeout is configurable to allow longer/shorter notification display
"""

from typing import Optional

from loguru import logger
from plyer import notification


class NotificationHandler:
    """
    Handles cross-platform desktop notifications.

    This class wraps plyer's notification system to provide user feedback
    during recording and playback operations. If the notification system
    fails, it falls back to logging.

    Attributes
    ----------
    app_name : str
        Application name shown in notifications.
    timeout : int
        Default notification display duration in seconds.
    """

    def __init__(
        self, app_name: str = "MacroMaker", timeout: int = 3
    ) -> None:
        """
        Initialize notification handler.

        Parameters
        ----------
        app_name : str
            Application name shown in notifications. Default: "MacroMaker".
        timeout : int
            Default notification display duration in seconds. Default: 3.
        """
        self.app_name = app_name
        self.timeout = timeout

    def show_notification(
        self, title: str, message: str, timeout: Optional[int] = None
    ) -> None:
        """
        Show a cross-platform notification.

        Attempts to display a desktop notification. If the notification
        system fails, falls back to logging the message.

        Parameters
        ----------
        title : str
            Notification title.
        message : str
            Notification message body.
        timeout : Optional[int]
            Display duration in seconds. If None, uses instance default.
        """
        if timeout is None:
            timeout = self.timeout

        try:
            notification.notify(
                title=title,
                message=message,
                app_name=self.app_name,
                timeout=timeout,
            )
        except Exception as e:
            # Fall back to logging if notifications fail
            logger.warning(f"Notification failed ({e}), logging instead")
            logger.info(f"[{self.app_name}] {title}: {message}")

    def notify_recording_start(self) -> None:
        """Notify that recording has started."""
        self.show_notification(
            title="MacroMaker Recording",
            message="Recording started. Move to corner or press ESC to stop.",
        )

    def notify_recording_stop(self) -> None:
        """Notify that recording has stopped."""
        self.show_notification(
            title="MacroMaker Recording",
            message="Recording stopped. Processing sequence...",
        )

    def notify_playback_start(self, filename: str) -> None:
        """
        Notify that playback has started.

        Parameters
        ----------
        filename : str
            Name of the sequence file being played.
        """
        self.show_notification(
            title="MacroMaker Playback",
            message=f"Starting playback of {filename}",
        )

    def notify_playback_step(
        self, step_num: int, total_steps: int, action: str
    ) -> None:
        """
        Notify about current playback step.

        Parameters
        ----------
        step_num : int
            Current step number (1-indexed).
        total_steps : int
            Total number of steps in sequence.
        action : str
            Description of the action being performed.
        """
        self.show_notification(
            title=f"Step {step_num}/{total_steps}",
            message=action,
            timeout=2,
        )

    def notify_playback_complete(self) -> None:
        """Notify that playback is complete."""
        self.show_notification(
            title="MacroMaker Playback",
            message="Sequence completed successfully!",
        )
