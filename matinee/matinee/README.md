# Matinee

Your movies and shows, on your own server. Free and open source: a Plex-style media server with a responsive web app and a native iPhone/iPad app.

    matinee/
      server/      Python (FastAPI) server and web app. See server/README.md
      packaging/   Windows installer recipe (PyInstaller + Inno Setup)
      ios/         SwiftUI app for iPhone and iPad

## Quick start

1. **Server.** In `server/`: `pip install -r requirements.txt`, then `uvicorn app.main:app --host 0.0.0.0`. You need ffmpeg installed.
2. **Web app.** Open `http://localhost:8000`, choose "Add library", and enter the folder where your videos live.
3. **iPhone.** Build the app (below), open it, and enter your server's address, for example `192.168.1.10:8000`.

## Windows installer (Matinee-Setup.exe)

Windows programs can only be built on Windows, so there are two easy ways to get the installer:

**Option A: let GitHub build it (no Windows PC needed).** Create a free GitHub repository and upload this folder. Open the **Actions** tab, choose **Build Windows installer**, and press **Run workflow**. After about 5 minutes, download the `matinee-windows` file from the finished run. It holds `Matinee-Setup.exe` and a portable zip. (If you push a tag such as `v0.1.0`, the files are also published on the repository's Releases page.)

**Option B: build it on a Windows PC.** Install [Python](https://www.python.org) (tick "Add python.exe to PATH") and [Inno Setup 6](https://jrsoftware.org/isinfo.php), then double-click `packaging\windows\build.bat`. It downloads ffmpeg, builds the app, tests it, and writes `dist\Matinee-Setup.exe`.

### For people installing Matinee
1. Run `Matinee-Setup.exe` and click through the wizard. You can optionally add a desktop shortcut or start Matinee when you sign in.
2. Matinee opens in your browser. Choose **Add library** and enter the folder with your videos.
3. A black window stays open while the server runs and shows the address to type into the phone app. Close it to stop the server.

Good to know:
- The installer isn't code-signed, so Windows SmartScreen may say "Windows protected your PC". Choose **More info**, then **Run anyway**.
- Setup allows Matinee through the Windows firewall on private (home) networks so your phone can connect.
- Your libraries and settings live in `%APPDATA%\Matinee`. Edit `config.json` there to change the port (default 8000) or add a free TMDB key for posters. Uninstalling keeps this folder.
- ffmpeg is bundled (a GPL build from gyan.dev). Its license applies to the installer.

### Status
The packaging was built and tested here on Linux with the same recipe: the packaged app passed its built-in self-test twice (web app, library scan, HLS streaming, seeking, progress), and it correctly moved to port 8001 when 8000 was busy and kept its data across restarts. I could not run a Windows build here. The GitHub workflow runs the same self-test (`Matinee.exe --selftest`) on Windows before it publishes anything, so a broken build shows up as a failed run.

## Build the iOS app

You need a Mac with Xcode 15 or later.

    brew install xcodegen
    cd ios
    xcodegen generate
    open Matinee.xcodeproj

In Xcode, pick your team under Signing & Capabilities (and change the bundle identifier if needed), then run it on your iPhone or a simulator. On a simulator, use `localhost:8000` as the server address. Press Cmd+U to run the unit tests.

The app uses plain `http` to reach servers on your home network, so `NSAllowsArbitraryLoads` is enabled in `ios/project.yml`. Tighten that if you put the server behind HTTPS.

### What the iOS app does today
- Connects to your server, remembers it, and lets you switch servers
- Browse, search, and filter by library, with infinite scroll
- Continue watching, with resume and "Start over"
- Plays HLS with the system player (AirPlay and Picture in Picture included), saves progress every 10 seconds, and falls back to the original file if HLS fails
- Adding and rescanning libraries is done in the web app for now

### Status
The server and web app are tested (25 automated tests, including a real browser). The iOS app was written without access to Xcode, so it has **not been compiled or run yet**. The unit tests in `ios/MatineeTests` check decoding against real server responses, URL building and formatting, and they have not been run either. Expect to fix a few small compile errors on first build.
