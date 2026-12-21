import hashlib, html, json, re
from urllib.parse import unquote


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(note):
    return digest(json.dumps(note, sort_keys=True, separators=(",", ":")).encode())


def references(fields):
    names = set()
    for key, value in fields.items():
        names.update(x.strip() for x in re.findall(r"\[sound:([^\]]+)\]", value, re.I))
        for a, b in re.findall(
            r"""<(?:img|audio|source)\b[^>]*?\ssrc\s*=\s*(?:["']([^"']+)["']|([^\s>]+))""",
            value,
            re.I,
        ):
            names.add(unquote(html.unescape(a or b)))
        if key.lower() in ("audio", "sound", "audiofile", "soundfile") and re.fullmatch(
            r"[^<>]+\.(?:mp3|wav|ogg|m4a|aac|flac|webm)", value.strip(), re.I
        ):
            names.add(value.strip())
    return {
        n
        for n in names
        if n and not re.search(r"[/\\:\x00]", n) and n not in (".", "..")
    }
