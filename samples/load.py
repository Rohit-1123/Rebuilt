"""Fill an account with a drawn sample vehicle. With the app running, from api/:

    uv run python ../samples/load.py EMAIL PASSWORD [API address]
"""
import json
import sys
import time
from pathlib import Path

import httpx

SAMPLES = Path(__file__).resolve().parent


def main(email: str, password: str, base: str = "http://127.0.0.1:8000") -> None:
    truth = json.loads((SAMPLES / "truth.json").read_text())
    client = httpx.Client(base_url=f"{base}/api/v1", timeout=60)

    def call(method: str, path: str, **kwargs):
        response = client.request(method, path, **kwargs)
        if response.is_error:
            sys.exit(f"{path}: {response.json().get('detail', response.status_code)}")
        return response.json() if response.content else None

    call("POST", "/auth/login", json={"email": email, "password": password})
    car = call("POST", "/vehicles", json={"plate": "TEST 1234", "make": "Sample", "model": "Hatchback", "year": 2022})
    pickup = None
    for kind in ("pickup", "return"):
        made = call("POST", "/inspections",
                    json={"vehicle_id": car["id"], "kind": kind, "pickup_id": pickup and pickup["id"]})
        for angle in ("front", "back", "left", "right"):
            photo = (SAMPLES / kind / f"{angle}.jpg").read_bytes()
            state = call("PUT", f"/inspections/{made['id']}/photos/{angle}", files={"file": photo},
                         params={"force": True})
            photo_id = next(p["id"] for p in state["photos"] if p["angle"] == angle)
            for damage in truth[f"{kind}/{angle}"]:
                call("POST", f"/photos/{photo_id}/findings",
                     json={"damage_type": damage["damage_type"], "polygon": damage["polygon"]})
        while any(p["detection_status"] == "queued" for p in state["photos"]):
            time.sleep(0.5)
            state = call("GET", f"/inspections/{made['id']}")
        call("POST", f"/inspections/{made['id']}/complete")
        pickup = pickup or made
    call("POST", f"/inspections/{made['id']}/comparison")
    print("Added vehicle TEST 1234 with a pickup, a return and their comparison.")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:4])
