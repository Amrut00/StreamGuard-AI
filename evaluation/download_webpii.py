"""Fetch only the pinned WebPII test shards and verify their published SHA-256 hashes."""

import hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import requests

REVISION = "cdf0550c6c11b111590a0014295ec7361e734b39"
ROOT = Path(__file__).resolve().parents[1] / "data" / "webpii" / REVISION
BASE = f"https://huggingface.co/datasets/WebPII/webpii/resolve/{REVISION}/data"
SHARDS = {
    "test-00000-of-00002.parquet": "d573da844fede1676aa5ce4490975779b49b7f393392bd3167728803535bc450",
    "test-00001-of-00002.parquet": "af5ff6a50a88bfb0ae86eab792a39edf32d9da17e04cb7f3dd23f7c9bb0d5af6",
}


def verify(path: Path, expected: str):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Checksum mismatch for {path.name}. Check the local file.")


def download(name: str):
    path = ROOT / name
    if path.exists():
        verify(path, SHARDS[name])
        return
    partial = path.with_suffix(".part")
    offset = partial.stat().st_size if partial.exists() else 0
    headers = {"Range": f"bytes={offset}-"} if offset else {}
    with requests.get(f"{BASE}/{name}", stream=True, headers=headers, timeout=(15, 90)) as response:
        if response.status_code not in (200, 206):
            raise RuntimeError(f"{name} returned HTTP {response.status_code}")
        if response.status_code == 206:
            if not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                raise ValueError("Unexpected byte range")
        with partial.open("ab" if response.status_code == 206 else "wb") as file:
            for chunk in response.iter_content(1024 * 1024):
                file.write(chunk)
    verify(partial, SHARDS[name])
    partial.rename(path)
    print(name, path.stat().st_size, "bytes verified")


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(download, SHARDS))
