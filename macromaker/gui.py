"""
GUI module for MacroMaker.

This module provides a cross-platform graphical interface for recording and
playing back mouse automation sequences. It uses tkinter for portability and
easy packaging with tools like PyInstaller.

Key components:
- MainWindow: The main application window with controls and log display
- TextWidgetLogSink: Custom loguru sink that redirects logs to the GUI

Design decisions:
- tkinter was chosen because it's bundled with Python and works on all platforms
- Macros are stored in ~/.macromaker/macros (robust, works on corporate systems)
- Recording/playback runs in separate threads to keep the GUI responsive
- The log text widget is read-only but selectable for copying
- Playback runs in non-interactive mode to avoid blocking the GUI
"""

import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
from datetime import datetime
from typing import Optional

from loguru import logger

from . import __version__
from .config import Config
from .macromaker import MacroMaker
from .settings import (
    find_tesseract,
    get_macros_directory,
    open_data_directory,
    set_tesseract_path,
    validate_tesseract_at_path,
)


class TextWidgetLogSink:
    """
    Custom loguru sink that writes log messages to a tkinter Text widget.

    This allows log output to appear in the GUI with the same format as the CLI.
    The sink is thread-safe and schedules GUI updates on the main thread.

    Attributes
    ----------
    text_widget : scrolledtext.ScrolledText
        The text widget to write logs to.
    """

    def __init__(self, text_widget: scrolledtext.ScrolledText) -> None:
        """
        Initialize the log sink.

        Parameters
        ----------
        text_widget : scrolledtext.ScrolledText
            The text widget to write logs to.
        """
        self.text_widget = text_widget

    def write(self, message: str) -> None:
        """
        Write a log message to the text widget.

        This method is called by loguru for each log message. It schedules
        the actual GUI update on the main thread to avoid threading issues.

        Parameters
        ----------
        message : str
            The formatted log message from loguru.
        """
        # Schedule GUI update on main thread
        self.text_widget.after(0, self._append_message, message)

    def _append_message(self, message: str) -> None:
        """
        Append a message to the text widget (must be called on main thread).

        Parameters
        ----------
        message : str
            The message to append.
        """
        # Enable editing temporarily to insert text
        self.text_widget.config(state=tk.NORMAL)
        self.text_widget.insert(tk.END, message)
        self.text_widget.see(tk.END)  # Auto-scroll to bottom
        # Make read-only again (but still selectable)
        self.text_widget.config(state=tk.DISABLED)


