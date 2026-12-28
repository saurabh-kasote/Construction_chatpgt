@echo off
python -m pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean --windowed --name "BandhkamVyavasthapan" main.py
echo Windows app is in dist\BandhkamVyavasthapan\
pause
