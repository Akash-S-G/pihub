import json
from collections import Counter

with open("phet_catalog/raw_metadata.json") as f:
    data = json.load(f)

counter = Counter()

def walk(obj):
    if isinstance(obj, dict):

        if "legacyType" in obj:
            counter[obj["legacyType"]] += 1

        for v in obj.values():
            walk(v)

    elif isinstance(obj, list):
        for item in obj:
            walk(item)

walk(data)

print(counter)