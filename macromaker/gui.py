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
- Mode selection (Record/Run) determines what is shown in the content area:
  - No mode selected: empty content area
  - Record mode: logs displayed during recording
  - Run mode: macro list shown, logs displayed during playback
"""

import os
import sys
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from loguru import logger

from . import __version__
from .config import Config
from .macromaker import MacroMaker
from .settings import (
    find_tesseract,
    get_macros_directory,
    get_ocr_enabled,
    open_data_directory,
    set_ocr_enabled,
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

    Provides controls for recording and playing back macros. The content area
    displays either a macro list (Run mode) or logs (during recording/playback).

    Attributes
    ----------
    root : tk.Tk
        The root tkinter window.
    mode_var : tk.StringVar
        Variable bound to mode radio buttons ("record", "run", or "").
    is_recording : bool
        Whether recording is currently in progress.
    is_running : bool
        Whether playback is currently in progress.
    """

    # Mode constants
    MODE_NONE = ""
    MODE_RECORD = "record"
    MODE_RUN = "run"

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
        self._tesseract_path: Optional[str] = None

        # Create GUI components
        self._create_widgets()
        self._setup_logging()

        # Load saved OCR setting and validate tesseract if needed
        self._load_ocr_setting()

        # Handle window close
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _create_widgets(self) -> None:
        """Create and layout all GUI widgets."""
        # Main frame with padding
        main_frame = tk.Frame(master=self.root, padx=10, pady=10)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # --- Top section: Mode selection and options ---
        top_frame = tk.Frame(master=main_frame)
        top_frame.pack(fill=tk.X, pady=(0, 10))

        # Mode radio buttons
        self.mode_var = tk.StringVar(value=self.MODE_NONE)

        self.record_radio = tk.Radiobutton(
            master=top_frame,
            text="Record",
            variable=self.mode_var,
            value=self.MODE_RECORD,
            command=self._on_mode_change,
        )
        self.record_radio.pack(side=tk.LEFT)

        self.run_radio = tk.Radiobutton(
            master=top_frame,
            text="Run",
            variable=self.mode_var,
            value=self.MODE_RUN,
            command=self._on_mode_change,
        )
        self.run_radio.pack(side=tk.LEFT, padx=(10, 0))

        # Separator
        ttk.Separator(master=top_frame, orient=tk.VERTICAL).pack(
            side=tk.LEFT, fill=tk.Y, padx=15
        )

        # OCR checkbox (saved to settings)
        self.ocr_var = tk.BooleanVar(value=False)
        self.ocr_check = tk.Checkbutton(
            master=top_frame,
            text="Use OCR",
            variable=self.ocr_var,
            command=self._on_ocr_toggle,
        )
        self.ocr_check.pack(side=tk.LEFT)

        # Spacer
        spacer = tk.Frame(master=top_frame)
        spacer.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Open Folder button
        self.open_folder_button = tk.Button(
            master=top_frame,
            text="Open Folder",
            command=self._on_open_folder,
        )
        self.open_folder_button.pack(side=tk.RIGHT)

        # --- Record options frame (shown when Record mode selected) ---
        self.record_options_frame = tk.Frame(master=main_frame)

        tk.Label(master=self.record_options_frame, text="Macro Name:").pack(
            side=tk.LEFT
        )
        self.macro_name_var = tk.StringVar(value="my_macro")
        name_entry = tk.Entry(
            master=self.record_options_frame,
            textvariable=self.macro_name_var,
            width=30,
        )
        name_entry.pack(side=tk.LEFT, padx=(5, 0))
        tk.Label(master=self.record_options_frame, text=".yaml").pack(side=tk.LEFT)

        self.start_record_button = tk.Button(
            master=self.record_options_frame,
            text="Start Recording",
            command=self._on_start_record,
        )
        self.start_record_button.pack(side=tk.LEFT, padx=(15, 0))

        # --- Content area: switches between macro list and logs ---
        self.content_frame = tk.Frame(master=main_frame)
        self.content_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        # Macro list (shown in Run mode when not running)
        self.macro_list_frame = tk.LabelFrame(
            master=self.content_frame, text="Macros", padx=5, pady=5
        )

        # Create treeview for macro list with columns
        columns = ("name", "date")
        self.macro_tree = ttk.Treeview(
            master=self.macro_list_frame,
            columns=columns,
            show="headings",
            selectmode="browse",
        )
        self.macro_tree.heading("name", text="Name")
        self.macro_tree.heading("date", text="Date")
        self.macro_tree.column("name", width=250)
        self.macro_tree.column("date", width=150)

        # Scrollbar for treeview
        tree_scrollbar = ttk.Scrollbar(
            master=self.macro_list_frame,
            orient=tk.VERTICAL,
            command=self.macro_tree.yview,
        )
        self.macro_tree.configure(yscrollcommand=tree_scrollbar.set)

        self.macro_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Double-click to run
        self.macro_tree.bind("<Double-1>", self._on_macro_double_click)

        # Run button below the list
        self.run_selected_button = tk.Button(
            master=self.macro_list_frame,
            text="Run Selected",
            command=self._on_run_selected,
        )
        # Will be packed when frame is shown

        # Log display (shown during recording or running)
        self.log_frame = tk.LabelFrame(
            master=self.content_frame, text="Logs", padx=5, pady=5
        )

        self.log_text = scrolledtext.ScrolledText(
            master=self.log_frame,
            wrap=tk.WORD,
            state=tk.DISABLED,
            font=("Courier", 9),
            height=15,
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

        # --- Status bar ---
        self.status_var = tk.StringVar(value="Select Record or Run mode")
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
            colorize=False,
        )

        # Also log to stderr for debugging
        logger.add(
            sys.stderr,
            level="DEBUG",
            format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
        )

    def _load_ocr_setting(self) -> None:
        """Load OCR enabled setting and validate tesseract if needed."""
        ocr_enabled = get_ocr_enabled()
        self.ocr_var.set(ocr_enabled)

        if ocr_enabled:
            # Validate tesseract is available
            tesseract_path = find_tesseract()
            if tesseract_path:
                self._tesseract_path = tesseract_path
            else:
                # Tesseract not found, disable OCR
                logger.warning("OCR was enabled but tesseract not found, disabling")
                self.ocr_var.set(False)
                set_ocr_enabled(False)

    def _set_status(self, status: str) -> None:
        """Update the status bar text."""
        self.status_var.set(status)

    def _on_mode_change(self) -> None:
        """Handle mode radio button change."""
        mode = self.mode_var.get()

        # Hide all content
        self.record_options_frame.pack_forget()
        self.macro_list_frame.pack_forget()
        self.log_frame.pack_forget()

        if mode == self.MODE_RECORD:
            # Show record options
            self.record_options_frame.pack(fill=tk.X, pady=(0, 10))
            self._set_status("Enter macro name and click Start Recording")

        elif mode == self.MODE_RUN:
            # Show macro list
            self._refresh_macro_list()
            self.macro_list_frame.pack(fill=tk.BOTH, expand=True)
            self.run_selected_button.pack(side=tk.BOTTOM, pady=(5, 0))
            self._set_status("Select a macro and double-click or click Run Selected")

    def _show_logs(self) -> None:
        """Switch content area to show logs."""
        self.record_options_frame.pack_forget()
        self.macro_list_frame.pack_forget()
        self.log_frame.pack(fill=tk.BOTH, expand=True)

    def _get_macro_files(self) -> List[Tuple[Path, datetime]]:
        """
        Get list of macro files with their modification dates.

        Returns
        -------
        List[Tuple[Path, datetime]]
            List of (filepath, modification_date) tuples, sorted by most recent.
        """
        macros_dir = get_macros_directory()
        macro_files = []

        for ext in ("*.yaml", "*.yml"):
            for filepath in macros_dir.glob(ext):
                try:
                    mtime = datetime.fromtimestamp(filepath.stat().st_mtime)
                    macro_files.append((filepath, mtime))
                except OSError:
                    continue

        # Sort by date, most recent first
        macro_files.sort(key=lambda x: x[1], reverse=True)
        return macro_files

    def _refresh_macro_list(self) -> None:
        """Refresh the macro list treeview with current files."""
        # Clear existing items
        for item in self.macro_tree.get_children():
            self.macro_tree.delete(item)

        # Add macro files
        macro_files = self._get_macro_files()
        for filepath, mtime in macro_files:
            date_str = mtime.strftime("%Y-%m-%d %H:%M")
            self.macro_tree.insert(
                "",
                tk.END,
                values=(filepath.name, date_str),
                tags=(str(filepath),),
            )

        if not macro_files:
            self._set_status("No macros found. Record one first!")

    def _get_selected_macro_path(self) -> Optional[Path]:
        """Get the path of the currently selected macro."""
        selection = self.macro_tree.selection()
        if not selection:
            return None

        # Get the filepath from the item's tags
        item = selection[0]
        tags = self.macro_tree.item(item, "tags")
        if tags:
            return Path(tags[0])
        return None

    def _on_macro_double_click(self, event) -> None:
        """Handle double-click on macro list item."""
        self._on_run_selected()

    def _on_run_selected(self) -> None:
        """Run the selected macro from the list."""
        filepath = self._get_selected_macro_path()
        if not filepath:
            messagebox.showwarning(
                title="No Selection",
                message="Please select a macro to run.",
            )
            return

        self._run_macro(filepath)

    def _on_open_folder(self) -> None:
        """Open the MacroMaker data folder in the system file manager."""
        if open_data_directory():
            logger.info(f"Opened folder: {get_macros_directory().parent}")
        else:
            folder_path = get_macros_directory().parent
            messagebox.showinfo(
                title="Data Folder",
                message=f"MacroMaker data folder:\n\n{folder_path}",
            )

    def _on_ocr_toggle(self) -> None:
        """Handle OCR checkbox toggle - validate tesseract and save setting."""
        ocr_enabled = self.ocr_var.get()

        if ocr_enabled:
            # Validate tesseract is available
            tesseract_path = find_tesseract()

            if tesseract_path:
                self._tesseract_path = tesseract_path
                logger.info(f"Tesseract found: {tesseract_path}")
                set_ocr_enabled(True)
                return

            # Tesseract not found - prompt user
            logger.warning("Tesseract not found in system PATH or common locations")

            result = messagebox.askyesno(
                title="Tesseract Not Found",
                message=(
                    "Tesseract OCR is required for OCR functionality but was not found.\n\n"
                    "Would you like to select the tesseract executable manually?"
                ),
            )

            if not result:
                self.ocr_var.set(False)
                return

            # File picker for tesseract
            from tkinter import filedialog

            filepath = filedialog.askopenfilename(
                title="Select Tesseract Executable",
                filetypes=[
                    ("Executable", "tesseract*"),
                    ("All files", "*.*"),
                ],
            )

            if not filepath:
                self.ocr_var.set(False)
                return

            if validate_tesseract_at_path(filepath):
                set_tesseract_path(filepath)
                self._tesseract_path = filepath
                set_ocr_enabled(True)
                logger.info(f"Tesseract configured: {filepath}")
                messagebox.showinfo(
                    title="Tesseract Configured",
                    message=f"Tesseract path saved:\n{filepath}",
                )
            else:
                messagebox.showerror(
                    title="Invalid Tesseract",
                    message=f"Not a valid tesseract executable:\n{filepath}",
                )
                self.ocr_var.set(False)
        else:
            # OCR disabled
            set_ocr_enabled(False)

    def _set_controls_enabled(self, enabled: bool) -> None:
        """Enable or disable mode selection controls."""
        state = tk.NORMAL if enabled else tk.DISABLED
        self.record_radio.config(state=state)
        self.run_radio.config(state=state)
        self.ocr_check.config(state=state)

    def _on_start_record(self) -> None:
        """Handle Start Recording button click."""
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

        # Sanitize filename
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
        self._set_controls_enabled(enabled=False)
        self.start_record_button.config(state=tk.DISABLED)

        # Show logs
        self._show_logs()
        self._clear_logs()
        self._set_status("Recording... (Press ESC or move to corner to stop)")

        # Start recording in background thread
        use_ocr = self.ocr_var.get()
        thread = threading.Thread(
            target=self._record_thread,
            args=(safe_name, use_ocr),
            daemon=True,
        )
        thread.start()

    def _clear_logs(self) -> None:
        """Clear the log text widget."""
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.config(state=tk.DISABLED)

    def _record_thread(self, macro_name: str, use_ocr: bool) -> None:
        """Recording thread - runs MacroMaker recording in background."""
        try:
            config = Config(tesseract_path=self._tesseract_path)
            maker = MacroMaker(config=config)

            def custom_save() -> str:
                """Save sequence to macros directory with custom name."""
                from . import __version__

                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filename = f"{macro_name}_{timestamp}.yaml"
                macros_dir = get_macros_directory()
                filepath = macros_dir / filename

                sequence_data = maker.sequence_io.create_sequence_data(
                    version=__version__,
                    screen_size=maker.screen_size,
                    clicks=maker.clicks,
                )
                maker.sequence_io.save_sequence(
                    filename=str(filepath),
                    sequence_data=sequence_data,
                )
                return str(filepath)

            maker._save_sequence = custom_save

            logger.info("Starting recording...")
            filepath = maker.record(use_ocr=use_ocr)
            logger.info(f"Recording saved to: {filepath}")

            self.root.after(0, self._on_record_complete, filepath)

        except Exception as e:
            logger.error(f"Recording failed: {e}")
            self.root.after(0, self._on_record_error, str(e))

    def _on_record_complete(self, filepath: str) -> None:
        """Called when recording completes successfully."""
        self.is_recording = False
        self._set_controls_enabled(enabled=True)
        self.start_record_button.config(state=tk.NORMAL)
        self._set_status(f"Recording saved: {os.path.basename(filepath)}")

    def _on_record_error(self, error: str) -> None:
        """Called when recording fails."""
        self.is_recording = False
        self._set_controls_enabled(enabled=True)
        self.start_record_button.config(state=tk.NORMAL)
        self._set_status(f"Recording failed: {error}")
        messagebox.showerror(title="Recording Error", message=error)

    def _run_macro(self, filepath: Path) -> None:
        """Start running a macro file."""
        if self.is_running:
            return

        self.is_running = True
        self._set_controls_enabled(enabled=False)

        # Show logs
        self._show_logs()
        self._clear_logs()
        self._set_status(f"Running: {filepath.name}")

        thread = threading.Thread(
            target=self._run_thread,
            args=(str(filepath),),
            daemon=True,
        )
        thread.start()

    def _run_thread(self, filepath: str) -> None:
        """Playback thread - runs macro in background."""
        try:
            config = Config(tesseract_path=self._tesseract_path)
            maker = MacroMaker(config=config)

            logger.info(f"Running macro: {filepath}")
            maker.run(filename=filepath, interactive=False)

            self.root.after(0, self._on_run_complete)

        except Exception as e:
            logger.error(f"Playback failed: {e}")
            self.root.after(0, self._on_run_error, str(e))

    def _on_run_complete(self) -> None:
        """Called when playback completes successfully."""
        self.is_running = False
        self._set_controls_enabled(enabled=True)
        self._set_status("Playback completed")

        # Switch back to macro list if in Run mode
        if self.mode_var.get() == self.MODE_RUN:
            self._on_mode_change()

    def _on_run_error(self, error: str) -> None:
        """Called when playback fails."""
        self.is_running = False
        self._set_controls_enabled(enabled=True)
        self._set_status(f"Playback failed: {error}")
        messagebox.showerror(title="Playback Error", message=error)

        # Switch back to macro list if in Run mode
        if self.mode_var.get() == self.MODE_RUN:
            self._on_mode_change()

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
