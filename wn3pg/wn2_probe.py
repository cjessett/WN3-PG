"""Read a bounded sample of WN2 Zarr metadata using the current Cloud Shell account."""
import json
import subprocess
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

ROOT = "weathernext_2_0_0/zarr/"
API = "https://storage.googleapis.com/storage/v1/b/weathernext/o"
PERIODS = ("2022_to_2023", "2023_to_2024")
META = {".zmetadata", ".zgroup", ".zarray", "zarr.json"}
MAX_BYTES = 8 * 1024 * 1024


def reader():
    token = subprocess.check_output(
        ["gcloud", "auth", "print-access-token", "--quiet"], text=True, timeout=30
    ).strip()

    def read(path, listing=False):
        if not path.startswith(ROOT):
            raise ValueError("Outside archive")
        if listing:
            url = API + "?" + urlencode(dict(prefix=path, delimiter="/", maxResults=80,
                                             fields="prefixes,items(name),nextPageToken"))
        else:
            if path.rsplit("/", 1)[-1] not in META:
                raise ValueError("Only Zarr metadata may be read")
            url = API + "/" + quote(path, safe="") + "?alt=media"
        request = Request(url, headers={"Authorization": "Bearer " + token})
        with urlopen(request, timeout=30) as response:
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Metadata exceeds 8 MiB limit")
        return json.loads(raw)

    return read


def arrays(path, doc):
    records = doc.get("metadata") or (doc.get("consolidated_metadata") or {}).get("metadata") or {}
    if "shape" in doc:
        records = {**records, path: doc}
    result = {}
    for key, entry in records.items():
        if not isinstance(entry, dict) or "shape" not in entry:
            continue
        name = key.removesuffix("/.zarray")
        attrs = entry.get("attributes") or records.get(name + "/.zattrs", {})
        dims = entry.get("dimension_names") or attrs.get("_ARRAY_DIMENSIONS")
        chunks = entry.get("chunks") or entry.get("chunk_grid", {}).get("configuration", {}).get("chunk_shape")
        result[name] = [dims, entry["shape"], chunks, attrs.get("units")]
    return result


def inspect(period, read):
    queue = [ROOT + period + "/"]
    reads = 0
    for _ in range(10):
        if not queue:
            break
        prefix = queue.pop(0)
        listing = read(prefix, True)
        children = listing.get("prefixes", [])
        files = [f["name"] for f in listing.get("items", [])]
        print(prefix, "groups", [p[len(prefix):] for p in children[:12]],
              "files", [p[len(prefix):] for p in files[:5]],
              "more" if listing.get("nextPageToken") else "", flush=True)
        terminal = False
        for marker in (".zmetadata", "zarr.json", ".zarray", ".zgroup"):
            if prefix + marker not in files:
                continue
            doc = read(prefix + marker)
            reads += 1
            terminal = doc.get("node_type") == "array" or marker==".zarray"
            rows = arrays(prefix, doc)
            print(marker, "format", doc.get("zarr_format"), "arrays", len(rows), flush=True)
            if rows:
                print("names", list(rows)[:80])
                for key, value in list(rows.items())[:80]:
                    if any(s in key.lower() for s in ("time","lead","lat","lon","level","sample","temperature","wind","geopotential","solar","dewpoint")):
                        print(key, value)
                terminal = True
            break
        if reads >= 6:
            break
        if terminal or not children:
            continue
        if prefix + ".zgroup" in files or prefix + "zarr.json" in files:
            queue.extend(children[:6])
        else:
            queue.append(children[0])
    if not reads:
        print("No readable Zarr metadata found within probe bounds.")


if __name__ == "__main__":
    try:
        get = reader()
        for period in PERIODS:
            inspect(period, get)
    except HTTPError as exc:
        raise SystemExit(f"WeatherNext 2 read failed with HTTP {exc.code}") from None
