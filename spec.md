I need you to write me a python package called MacroMaker organized into a MacroMaker/ __init__.py __main__.py and macromaker.py
With a local setup.py

The goal is to use pynput and pyautogui to make a cross platform code to record things to automate.

the top of main.py should define `VERSION: str = 0.0.1`, add a bumpver.toml file too.

It must be launchable form the cli

macromaker --record will start recording and get the screen size, then the timing and location of mouse clicks. This is then all stored inside a .yaml file that contains the sequence to run. Also store the script version, the recording creation date.
The location of the clicks has to be relative to the screen size, not absolute.

macromaker --run some_file.yaml will start to execute the sequence

use --failsafe (true by default) to interrupt recording or running if going to the screen corners

careful to make it work even if there are multiple screens connected
