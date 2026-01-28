from setuptools import setup, find_packages

with open("macromaker/__init__.py", "r") as f:
    for line in f:
        if line.startswith("__version__"):
            version = line.split("=")[1].strip().strip('"')
            break

setup(
    name="macromaker",
    version=version,
    author="MacroMaker",
    description="Record and replay mouse automation sequences with OCR support",
    long_description="Cross-platform automation recording and playbook tool with OCR support for text-based clicking",
    packages=find_packages(),
    install_requires=[
        "pynput>=1.7.0",
        "pyautogui>=0.9.0",
        "plyer>=2.0.0",
        "pyyaml>=6.0.0",
        "pytesseract>=0.3.0",
        "pillow>=8.0.0",  # Required for screenshot handling
        "click>=8.0.0",  # CLI framework
        "loguru>=0.6.0",  # Logging
        "rapidfuzz>=3.0.0",  # Fuzzy text matching for OCR fallback
        "platformdirs>=3.0.0",  # Cross-platform user data directory for GUI
    ],
    entry_points={
        "console_scripts": [
            "macromaker=macromaker.__main__:main",
        ],
    },
    python_requires=">=3.7",
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.7",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Operating System :: OS Independent",
    ],
)
