"""Exercise every local API endpoint against the verified replay bundle."""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

os.environ["ARRAKIS_API_MODE"] = "real"
from api.main import CFG, app  # noqa: E402
from api.real import state  # noqa: E402
from arrakis.integrity.chain import verify  # noqa: E402


def main() -> None:
    bundle = state()
    first = bundle["routes"]["entries"][0]
    day = first["issue_date"]
    lat = float(bundle["replay"]["latitude"][0])
    lon = float(bundle["replay"]["longitude"][0])
    calls = [("GET", "/meta", None, 200),
             ("GET", f"/risk-grid?date={day}", None, 200),
             ("GET", f"/villages?date={day}", None, 200),
             ("GET", f"/forecast?date={day}&lat={lat}&lon={lon}&lead_days=1", None, 200),
             ("GET", f"/route?date={day}&depot={first['depot']}&village_id={first['village_id']}", None, 200),
             ("POST", "/dispatch", {"date": day, "tanker_count": 1}, 200),
             ("GET", "/placement", None, 501),
             ("GET", "/backtest/summary", None, 501),
             ("GET", "/integrity/status", None, 200),
             ("GET", "/integrity/record/1", None, 200),
             ("POST", "/integrity/tamper-demo", {"seq": 1}, 200),
             ("POST", "/mentat/chat", {"message": "Explain the plan"}, 200)]
    with TestClient(app) as client:
        for method, path, body, expected in calls:
            response = client.request(method, path, json=body)
            print(method, path.split("?")[0], response.status_code)
            if response.status_code != expected:
                raise RuntimeError(response.text)
    result = verify(CFG["audit_log"])
    print("audit:", result)
    if not result.ok:
        raise RuntimeError(f"audit chain failed at {result.first_bad_seq}")


if __name__ == "__main__":
    main()
