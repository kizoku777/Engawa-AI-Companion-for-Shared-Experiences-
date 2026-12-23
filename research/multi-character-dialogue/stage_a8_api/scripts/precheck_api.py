#!/usr/bin/env python3
"""Stage A8-API safe precheck: GET /models and /user/balance (no token-billed generation)."""
from __future__ import annotations
import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
sys.path.insert(0, str(HERE))
import direct_api_a8 as D  # noqa: E402
import budget_guard as BG  # noqa: E402


def get_json(url, key, timeout=25):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}", "Accept": "application/json"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        return e.code, {"error": D.sanitize(e.read().decode("utf-8", errors="replace"), key)}
    except Exception as e:
        return None, {"error": type(e).__name__ + ":" + D.sanitize(str(e), key)}


def main():
    key = D.load_deepseek_api_key()
    models_status, models = get_json("https://api.deepseek.com/models", key)
    bal_status, bal = get_json("https://api.deepseek.com/user/balance", key)
    model_ids = [m.get("id") for m in (models.get("data") or [])] if isinstance(models, dict) else []
    bal_infos = bal.get("balance_infos") if isinstance(bal, dict) else None
    # Do not persist raw account balance numbers in committed artifacts; record availability/sufficiency only.
    out = {
        "schema": "engawa-a8-api-precheck-v1",
        "checked_at_jst": BG.iso_jst(),
        "key_source": "env DEEPSEEK_API_KEY or local existing safe setting (~/.cline/data/secrets.json deepSeekApiKey); key never logged",
        "models_http_status": models_status,
        "available_model_ids": model_ids,
        "balance_http_status": bal_status,
        "balance_is_available": bool(bal.get("is_available")) if isinstance(bal, dict) else False,
        "balance_currencies": [x.get("currency") for x in bal_infos] if isinstance(bal_infos, list) else [],
        "balance_sufficient_for_10jpy_cap": bool(bal.get("is_available")) if isinstance(bal, dict) else False,
        "raw_balance_persisted": False,
        "pricing_source_url": "https://api-docs.deepseek.com/quick_start/pricing/",
        "guard": BG.BudgetGuard().snapshot() if (STAGE / "API_BUDGET_LEDGER.json").exists() else "ledger not created yet",
    }
    (STAGE / "data" / "prechecks.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A8_PRECHECK", json.dumps({"models_http": models_status, "model_ids": model_ids,
                                      "balance_http": bal_status, "balance_available": out["balance_is_available"],
                                      "balance_sufficient": out["balance_sufficient_for_10jpy_cap"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
