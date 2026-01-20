"""
YAML file I/O operations for sequence storage and loading.
"""

import yaml
import os
from datetime import datetime
from typing import Dict, List, Any, Optional


class SequenceIO:
    """Handles reading and writing of macro sequences to YAML files."""
    
    @staticmethod
    def save_sequence(filename: str, sequence_data: Dict[str, Any]):
        """
        Save a sequence to a YAML file.
        
        Args:
            filename: Output filename
            sequence_data: Dictionary containing sequence information
        """
        try:
            with open(filename, 'w') as f:
                yaml.dump(sequence_data, f, default_flow_style=False, indent=2)
        except Exception as e:
            raise IOError(f"Failed to save sequence: {e}")
    
    @staticmethod
    def load_sequence(filename: str) -> Dict[str, Any]:
        """
        Load a sequence from a YAML file.
        
        Args:
            filename: Input filename
            
        Returns:
            Dictionary containing sequence data
        """
        if not os.path.exists(filename):
            raise FileNotFoundError(f"Sequence file not found: {filename}")
        
        try:
            with open(filename, 'r') as f:
                return yaml.safe_load(f)
        except Exception as e:
            raise IOError(f"Failed to load sequence: {e}")
    
    @staticmethod
    def create_sequence_data(version: str, screen_size: tuple, clicks: List[Dict[str, Any]], 
                           variables: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Create a properly formatted sequence data dictionary.
        
        Args:
            version: MacroMaker version
            screen_size: Tuple of (width, height)
            clicks: List of click data dictionaries
            variables: Optional list of runtime variables used
            
        Returns:
            Formatted sequence dictionary
        """
        return {
            'metadata': {
                'version': version,
                'created': datetime.now().isoformat(),
                'screen_size': {
                    'width': screen_size[0],
                    'height': screen_size[1]
                },
                'variables': variables or []
            },
            'sequence': clicks
        }
    
    @staticmethod
    def substitute_variables(sequence_data: Dict[str, Any], variables: Dict[str, str]) -> Dict[str, Any]:
        """
        Substitute runtime variables in sequence data.
        
        Args:
            sequence_data: Original sequence data
            variables: Dictionary of variable name -> value mappings
            
        Returns:
            Sequence data with variables substituted
        """
        def substitute_in_value(value):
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
        
        return substitute_in_value(sequence_data)
