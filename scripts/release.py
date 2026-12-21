"""Package the production frontend and deployable sources from any working directory."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "release/kikutyping-server.zip"
FILES = """
Dockerfile .dockerignore docker-compose.yml .env.example .gitignore README.md AGENTS.md
docs/README_VI.md scripts/backup.sh scripts/restore.sh scripts/build-exe.cmd
scripts/credentials.py scripts/legacy.py scripts/release.py tests/*.py
apps/server/*.py apps/server/requirements.txt apps/server/migrations/*.sql
apps/server/panel.html apps/server/panel.js apps/web/package.json apps/web/package-lock.json
apps/web/tsconfig*.json apps/web/vite.config.ts apps/web/eslint.config.js
apps/web/index.html apps/web/src/**/* apps/web/public/**/* apps/web/dist/**/*
apps/kikusync/KikuSync.py apps/kikusync/KikuSync.spec apps/kikusync/requirements.txt
""".split()


def build():
    if not (ROOT / "apps/web/dist/index.html").is_file():
        raise SystemExit("Run npm --prefix apps/web run build first")
    OUTPUT.parent.mkdir(exist_ok=True)
    stage = OUTPUT.with_suffix(".tmp")
    try:
        with ZipFile(stage, "w", ZIP_DEFLATED) as out:
            for pattern in FILES:
                files = sorted(p for p in ROOT.glob(pattern) if p.is_file())
                if not files:
                    raise FileNotFoundError(pattern)
                for path in files:
                    if (not path.resolve().is_relative_to(ROOT) or
                        path.name.startswith(".env") and path.name != ".env.example" or
                        path.suffix.lower() in {".db", ".sqlite", ".apkg", ".log", ".pyc"}):
                        raise ValueError(path.name)
                    name = "kikutyping-server/" + path.relative_to(ROOT).as_posix()
                    if path.suffix == ".sh":
                        out.writestr(name, path.read_text(encoding="utf8"))
                    else:
                        out.write(path, name)
        with ZipFile(stage) as z:
            if z.testzip() or len(set(z.namelist())) != len(z.namelist()):
                raise ValueError("Invalid ZIP")
            print(len(z.namelist()), "files OK")
        stage.replace(OUTPUT)
    finally:
        stage.unlink(missing_ok=True)


if __name__ == "__main__":
    build()
