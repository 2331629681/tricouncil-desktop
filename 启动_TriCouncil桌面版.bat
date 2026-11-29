@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Starting TriCouncil Desktop...
python launch_desktop.py
