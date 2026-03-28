#!/usr/bin/env python3
"""
Run KiKKO Ramen batch simulation tests and report results.

Usage:
    RETELL_API_KEY=key_xxx python retell/kikko/run_kikko_tests.py
    RETELL_API_KEY=key_xxx python retell/kikko/run_kikko_tests.py --quick  # P0 only (first 8)
"""

import os
import sys
import json
import time
import argparse
import requests

RETELL_API = "https://api.retellai.com"
RETELL_API_KEY = os.environ.get("RETELL_API_KEY", "")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

HEADERS = {"Authorization": f"Bearer {RETELL_API_KEY}", "Content-Type": "application/json"}

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TEST_IDS_FILE = os.path.join(SCRIPT_DIR, "kikko_test_case_ids.json")
AGENT_ID = "agent_2cbe489a75680590605107a616"


def send_telegram(message: str):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    requests.post(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
        json={"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"},
    )


def run_batch(test_ids):
    print(f"\nRunning batch test with {len(test_ids)} test cases...")
    r = requests.post(f"{RETELL_API}/create-batch-test", headers=HEADERS, json={
        "test_case_definition_ids": test_ids,
        "response_engine": {
            "type": "conversation-flow",
            "conversation_flow_id": "conversation_flow_0ad758d87c26",
        },
    })
    if r.status_code not in (200, 201):
        print(f"Failed: {r.status_code} {r.text[:200]}")
        return None
    batch_id = r.json().get("test_case_batch_job_id", "")
    print(f"Batch ID: {batch_id}")
    return batch_id


def wait_for_results(batch_id, timeout=600, poll=15):
    print(f"Waiting for results (timeout: {timeout}s)...")
    start = time.time()
    while time.time() - start < timeout:
        r = requests.get(f"{RETELL_API}/get-batch-test/{batch_id}", headers=HEADERS)
        if r.status_code != 200:
            time.sleep(poll)
            continue
        data = r.json()
        status = data.get("status")
        done = data.get("pass_count", 0) + data.get("fail_count", 0) + data.get("error_count", 0)
        total = data.get("total_count", 0)
        elapsed = int(time.time() - start)
        print(f"  [{elapsed}s] {status} — {done}/{total}")
        if status == "complete":
            return data
        time.sleep(poll)
    print("Timeout!")
    return None


def get_test_runs(batch_id):
    r = requests.get(f"{RETELL_API}/list-test-runs/{batch_id}", headers=HEADERS)
    return r.json() if r.status_code == 200 else []


def format_results(batch_data, runs):
    p = batch_data.get("pass_count", 0)
    f = batch_data.get("fail_count", 0)
    e = batch_data.get("error_count", 0)
    t = batch_data.get("total_count", 0)
    pct = int(p / t * 100) if t else 0

    header = f"<b>KiKKO Ramen AI Test Results</b>\n✅ {p} PASS | ❌ {f} FAIL | ⚠️ {e} ERROR | {pct}%\n"
    lines = [header]

    for run in runs:
        name = run.get("test_case_definition_name", "?")
        status = run.get("status", "?")
        icon = "✅" if status == "pass" else ("❌" if status == "fail" else "⚠️")
        lines.append(f"{icon} {name}")
        if status != "pass":
            explanation = run.get("result_explanation", "")[:150]
            if explanation:
                lines.append(f"   ↳ {explanation}")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="Run P0 tests only (first 8)")
    args = parser.parse_args()

    if not RETELL_API_KEY:
        print("ERROR: Set RETELL_API_KEY")
        sys.exit(1)

    with open(TEST_IDS_FILE) as f:
        data = json.load(f)
    test_ids = data["test_case_ids"]

    if args.quick:
        test_ids = test_ids[:8]
        print(f"Quick mode: running {len(test_ids)} P0 tests")
    else:
        print(f"Full mode: running {len(test_ids)} tests")

    batch_id = run_batch(test_ids)
    if not batch_id:
        sys.exit(1)

    # Save batch ID
    with open(os.path.join(SCRIPT_DIR, "kikko_batch_test_id.json"), "w") as f:
        json.dump({"batch_id": batch_id, "test_count": len(test_ids)}, f, indent=2)

    results = wait_for_results(batch_id)
    if not results:
        sys.exit(1)

    runs = get_test_runs(batch_id)
    report = format_results(results, runs)

    print(f"\n{'='*50}")
    print(report)

    send_telegram(report)
    print("\nDone!")


if __name__ == "__main__":
    main()
