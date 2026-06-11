@echo off
rem Launches the Autotune GUI without keeping a console window open.
rem Works from any location (e.g. copied to the Desktop): the project
rem path is set explicitly below.
set "PROJECT_DIR=C:\Users\mbianchini\Documents\Autotune_program"
start "" /D "%PROJECT_DIR%" pythonw run_gui.py
