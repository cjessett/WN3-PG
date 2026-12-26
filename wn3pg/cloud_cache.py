"""Persist only the historical pilot's known paths in private Cloud Storage."""

import os
from functools import lru_cache
from pathlib import Path

ROOT = Path("data/wn3")
PREFIX = "wn3pg/pilot-v1/"
BUCKET = "wn3-forecast-518402-ridgecast-wn3"


def enabled():
    return os.getenv("CLOUD_RUN_JOB") == "wn3pg-pilot"


@lru_cache
def bucket():
    from google.cloud import storage

    return storage.Client(project="wn3-forecast-518402").bucket(BUCKET)


def key(path):
    relative = path.relative_to(ROOT)
    if ".." in relative.parts or path.suffix not in {".npz", ".json"}:
        raise ValueError("Unexpected pilot output")
    return PREFIX + relative.as_posix()


def restore(slots, fields):
    if not enabled():
        return
    os.umask(0o077)
    objects = {b.name: b for b in bucket().list_blobs(prefix=PREFIX)}
    count = 0
    for sample in slots.values():
        paths = (
            [sample]
            if key(sample) in objects
            else [sample.with_suffix(".fields") / (name + ".npz") for name in fields]
        )
        for path in paths:
            blob = objects.get(key(path))
            if blob is None:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".part")
            blob.download_to_filename(str(tmp), if_generation_match=blob.generation)
            tmp.replace(path)
            count += 1
    print(f"Restored {count} cached files from private storage", flush=True)


def save(path):
    if not enabled():
        return
    from google.api_core.exceptions import PreconditionFailed

    blob = bucket().blob(key(path))
    try:
        blob.upload_from_filename(str(path), if_generation_match=0)
    except PreconditionFailed:
        if blob.download_as_bytes() != path.read_bytes():
            raise RuntimeError(f"Conflicting pilot checkpoint {path.name}") from None


def refresh_source():
    """Use the Ridgecast reader grant when mounted. Output uses worker ADC only."""
    from google.auth.transport.requests import Request
    from datetime import UTC

    grant = os.getenv("WN_USER_GRANT")
    if grant:
        import json
        from google.oauth2.credentials import Credentials

        info = json.loads(Path(grant).read_text())
        if info.get("type") != "authorized_user":
            raise ValueError("Expected a personal WeatherNext grant")
        source = Credentials.from_authorized_user_info(
            {k: info[k] for k in ("client_id", "client_secret", "refresh_token")},
            scopes=["https://www.googleapis.com/auth/devstorage.read_only"],
        )
    else:
        import google.auth

        source, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
    source.refresh(Request())
    return {"token": source.token, "expires_at": source.expiry.replace(tzinfo=UTC)}
