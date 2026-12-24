"""Verify and freeze the public ScreenLeak sample without running upstream code."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from urllib.request import urlopen

import cv2

from run_webpii import PROJECT, manifest

REV = "8c531ce9811921266c61e36e75d0f7ae144c5e0e"
TREE = "5b169db4054590b938323e055c206e4092d8117def12fd247f6b3bea4c380b40"
ROOT = PROJECT / "data" / "screenleak"
PREFIX = "image/corpus/sample/"
LABELS = {"private_phone": "phone", "private_email": "email"}
DIGEST = "35f878c54c17c83f8469cd50625fe3ea51a89c36296727b6e8db88ac57f2b143"


def fetch():
    ROOT.mkdir(parents=True, exist_ok=True)
    tree = ROOT / "tree.json"
    if not tree.exists():
        url = f"https://api.github.com/repos/screenpipe/screenleak/git/trees/{REV}?recursive=1"
        with urlopen(url, timeout=45) as response:
            tree.write_bytes(response.read())
    files = {f["path"]: f["sha"] for f in json.loads(tree.read_bytes())["tree"]
             if f["type"] == "blob" and f["path"].startswith(PREFIX)}
    if hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest() != TREE:
        raise ValueError("Unexpected public sample inventory")

    def verify(path):
        dest = ROOT / path.removeprefix(PREFIX)
        if dest.exists():
            data = dest.read_bytes()
        else:
            url = f"https://raw.githubusercontent.com/screenpipe/screenleak/{REV}/{path}"
            with urlopen(url, timeout=45) as response:
                data = response.read()
        if hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != files[path]:
            raise ValueError(f"Git blob mismatch for {dest.name}")
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(verify, files))


def convert(item):
    width, height = item["width_px"], item["height_px"]
    targets, ignore = [], []
    for span in item["spans"]:
        x, y, w, h = span["bbox"]
        if not (0 <= x < x + w <= width and 0 <= y < y + h <= height):
            raise ValueError(f"Invalid box in {item['id']}")
        category = LABELS.get(span["label"])
        group = targets if category else ignore
        group.append(dict(category=category or span["label"], element="span",
                          box=[x, y, x + w, y + h]))
    return dict(id=item["id"], app=item["app"], template=item["template"],
                path=item["image_path"].removeprefix("corpus/sample/"),
                width=width, height=height, targets=targets, ignore=ignore,
                group="positive" if targets else "unsupported" if ignore else "clean")


def prepare():
    fetch()
    seen = {r["pixel_sha256"] for r in manifest().values()}
    rows = []
    for line in (ROOT / "annotations_sample.jsonl").read_bytes().splitlines():
        row = convert(json.loads(line))
        image = cv2.imread(str(ROOT / row["path"]))
        if image is None or image.shape[:2] != (row["height"], row["width"]):
            raise ValueError("Image dimensions disagree with annotations")
        digest = hashlib.sha256(image).hexdigest()
        if digest in seen:
            raise ValueError("Duplicate or WebPII overlap")
        seen.add(digest)
        rows.append(dict(row, pixel_sha256=digest))
    data = json.dumps(rows, sort_keys=True).encode()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Selection differs from the frozen sample")
    print(hashlib.sha256(data).hexdigest(), Counter(r["group"] for r in rows))
    print(Counter(t["category"] for r in rows for t in r["targets"] + r["ignore"]))
    path = ROOT / "manifest.json"
    if path.exists() and path.read_bytes() != data:
        raise ValueError("Existing manifest differs")
    path.write_bytes(data)


if __name__ == "__main__":
    prepare()
