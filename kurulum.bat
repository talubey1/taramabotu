@echo off
cd /d "%~dp0"
echo Gerekli paketler kuruluyor...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
echo.
echo Kurulum tamamlandi. Taramayi baslatmak icin calistir.bat dosyasina cift tiklayin.
pause
