"""
YAML file I/O operations for sequence storage and loading.

This module handles reading and writing macro sequences to YAML files.
It also provides utilities for creating properly formatted sequence data
and substituting runtime variables.

Design decisions:
- Uses YAML for human-readable sequence files that can be manually edited
- Variable substitution uses $$VARNAME syntax to avoid conflicts with
  YAML's special characters
- Static methods are used since no instance state is needed
"""

import os
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import yaml
from loguru import logger


class SequenceIO:
    """
    Handles reading and writing of macro sequences to YAML files.

    This class provides static methods for saving, loading, and manipulating
    sequence data. All methods are static since no instance state is required.
    """

    @staticmethod
    def save_sequence(filename: str, sequence_data: Dict[str, Any]) -> None:
        """
        Save a sequence to a YAML file.

        Parameters
        ----------
        filename : str
            Output filename (will be created or overwritten).
        sequence_data : Dict[str, Any]
            Dictionary containing sequence information.

        Raises
        ------
        IOError
            If the file cannot be written.
        """
        try:
            with open(filename, "w") as f:
                yaml.dump(sequence_data, f, default_flow_style=False, indent=2)
            logger.debug(f"Sequence saved to {filename}")
        except Exception as e:
            logger.error(f"Failed to save sequence to {filename}: {e}")
            raise IOError(f"Failed to save sequence: {e}")

    @staticmethod
    def load_sequence(filename: str) -> Dict[str, Any]:
        """
        Load a sequence from a YAML file.

        Parameters
        ----------
        filename : str
            Input filename.

        Returns
        -------
        Dict[str, Any]
            Dictionary containing sequence data.

        Raises
        ------
        FileNotFoundError
            If the sequence file does not exist.
        IOError
            If the file cannot be read or parsed.
        """
        if not os.path.exists(filename):
            raise FileNotFoundError(f"Sequence file not found: {filename}")

        try:
            with open(filename, "r") as f:
                data = yaml.safe_load(f)
            logger.debug(f"Sequence loaded from {filename}")
            return data
        except Exception as e:
            logger.error(f"Failed to load sequence from {filename}: {e}")
            raise IOError(f"Failed to load sequence: {e}")

    @staticmethod
    def create_sequence_data(
        version: str,
        screen_size: Tuple[int, int],
        clicks: List[Dict[str, Any]],
        variables: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Create a properly formatted sequence data dictionary.

        Parameters
        ----------
        version : str
            MacroMaker version string.
        screen_size : Tuple[int, int]
            Tuple of (width, height) in pixels.
        clicks : List[Dict[str, Any]]
            List of click data dictionaries.
        variables : Optional[List[str]]
            Optional list of runtime variable names used in the sequence.

        Returns
        -------
        Dict[str, Any]
            Formatted sequence dictionary ready for saving.
        """
        return {
            "metadata": {
                "version": version,
                "created": datetime.now().isoformat(),
                "screen_size": {
                    "width": screen_size[0],
                    "height": screen_size[1],
                },
                "variables": variables or [],
            },
            "sequence": clicks,
        }

    @staticmethod
    def substitute_variables(
        sequence_data: Dict[str, Any], variables: Dict[str, str]
    ) -> Dict[str, Any]:
        """
        Substitute runtime variables in sequence data.

        Recursively replaces all occurrences of $$VARNAME with the
        corresponding value from the variables dictionary.

        Parameters
        ----------
        sequence_data : Dict[str, Any]
            Original sequence data.
        variables : Dict[str, str]
            Dictionary mapping variable names to their values.

        Returns
        -------
        Dict[str, Any]
            Sequence data with all variables substituted.
        """

        def substitute_in_value(value: Any) -> Any:
            """Recursively substitute variables in a value."""
            if isinstance(value, str):
                for var_name, var_value in variables.items():
                    value = value.replace(f"$${var_name}", var_value)
                return value
            elif isinstance(value, dict):
                return {k: substitute_in_value(v) for k, v in value.items()}
            elif isinstance(value, list):
                return [substitute_in_value(item) for item in value]
            else:
                return value

        result = substitute_in_value(sequence_data)
        logger.debug(f"Substituted {len(variables)} variables in sequence data")
        return result
