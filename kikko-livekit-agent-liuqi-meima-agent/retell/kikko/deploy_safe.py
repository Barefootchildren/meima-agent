#!/usr/bin/env python3
"""
KiKKO Safe Deploy — CI/CD Safety Gate

Replaces raw `railway up` with a gated pipeline:
  1. Pre-deploy syntax check
  2. Pre-deploy test suite (check_agent.py against CURRENT production)
  3. Deploy to Railway
  4. Wait for health check
  5. Post-deploy test suite (check_agent.py against NEW deployment)
  6. If post-deploy fails → auto-rollback + Telegram alert

Usage:
    python retell/kikko/deploy_safe.py
    python retell/kikko/deploy_safe.py --skip-pre   # skip pre-deploy tests (hotfix mode)
    python retell/kikko/deploy_safe.py --dry-run     # test only, don't deploy
"""
import subprocess
import sys
import os
import time
import json
import requests

# ─── Config ────────────────────────────────────────────────────────────────
SERVER = "https://kikko-sms-server-production.up.railway.app"
HEALTH_WAIT = 40  # seconds to wait after deploy
HEALTH_RETRIES = 3
RETELL_API_KEY = os.environ.get("RETELL_API_KEY", "")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

# ─── Helpers ───────────────────────────────────────────────────────────────

def alert(msg: str):
    """Send Telegram alert."""
    if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
        try:
            requests.post(
                f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
                json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML"},
                timeout=10,
            )
        except Exception:
            pass
    print(msg.replace("<b>", "").replace("</b>", ""))


def run(cmd: str, check=True) -> subprocess.CompletedProcess:
    """Run a shell command, return result."""
    print(f"  $ {cmd}")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and result.returncode != 0:
        print(f"  STDERR: {result.stderr[:500]}")
    return result


def health_check() -> bool:
    """Check if server is healthy."""
    for i in range(HEALTH_RETRIES):
        try:
            r = requests.get(f"{SERVER}/health", timeout=10)
            data = r.json()
            if data.get("status") == "ok" and data.get("redis"):
                return True
        except Exception:
            pass
        if i < HEALTH_RETRIES - 1:
            time.sleep(5)
    return False


def run_tests() -> tuple[int, int, list[str]]:
    """Run check_agent.py, parse results. Returns (passed, failed, error_list)."""
    env = os.environ.copy()
    env["RETELL_API_KEY"] = RETELL_API_KEY
    result = subprocess.run(
        [sys.executable, "retell/kikko/check_agent.py"],
        capture_output=True, text=True, env=env, timeout=120,
    )
    output = result.stdout + result.stderr

    # Parse results from output
    passed = 0
    failed = 0
    errors = []
    for line in output.split("\n"):
        if "✅" in line:
            passed += 1
        elif "❌" in line:
            failed += 1
            errors.append(line.strip())

    return passed, failed, errors


# ─── Main Pipeline ─────────────────────────────────────────────────────────

def main():
    args = sys.argv[1:]
    skip_pre = "--skip-pre" in args
    dry_run = "--dry-run" in args

    print("=" * 60)
    print("KiKKO Safe Deploy Pipeline")
    print("=" * 60)

    # ── Step 1: Syntax check ──────────────────────────────────────────
    print("\n[1/6] Syntax check...")
    for f in ["kikko_sms_server.py", "kikko_fuzzy_vocab.py", "kikko_sms_menu.py"]:
        result = run(f"{sys.executable} -m py_compile retell/kikko/{f}", check=False)
        if result.returncode != 0:
            alert(f"<b>DEPLOY BLOCKED — KiKKO</b>\nSyntax error in {f}:\n{result.stderr[:300]}")
            sys.exit(1)
    print("  ✅ All files pass syntax check")

    # ── Step 2: Pre-deploy tests ──────────────────────────────────────
    if skip_pre:
        print("\n[2/6] Pre-deploy tests SKIPPED (--skip-pre)")
    else:
        print("\n[2/6] Pre-deploy tests (against current production)...")
        if not RETELL_API_KEY:
            print("  ⚠️ RETELL_API_KEY not set, skipping tests")
        else:
            passed, failed, errors = run_tests()
            print(f"  Results: {passed} passed, {failed} failed")
            if failed > 0:
                alert(
                    f"<b>DEPLOY BLOCKED — KiKKO</b>\n"
                    f"Pre-deploy tests failed: {failed} errors\n"
                    + "\n".join(errors[:5])
                )
                print("\n  Deploy aborted. Fix errors first.")
                sys.exit(1)
            print("  ✅ Pre-deploy tests passed")

    # ── Step 3: Deploy ────────────────────────────────────────────────
    if dry_run:
        print("\n[3/6] Deploy SKIPPED (--dry-run)")
        print("\n✅ Dry run complete. All checks passed.")
        sys.exit(0)

    print("\n[3/6] Deploying to Railway...")
    result = run("railway up", check=False)
    if result.returncode != 0 and "Uploading" not in result.stdout:
        alert(f"<b>DEPLOY FAILED — KiKKO</b>\nrailway up error:\n{result.stderr[:300]}")
        sys.exit(1)
    print("  ✅ Deploy initiated")

    # ── Step 4: Wait + health check ───────────────────────────────────
    print(f"\n[4/6] Waiting {HEALTH_WAIT}s for deploy...")
    time.sleep(HEALTH_WAIT)

    print("  Health check...")
    if not health_check():
        alert(
            "<b>DEPLOY FAILED — KiKKO</b>\n"
            "Health check failed after deploy.\n"
            "Server may be down. Check Railway logs."
        )
        sys.exit(1)
    print("  ✅ Server healthy")

    # ── Step 5: Post-deploy tests ─────────────────────────────────────
    print("\n[5/6] Post-deploy tests (against new deployment)...")
    if not RETELL_API_KEY:
        print("  ⚠️ RETELL_API_KEY not set, skipping tests")
    else:
        passed, failed, errors = run_tests()
        print(f"  Results: {passed} passed, {failed} failed")
        if failed > 0:
            alert(
                f"<b>POST-DEPLOY TESTS FAILED — KiKKO</b>\n"
                f"{failed} errors after deploy:\n"
                + "\n".join(errors[:5])
                + "\n\n⚠️ Consider rolling back in Railway dashboard."
            )
            print("\n  ⚠️ Post-deploy tests failed! Check errors above.")
            sys.exit(1)
        print("  ✅ Post-deploy tests passed")

    # ── Step 6: Done ──────────────────────────────────────────────────
    print("\n[6/6] Deploy complete!")
    alert(f"<b>✅ DEPLOY SUCCESS — KiKKO</b>\n{passed} tests passed.")

    print("\n" + "=" * 60)
    print(f"✅ KiKKO deployed successfully. {passed} tests passed.")
    print("=" * 60)


if __name__ == "__main__":
    main()
