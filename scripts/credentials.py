import getpass, hashlib, os, secrets, sys
from pathlib import Path

env = Path(__file__).resolve().parents[1] / ".env"
settings = dict(
    line.split("=", 1)
    for line in env.read_text().splitlines()
    if "=" in line and not line.startswith("#")
)
if "--token-only" not in sys.argv:
    password = getpass.getpass("Password (>= 14): ")
    if len(password) < 14 or password != getpass.getpass("Repeat: "):
        sys.exit("Invalid password")
    salt = secrets.token_hex(16)
    settings["PASSWORD_HASH"] = (
        salt
        + "."
        + hashlib.scrypt(
            password.encode(), salt=salt.encode(), n=32768, r=8, p=3, maxmem=128 << 20
        ).hex()
    )
token = secrets.token_urlsafe(36)
settings.update(
    TOKEN_HASH=hashlib.sha256(token.encode()).hexdigest(),
    KIKU_UID=os.getuid(),
    KIKU_GID=os.getgid(),
)
(env.parent / "data").mkdir(mode=0o700, exist_ok=True)
env.chmod(0o600)
env.write_text("".join(f"{k}={v}\n" for k, v in settings.items()))
print("KikuSync token:", token)
