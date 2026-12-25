import io, json, sqlite3, time, zipfile, hashlib
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import PurePosixPath
import zstandard
from storage import connect, put_media, save, record
from common import references


def proto(data):
    stream = io.BytesIO(data)

    def number():
        result = 0
        for shift in range(0, 70, 7):
            b = stream.read(1)[0]
            result |= (b & 127) << shift
            if b < 128:
                return result
        raise ValueError()

    while stream.tell() < len(data):
        tag = number()
        kind = tag & 7
        if kind == 0:
            value = number()
        else:
            size = {1: 8, 5: 4}.get(kind)
            if kind == 2:
                size = number()
            if size is None or size > len(data) - stream.tell():
                raise ValueError()
            value = stream.read(size)
        yield tag >> 3, value


def mapping(data, modern):
    if not modern:
        return {k: (v, None, None) for k, v in json.loads(data).items()}
    entries = {}
    for tag, item in proto(data):
        if tag == 1:
            fields = dict(proto(item))
            entries[str(len(entries))] = (
                fields[1].decode(),
                fields.get(2),
                fields.get(3),
            )
    return entries


def package(path, commit=False):
    with zipfile.ZipFile(path) as z, closing(sqlite3.connect(":memory:")) as src:
        names = set(z.namelist())
        if (
            len(names) != len(z.filelist)
            or len(names) > 200005
            or any("/" in n or "\\" in n or ":" in n or n in (".", "..") for n in names)
        ):
            raise ValueError()
        db = next(
            n
            for n in ("collection.anki21b", "collection.anki21", "collection.anki2")
            if n in names
        )
        modern = db.endswith("b")
        remaining = 16 << 30

        def read(name, limit=64 << 20):
            nonlocal remaining
            if z.getinfo(name).file_size > limit:
                raise ValueError()
            with z.open(name) as raw:
                with (
                    zstandard.ZstdDecompressor(max_window_size=128 << 20).stream_reader(
                        raw
                    )
                    if modern
                    else raw
                ) as stream:
                    data = stream.read(limit + 1)
            remaining -= len(data)
            if len(data) > limit or remaining < 0:
                raise ValueError()
            return data

        data = read(db, 384 << 20)
        if not data.startswith(b"SQLite format 3\0"):
            raise ValueError()
        src.deserialize(data[:18] + b"\1\1" + data[20:])
        del data
        src.execute("pragma trusted_schema=off")
        src.execute("pragma query_only=on")
        src.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 16 << 20)
        deadline = time.monotonic() + 300
        src.set_progress_handler(lambda: time.monotonic() > deadline, 10000)
        tables = dict(src.execute("select name,type from sqlite_master"))
        if any(
            tables.get(t) != "table"
            for t in ("cards", "notes")
            + (("decks", "fields", "notetypes") if "notetypes" in tables else ("col",))
        ):
            raise ValueError()
        fields = defaultdict(list)
        if "notetypes" in tables:
            decks = {
                i: name.replace("\x1f", "::")
                for i, name in src.execute("select id,name from decks not indexed")
            }
            models = dict(src.execute("select id,name from notetypes not indexed"))
            for mid, name in src.execute(
                "select ntid,name from fields not indexed order by ord"
            ):
                if mid in models:
                    fields[mid].append(name)
        else:
            d, m = src.execute("select decks,models from col").fetchone()
            decks = {int(i): v["name"] for i, v in json.loads(d).items()}
            models = {}
            for i, v in json.loads(m).items():
                models[int(i)] = v["name"]
                fields[int(i)] = [
                    f["name"] for f in sorted(v["flds"], key=lambda f: f["ord"])
                ]
        cards = defaultdict(list)
        for cid, nid, did, ord_ in src.execute(
            "select id,nid,did,ord from cards not indexed order by id"
        ):
            cards[nid].append([cid, did, decks[did], ord_])
        media = mapping(read("media"), modern) if "media" in names else {}
        report = dict(
            decks=sorted({card[2] for rows in cards.values() for card in rows}),
            models={models[i]: fields[i] for i in models},
            notes=src.execute("select count(*) from notes not indexed").fetchone()[0],
            media=len(media),
        )
        if not commit:
            return report
        counts = Counter()
        needed = set()
        with connect() as c:
            c.execute("begin immediate")
            for i, guid, mid, mod, tags, raw in src.execute(
                "select id,guid,mid,mod,tags,flds from notes not indexed"
            ):
                values = dict(zip(fields[mid], raw.split("\x1f"), strict=True))
                if len(values) != len(fields[mid]):
                    raise ValueError()
                needed.update(references(values))
                counts[
                    save(
                        c,
                        dict(
                            id=i,
                            guid=guid,
                            mid=mid,
                            model=models[mid],
                            mod=mod,
                            tags=tags.split(),
                            fields=values,
                            cards=cards[i],
                        ),
                    )
                ] += 1
            for key, (name, size, checksum) in media.items():
                if (
                    not key.isdecimal()
                    or PurePosixPath(name).name != name
                    or "\\" in name
                    or ":" in name
                    or name in (".", "..")
                ):
                    raise ValueError()
                if key not in names:
                    continue
                content = read(key)
                if (size and len(content) != size) or (
                    checksum and hashlib.sha1(content).digest() != checksum
                ):
                    raise ValueError()
                put_media(c, name, content)
                needed.discard(name)
            return record(c, dict(report, **counts, missing=sorted(needed)))
