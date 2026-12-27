#!/usr/bin/env python3

import json
import requests
from pathlib import Path
from tqdm import tqdm

METADATA_URL = (
    "https://phet.colorado.edu/services/metadata/1.3/"
    "simulations?format=json&summary&includePrototypes"
)

OUT = Path("phet_downloads")
OUT.mkdir(exist_ok=True)

print("Downloading metadata...")

data = requests.get(METADATA_URL).json()

sims = []

for item in data["projects"] if "projects" in data else data:
    try:
        slug = item["name"]

        sims.append({
            "slug": slug,
            "title": slug
        })
    except:
        pass

print(f"Found {len(sims)} simulations")

catalog = []

for sim in tqdm(sims):

    slug = sim["slug"]

    url = (
        f"https://phet.colorado.edu/"
        f"sims/html/{slug}/latest/"
        f"{slug}_en.html"
    )

    try:

        r = requests.get(
            url,
            timeout=60
        )

        if r.status_code != 200:
            continue

        folder = OUT / slug
        folder.mkdir(exist_ok=True)

        with open(
            folder / "index.html",
            "wb"
        ) as f:
            f.write(r.content)

        catalog.append({
            "slug": slug,
            "url": url
        })

        print("OK", slug)

    except Exception as e:
        print("FAIL", slug, e)

with open(
    OUT / "catalog.json",
    "w"
) as f:
    json.dump(
        catalog,
        f,
        indent=2
    )

print("Downloaded:", len(catalog))