class MainWindow:
    """
    Main application window for MacroMaker GUI.

    Provides controls for recording and playing back macros, with a log display
    showing operation progress. Recorded macros are saved to the platformdirs
    user data directory.

    Attributes
    ----------
    root : tk.Tk
        The root tkinter window.
    macro_name_var : tk.StringVar
        Variable bound to the macro name entry field.
    status_var : tk.StringVar
        Variable bound to the status bar label.
    log_text : scrolledtext.ScrolledText
        Text widget displaying log output.
    is_recording : bool
        Whether recording is currently in progress.
    is_running : bool
        Whether playback is currently in progress.
    """

    def __init__(self) -> None:
        """Initialize the main window and set up the GUI."""
        self.root = tk.Tk()
        self.root.title(f"MacroMaker v{__version__}")
        self.root.resizable(True, True)
        self.root.minsize(width=500, height=400)

        # State tracking
        self.is_recording = False
        self.is_running = False
        self._log_sink_id: Optional[int] = None

        # Create GUI components
        self._create_widgets()
        self._setup_logging()

        # Handle window close
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _create_widgets(self) -> None:
        """Create and layout all GUI widgets."""
        # Main frame with padding
        main_frame = tk.Frame(master=self.root, padx=10, pady=10)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # --- Top section: Macro name input ---
        name_frame = tk.Frame(master=main_frame)
        name_frame.pack(fill=tk.X, pady=(0, 10))

        tk.Label(master=name_frame, text="Macro Name:").pack(side=tk.LEFT)

        self.macro_name_var = tk.StringVar(value="my_macro")
        name_entry = tk.Entry(
            master=name_frame,
            textvariable=self.macro_name_var,
            width=30,
        )
        name_entry.pack(side=tk.LEFT, padx=(5, 0))

        tk.Label(master=name_frame, text=".yaml").pack(side=tk.LEFT)

        # --- Button section ---
        button_frame = tk.Frame(master=main_frame)
        button_frame.pack(fill=tk.X, pady=(0, 10))

        self.record_button = tk.Button(
            master=button_frame,
            text="Record",
            command=self._on_record,
            width=12,
        )
        self.record_button.pack(side=tk.LEFT, padx=(0, 10))

        self.run_button = tk.Button(
            master=button_frame,
            text="Run...",
            command=self._on_run,
            width=12,
        )
        self.run_button.pack(side=tk.LEFT, padx=(0, 10))

        # OCR checkbox for recording
        # When checked, validates tesseract is available and prompts for path if not
        self.ocr_var = tk.BooleanVar(value=False)
        self.ocr_check = tk.Checkbutton(
            master=button_frame,
            text="Use OCR",
            variable=self.ocr_var,
            command=self._on_ocr_toggle,
        )
        self.ocr_check.pack(side=tk.LEFT)

        # Spacer to push Open Folder button to the right
        spacer = tk.Frame(master=button_frame)
        spacer.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Button to open the macros/data folder in system file manager
        self.open_folder_button = tk.Button(
            master=button_frame,
            text="Open Folder",
            command=self._on_open_folder,
            width=12,
        )
        self.open_folder_button.pack(side=tk.RIGHT)

        # Tesseract path (set if user selects custom path via file picker)
        self._tesseract_path: Optional[str] = None

        # --- Log section ---
        log_frame = tk.LabelFrame(master=main_frame, text="Logs", padx=5, pady=5)
        log_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        # ScrolledText is a Text widget with a built-in scrollbar
        # state=DISABLED makes it read-only but still selectable/copyable
        self.log_text = scrolledtext.ScrolledText(
            master=log_frame,
            wrap=tk.WORD,
            state=tk.DISABLED,
            font=("Courier", 9),
            height=15,
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

        # --- Status bar ---
        self.status_var = tk.StringVar(value="Ready")
        status_bar = tk.Label(
            master=main_frame,
            textvariable=self.status_var,
            anchor=tk.W,
            relief=tk.SUNKEN,
            padx=5,
        )
        status_bar.pack(fill=tk.X)

    def _setup_logging(self) -> None:
        """Configure loguru to write to the GUI text widget."""
        # Remove default handler
        logger.remove()

        # Add handler for GUI text widget
        sink = TextWidgetLogSink(text_widget=self.log_text)
        self._log_sink_id = logger.add(
            sink=sink.write,
            level="INFO",
            format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
            colorize=False,  # No ANSI codes in GUI
        )

        # Also log to stderr for debugging
        logger.add(
            sys.stderr,
            level="DEBUG",
            format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
        )

    def _set_status(self, status: str) -> None:
        """
        Update the status bar text.

        Parameters
        ----------
        status : str
            The new status text.
        """
        self.status_var.set(status)

    def _set_buttons_enabled(self, enabled: bool) -> None:
        """
        Enable or disable the Record and Run buttons.

        Parameters
        ----------
        enabled : bool
            Whether buttons should be enabled.
        """
        state = tk.NORMAL if enabled else tk.DISABLED
        self.record_button.config(state=state)
        self.run_button.config(state=state)

    def _on_open_folder(self) -> None:
        """Open the MacroMaker data folder in the system file manager."""
        if open_data_directory():
            logger.info(f"Opened folder: {get_macros_directory().parent}")
        else:
            # If automatic open failed, show the path in a dialog
            folder_path = get_macros_directory().parent
            messagebox.showinfo(
                title="Data Folder",
                message=f"MacroMaker data folder:\n\n{folder_path}",
            )

    def _on_ocr_toggle(self) -> None:
        """
        Handle OCR checkbox toggle - validate tesseract availability.

        When the user enables OCR, checks if tesseract is available.
        If not found, opens a file picker to select the tesseract executable
        and saves the path to settings for future use.
        """
        if not self.ocr_var.get():
            # OCR being disabled, nothing to check
            return

        # Try to find tesseract
        tesseract_path = find_tesseract()

        if tesseract_path:
            self._tesseract_path = tesseract_path
            logger.info(f"Tesseract found: {tesseract_path}")
            return

        # Tesseract not found - prompt user to select it
        logger.warning("Tesseract not found in system PATH or common locations")

        result = messagebox.askyesno(
            title="Tesseract Not Found",
            message=(
                "Tesseract OCR is required for OCR functionality but was not found.\n\n"
                "Would you like to select the tesseract executable manually?"
            ),
        )

        if not result:
            # User declined - uncheck OCR
            self.ocr_var.set(False)
            return

        # Open file picker for tesseract executable
        filepath = filedialog.askopenfilename(
            title="Select Tesseract Executable",
            filetypes=[
                ("Executable", "tesseract*"),
                ("All files", "*.*"),
            ],
        )

        if not filepath:
            # User cancelled file picker - uncheck OCR
            self.ocr_var.set(False)
            return

        # Validate the selected path
        if validate_tesseract_at_path(filepath):
            # Save to settings for future use
            set_tesseract_path(filepath)
            self._tesseract_path = filepath
            logger.info(f"Tesseract configured: {filepath}")
            messagebox.showinfo(
                title="Tesseract Configured",
                message=f"Tesseract path saved:\n{filepath}\n\nThis will be used for future OCR operations.",
            )
        else:
            # Invalid selection - uncheck OCR
            messagebox.showerror(
                title="Invalid Tesseract",
                message=(
                    f"The selected file is not a valid tesseract executable:\n{filepath}"
                ),
            )
            self.ocr_var.set(False)

    def _on_record(self) -> None:
        """Handle Record button click - start recording in a background thread."""
        if self.is_recording:
            return

        # Validate macro name
        macro_name = self.macro_name_var.get().strip()
        if not macro_name:
            messagebox.showwarning(
                title="Invalid Name",
                message="Please enter a macro name.",
            )
            return

        # Sanitize filename (remove path separators and other problematic chars)
        safe_name = "".join(
            c for c in macro_name if c.isalnum() or c in ("_", "-", ".")
        )
        if not safe_name:
            messagebox.showwarning(
                title="Invalid Name",
                message="Macro name contains no valid characters.",
            )
            return

        self.is_recording = True
        self._set_buttons_enabled(enabled=False)
        self._set_status("Recording... (Press ESC or move to corner to stop)")

        # Start recording in background thread
        use_ocr = self.ocr_var.get()
        thread = threading.Thread(
            target=self._record_thread,
            args=(safe_name, use_ocr),
            daemon=True,
        )
        thread.start()

    def _record_thread(self, macro_name: str, use_ocr: bool) -> None:
        """
        Recording thread - runs the MacroMaker recording in the background.

        Parameters
        ----------
        macro_name : str
            The name for the recorded macro file.
        use_ocr : bool
            Whether to enable OCR text detection.
        """
        try:
            # Use tesseract path if one was configured during OCR checkbox validation
            config = Config(tesseract_path=self._tesseract_path)
            maker = MacroMaker(config=config)

            # Temporarily override the save filename
            original_save = maker._save_sequence

            def custom_save() -> str:
                """Save sequence to platformdirs location with custom name."""
                from . import __version__

                # Generate filename with timestamp for uniqueness
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filename = f"{macro_name}_{timestamp}.yaml"

                # Save to platformdirs location
                macros_dir = get_macros_directory()
                filepath = macros_dir / filename

                # Create sequence data
                sequence_data = maker.sequence_io.create_sequence_data(
                    version=__version__,
                    screen_size=maker.screen_size,
                    clicks=maker.clicks,
                )

                # Save to file
                maker.sequence_io.save_sequence(
                    filename=str(filepath),
                    sequence_data=sequence_data,
                )

                return str(filepath)

            maker._save_sequence = custom_save

            logger.info("Starting recording...")
            filepath = maker.record(use_ocr=use_ocr)
            logger.info(f"Recording saved to: {filepath}")

            # Update GUI on main thread
            self.root.after(0, self._on_record_complete, filepath)

        except Exception as e:
            logger.error(f"Recording failed: {e}")
            self.root.after(0, self._on_record_error, str(e))

    def _on_record_complete(self, filepath: str) -> None:
        """
        Called on main thread when recording completes successfully.

        Parameters
        ----------
        filepath : str
            Path to the saved recording file.
        """
        self.is_recording = False
        self._set_buttons_enabled(enabled=True)
        self._set_status(f"Recording saved: {filepath}")

    def _on_record_error(self, error: str) -> None:
        """
        Called on main thread when recording fails.

        Parameters
        ----------
        error : str
            Error message.
        """
        self.is_recording = False
        self._set_buttons_enabled(enabled=True)
        self._set_status(f"Recording failed: {error}")
        messagebox.showerror(title="Recording Error", message=error)

    def _on_run(self) -> None:
        """Handle Run button click - open file picker and start playback."""
        if self.is_running:
            return

        # Open file picker, starting in the macros directory
        macros_dir = get_macros_directory()
        filepath = filedialog.askopenfilename(
            title="Select Macro File",
            initialdir=str(macros_dir),
            filetypes=[
                ("YAML files", "*.yaml"),
                ("YAML files", "*.yml"),
                ("All files", "*.*"),
            ],
        )

        if not filepath:
            return  # User cancelled

        self.is_running = True
        self._set_buttons_enabled(enabled=False)
        self._set_status(f"Running: {os.path.basename(filepath)}")

        # Start playback in background thread
        thread = threading.Thread(
            target=self._run_thread,
            args=(filepath,),
            daemon=True,
        )
        thread.start()

    def _run_thread(self, filepath: str) -> None:
        """
        Playback thread - runs the macro in the background.

        Parameters
        ----------
        filepath : str
            Path to the macro file to run.
        """
        try:
            config = Config()  # Use defaults
            maker = MacroMaker(config=config)

            logger.info(f"Running macro: {filepath}")
            # interactive=False prevents blocking input() prompts in GUI
            maker.run(filename=filepath, interactive=False)

            # Update GUI on main thread
            self.root.after(0, self._on_run_complete)

        except Exception as e:
            logger.error(f"Playback failed: {e}")
            self.root.after(0, self._on_run_error, str(e))

    def _on_run_complete(self) -> None:
        """Called on main thread when playback completes successfully."""
        self.is_running = False
        self._set_buttons_enabled(enabled=True)
        self._set_status("Playback completed")

    def _on_run_error(self, error: str) -> None:
        """
        Called on main thread when playback fails.

        Parameters
        ----------
        error : str
            Error message.
        """
        self.is_running = False
        self._set_buttons_enabled(enabled=True)
        self._set_status(f"Playback failed: {error}")
        messagebox.showerror(title="Playback Error", message=error)

    def _on_close(self) -> None:
        """Handle window close event."""
        if self.is_recording or self.is_running:
            if not messagebox.askyesno(
                title="Confirm Exit",
                message="An operation is in progress. Are you sure you want to exit?",
            ):
                return

        self.root.destroy()

    def run(self) -> None:
        """Start the GUI main loop."""
        logger.info(f"MacroMaker GUI v{__version__}")
        logger.info(f"Macros directory: {get_macros_directory()}")
        self.root.mainloop()


def launch_gui() -> None:
    """
    Launch the MacroMaker GUI.

    This is the main entry point for the GUI, called by the CLI command.
    """
    window = MainWindow()
    window.run()
