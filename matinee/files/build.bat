@echo off
rem Builds Matinee for Windows. Double-click this file on a Windows PC.
rem Needs: Python 3.10+ (python.org) and, for the installer, Inno Setup 6 (jrsoftware.org).
setlocal
cd /d "%~dp0"
echo === Building Matinee ===

where python >nul 2>nul
if errorlevel 1 goto nopython

python -m venv ..\..\.buildenv
if errorlevel 1 goto fail
call ..\..\.buildenv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r ..\..\server\requirements.txt -r requirements-build.txt
if errorlevel 1 goto fail

if not exist ffmpeg\ffmpeg.exe call :getffmpeg
if not exist ffmpeg\ffmpeg.exe goto fail

pyinstaller matinee.spec --noconfirm --distpath ..\..\dist --workpath ..\..\build
if errorlevel 1 goto fail

echo.
echo === Testing the built app ===
..\..\dist\Matinee\Matinee.exe --selftest
if errorlevel 1 goto fail

set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" goto noinno
"%ISCC%" matinee.iss
if errorlevel 1 goto fail
echo.
echo Done. Your installer is dist\Matinee-Setup.exe
goto end

:noinno
echo.
echo Inno Setup 6 was not found, so no installer was made.
echo The app itself is ready in dist\Matinee (run dist\Matinee\Matinee.exe).
echo Install Inno Setup from https://jrsoftware.org/isinfo.php and run this again for Matinee-Setup.exe.
goto end

:getffmpeg
echo Downloading ffmpeg...
powershell -NoProfile -Command "Invoke-WebRequest https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip -OutFile ffmpeg.zip; Expand-Archive ffmpeg.zip ffmpeg-tmp -Force; New-Item -ItemType Directory ffmpeg -Force | Out-Null; Copy-Item (Get-ChildItem ffmpeg-tmp -Recurse -Filter ffmpeg.exe | Select-Object -First 1).FullName ffmpeg\; Remove-Item ffmpeg.zip, ffmpeg-tmp -Recurse -Force"
exit /b

:nopython
echo Python was not found. Install Python 3.10 or newer from https://www.python.org and tick "Add python.exe to PATH".
goto fail

:fail
echo.
echo The build did not finish. See the messages above.
exit /b 1

:end
endlocal
