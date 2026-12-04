"""Download the Delhi input rasters that are too large for git (improvement #15).

The files are attached to a GitHub Release of this repository. Each one is
checked against its SHA-256; files already present and correct are skipped.

Usage:
    .venv311/Scripts/python.exe scripts/download_data.py
    .venv311/Scripts/python.exe scripts/download_data.py --base-url https://example.org/canopyai-data

The base URL can also be set with CANOPY_DATA_URL (for example a mirror on
Google Drive or another host that serves the files by name).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RELEASE_TAG = "data-v1"
DEFAULT_BASE_URL = f"https://github.com/sprakash2006/canopyEquity/releases/download/{RELEASE_TAG}"

# name: (size in bytes, sha256)
FILES = {
    "13-band_satellite.tif": (244350596, "42e6ddefe7e53856d0f3e5140f575316cf4d49fd4f212436c1c07cb5f05363a5"),
    "mcd_ndvi_2022_2023.tif": (63295506, "febc21507289bd9dcfe74cd5a5c7549c1f02fd20c50a3ce4e8008ea5661b317b"),
    "mcd_lst_2022_2023.tif": (5148885, "f04bbf292a240166fce5625a0289e6cd6c044aeeef28b74f513851ec1ef6e306"),
    "mcd_worldcover_4cls.tif": (1184710, "adc107de7f8f13bd1bc3834ef195a8df9734c19758ec2860c82194520b664b58"),
    "mcd_vulnerability_score.tif": (110967, "6b6348028170263ffff38e7a1af370ee72fecac977daaa5cea54b7693c8c4d5b"),
    "mcd_rainfall_2022_2023.tif": (1932, "1e68b4b68e77c75c2532a23c1c5bef802d81ccdd9278ecdf8b17908e0ee29cfe"),
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(name: str, base_url: str, size: int, expected: str) -> None:
    target = DATA_DIR / name
    if target.exists() and target.stat().st_size == size and sha256(target) == expected:
        print(f"ok        {name}")
        return
    part = target.with_name(target.name + ".part")
    print(f"download  {name} ({size / 1e6:.1f} MB)")
    with requests.get(f"{base_url.rstrip('/')}/{name}", stream=True, timeout=60,
                      headers={"User-Agent": "CanopyAI-data/1.0"}) as r:
        r.raise_for_status()
        done = 0
        with part.open("wb") as f:
            for block in r.iter_content(1 << 20):
                f.write(block)
                done += len(block)
                print(f"\r          {done / max(size, 1):6.1%}", end="", flush=True)
    print()
    if sha256(part) != expected:
        part.unlink()
        raise RuntimeError(f"{name}: checksum mismatch; the download was discarded")
    part.replace(target)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default=os.getenv("CANOPY_DATA_URL", DEFAULT_BASE_URL))
    args = parser.parse_args()
    DATA_DIR.mkdir(exist_ok=True)
    failed = []
    for name, (size, digest) in FILES.items():
        try:
            fetch(name, args.base_url, size, digest)
        except (requests.RequestException, RuntimeError) as error:
            print(f"failed    {name}: {error}")
            failed.append(name)
    if failed:
        print(f"\n{len(failed)} file(s) missing. Check the release at {args.base_url}")
        return 1
    print("\nAll data files are in data/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
