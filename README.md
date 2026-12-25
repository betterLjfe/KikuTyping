# KikuTyping

A minimalist Japanese listening and dictation app that reads vocabulary and audio from Anki and stores practice history in a separate SQLite database.

## Project layout

See [Hướng dẫn triển khai Ubuntu và KikuSync](docs/README_VI.md).

- `apps/web` contains React, the typing logic and Vite dependencies.
- `apps/server` contains FastAPI, the Anki parser, migrations and the local practice database.
- `apps/kikusync` contains the desktop client and PyInstaller spec. It imports the server's dependency-free common module.
- `scripts` contains deployment and build tools. Run commands from the repository root.
- `tests` contains unit, integration and browser checks. Personal fixtures stay outside the release ZIP.

## Run the server

On Windows, run `scripts\local.cmd serve` and open http://127.0.0.1:5174/learning.
Practice uses the server SQLite database and media only. Starting the server does not run KikuSync.
Vite only builds production assets. Rebuild after editing the frontend.

## Listening Only

Open **Nghe** at `/listening`. Toggle **Bộ lọc** to select sources and use the
calendar. Choose a specific date, a weekday in the displayed month, the entire
month or the entire year. Dates without audio are disabled. With no sources
checked, all sources are included. Source labels
omit trailing clip timestamps. Dates use the first valid date in Source (including
links), then CreatedAt, then the UTC creation date from a valid Anki note ID.
Undated cards are available when no date filter is set.

Each card plays its clips in order. Automatic transitions between cards include
a 1.5-second pause at any speed. Manual skips are immediate. The timeline shows the current clip.
The estimate below the controls covers one full pass through the filtered
queue at the selected speed, including repeated clips and pauses. The server
uses `ffprobe` from FFmpeg (on PATH) and caches durations by content hash in
`KIKU_DATA/audio-durations.sqlite`. The cache can be rebuilt without changing
practice data. Playback remains available while durations are being measured
or if the server cannot read them.
The ten-second buttons can cross clip boundaries within a card. Repeat cycles
through off, one card and the entire queue. This browser remembers the filters,
queue and playback position. Press play to resume. Background playback and
lock-screen controls depend on browser and device support.

## Checks

```powershell
apps\kikusync\.venv\Scripts\python.exe -m unittest discover -s tests
```

```powershell
cd apps\web
npm run lint
npm run build
```

## Release

Run the following from the project root. Docker uses the production frontend in apps/web/dist.

```powershell
npm --prefix apps/web run build
python scripts/release.py
.\scripts\build-exe.cmd
```

The resulting files are release/kikutyping-server.zip and release/KikuSync.exe.
