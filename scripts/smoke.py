"""Container smoke test; runs inside the Compose tester service."""

import json
import os
from urllib.request import Request, urlopen


def post(path, payload):
    request = Request(os.environ["API_URL"] + path, data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=5) as response:
        return json.loads(response.read())


first = post("/answer", {"question": "Tulsi"})
assert first["status"] == "complete", first
assert len(first["claims"]) == 3, first
assert all(claim["citation"]["locator"] for claim in first["claims"]), first
second = post("/answer", {"question": "Tulsi"})
assert second["cache_hit"] is True, second
unknown = post("/answer", {"question": "Unknown herb"})
assert unknown["status"] == "abstain", unknown
print("Compose smoke test passed: three cited workers, cache hit, and abstention behavior verified.")
