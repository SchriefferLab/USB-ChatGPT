@echo off
cd /d "%~dp0"
python -m pip install pyinstaller==6.22.3 pillow==13.0.0 || exit /b 1
python art.py || exit /b 1
python -m PyInstaller --clean --noconfirm --onefile --windowed --name USB-Link --icon link.ico --add-data "*.png;." --add-data "link.ico;." panel.py
