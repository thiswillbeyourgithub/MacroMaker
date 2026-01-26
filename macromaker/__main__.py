import argparse
import sys
from typing import Optional

VERSION: str = "0.0.2"


def main():
    """Main entry point for MacroMaker CLI."""
    parser = argparse.ArgumentParser(
        description="MacroMaker - Record and replay mouse automation sequences",
        prog="macromaker"
    )
    
    parser.add_argument(
        "--version", 
        action="version", 
        version=f"MacroMaker {VERSION}"
    )
    
    # Main action arguments (mutually exclusive)
    action_group = parser.add_mutually_exclusive_group(required=True)
    action_group.add_argument(
        "--record",
        action="store_true",
        help="Start recording mouse clicks and timing"
    )
    action_group.add_argument(
        "--run",
        type=str,
        metavar="FILENAME",
        help="Run a sequence from a YAML file"
    )
    
    # Optional arguments
    parser.add_argument(
        "--failsafe",
        type=bool,
        default=True,
        help="Enable failsafe corner detection (default: True)"
    )
    parser.add_argument(
        "--ocr",
        action="store_true",
        help="Enable OCR text detection during recording"
    )
    parser.add_argument(
        "--tesseract-install-path",
        type=str,
        help="Path to tesseract installation"
    )
    
    # Runtime variables for playback
    parser.add_argument(
        "--name",
        type=str,
        help="Runtime variable for $$NAME substitution"
    )
    
    args = parser.parse_args()
    
    # Import here to avoid circular imports
    from .macromaker import MacroMaker
    
    try:
        macro_maker = MacroMaker(
            failsafe=args.failsafe,
            tesseract_path=args.tesseract_install_path
        )
        
        if args.record:
            print("Starting recording mode...")
            macro_maker.record(use_ocr=args.ocr)
        elif args.run:
            print(f"Running sequence from {args.run}...")
            variables = {}
            if args.name:
                variables['NAME'] = args.name
            macro_maker.run(args.run, variables)
            
    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
