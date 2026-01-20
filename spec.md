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

then when recording add an --ocr arg to the record command that will run tesseract on the screen and find the location of text that is closest to where I clicked. For that I believe you have to take a screenshot without the cursor, then when I am done recording you start ocring all the images and get the text location to then finally write the yaml file. This way it does not interrupt the recording process. There needs to be a --tesseract-install-path arg to specify the installation location for tesseract.

to detect I am done recording wait for the mouse cursor to go to a corner or press the escape keyboard button.


then add the ability to pass arguments at runtime like "--name=patrick" so then in the yaml I can specify "$$NAME" as a runtime variable, and in the case when doing `--run get_patient_date.yaml --name=patrick` it will know to use the arg value to get the name of which patient to click on at a specific step.

I want to use plyer to create a simple cross platform notification  to indicate the curent and next step (like `waiting 3s then looking for the word 'Patient'` etc). Both during the recording and the running of macros.

From a hierarchy perspective, structure the files so that there is a /utils dir inside MacroMaker that contains ocr.py where the ocring is done, a notification.py to handle the notificaitons, a io.py that handles the yaml reading and writing and that's it.
