# Matinee server

The server and web app for Matinee, a free, open-source home media server.

## Features
- Library scanner (movies and TV) with title/year parsing and optional TMDB posters and descriptions
- HLS streaming: 8-bit H.264 is remuxed (fast), everything else is transcoded; output is cached
- Direct play of the original file with seeking
- Watch progress, resume, and a "Continue watching" row
- Responsive web app at `/` (phone, tablet, desktop; light and dark)

## Requirements
Python 3.10+ and [ffmpeg](https://ffmpeg.org) on your PATH (or set `FFMPEG=/path/to/ffmpeg`).

## Run
    pip install -r requirements.txt
    export TMDB_API_KEY=your_key   # optional: posters and descriptions
    uvicorn app.main:app --host 0.0.0.0

Open http://localhost:8000, choose "Add library", and enter a folder path as the server sees it.
API docs: http://localhost:8000/docs

Settings (environment variables): `MEDIA_DB` (default `media.db`), `MEDIA_CACHE` (default `cache/hls`), `FFMPEG`, `TMDB_API_KEY`.

## API
| Method | Path | Purpose |
|---|---|---|
| POST/GET | `/libraries` | add / list libraries |
| POST | `/libraries/{id}/scan` | find new files, fill in durations |
| GET | `/media?q=&library_id=&limit=&offset=` | browse and search |
| GET | `/media/{id}/hls/index.m3u8` | HLS stream (starts packaging on first request) |
| GET | `/media/{id}/stream` | original file |
| PUT/GET | `/media/{id}/progress` | save / read position |
| GET | `/continue-watching` | started, unfinished titles |

## Tests
    pip install pytest playwright && playwright install chromium
    python -m pytest

Without Playwright the browser tests are skipped; the rest still run.

## Known limitations
- No user accounts or authentication: keep it on your home network, not the open internet.
- While a non-H.264 file is first being transcoded, you can only seek within the part already converted. Later plays use the cache.
- hls.js is bundled in `app/static` (Apache-2.0) so the app works offline.

## Roadmap
1. User accounts
2. TV show grouping by season and episode
3. Add-library and rescan inside the iOS app
