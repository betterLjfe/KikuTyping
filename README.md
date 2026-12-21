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
