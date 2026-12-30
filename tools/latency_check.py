"""Measure real cached forecast and route HTTP latency without changing engine scores."""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient

os.environ["ARRAKIS_API_MODE"] = "real"
from api.main import app  # noqa: E402
from api.real import state  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repetitions", type=int, default=20)
    args = parser.parse_args()
    if args.repetitions < 2:
        raise ValueError("at least two repetitions are required")
    data = state()
    route = data["routes"]["entries"][0]
    day = route["issue_date"]
    paths = {"forecast": f"/forecast?date={day}&lat={data['replay']['latitude'][0]}&lon={data['replay']['longitude'][0]}",
             "route": f"/route?date={day}&depot={route['depot']}&village_id={route['village_id']}"}
    with TestClient(app) as client:
        for name, path in paths.items():
            samples = []
            for _ in range(args.repetitions):
                start = time.perf_counter()
                response = client.get(path)
                samples.append((time.perf_counter() - start) * 1000)
                if response.status_code != 200:
                    raise RuntimeError(f"{name}: {response.status_code} {response.text}")
            print(f"{name}: p50={np.percentile(samples, 50):.1f} ms, "
                  f"p95={np.percentile(samples, 95):.1f} ms (n={len(samples)})")


if __name__ == "__main__":
    main()
