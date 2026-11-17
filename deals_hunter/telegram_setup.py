"""Interactive Telegram setup: run it yourself in a terminal.

  python -m deals_hunter telegram-setup

It asks for the bot token without echoing it, finds your chat id, sends a test
message, and stores both values as GitHub Actions secrets with the gh CLI.
The token is never printed or written to disk.
"""
from __future__ import annotations

import getpass
import os
import re
import subprocess

import requests

API = "https://api.telegram.org/bot{token}/{method}"


def call(token: str, method: str, **params) -> dict:
    resp = requests.post(API.format(token=token, method=method), json=params, timeout=30)
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram {method} failed: {data.get('description', resp.status_code)}")
    return data["result"]


def find_chat_id(token: str) -> tuple[int, str] | None:
    """Most recent private chat that wrote to the bot."""
    for update in reversed(call(token, "getUpdates")):
        chat = (update.get("message") or {}).get("chat") or {}
        if chat.get("type") == "private":
            return chat["id"], chat.get("first_name") or chat.get("username") or ""
    return None


def send_test(token: str, chat_id: int | str, origin: str) -> None:
    call(token, "sendMessage", chat_id=chat_id,
         text=f"✅ Deals Hunter conectado ({origin}). Aquí llegarán las ofertas verificadas.")


def github_repo(root) -> str | None:
    try:
        url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=root,
                             capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    m = re.search(r"github\.com[:/](.+?)(?:\.git)?$", url)
    return m.group(1) if m else None


def set_secret(repo: str, name: str, value: str) -> bool:
    """gh secret set, as the repo owner's gh account when it is signed in."""
    env = dict(os.environ)
    owner = repo.split("/")[0]
    token = subprocess.run(["gh", "auth", "token", "--user", owner], capture_output=True, text=True)
    if token.returncode == 0 and token.stdout.strip():
        env["GH_TOKEN"] = token.stdout.strip()
    result = subprocess.run(["gh", "secret", "set", name, "--repo", repo],
                            input=value, text=True, capture_output=True, env=env)
    if result.returncode != 0:
        print(f"  ✗ {name}: {result.stderr.strip()}")
    return result.returncode == 0


def run(root) -> int:
    print("Telegram setup for Deals Hunter\n")
    print("1. In Telegram, open @BotFather, send /newbot and follow the steps.")
    print("2. Copy the token it gives you (looks like 123456789:ABC...).\n")
    token = getpass.getpass("Paste the bot token (hidden): ").strip()
    try:
        bot = call(token, "getMe")
    except Exception as exc:
        print(f"✗ That token did not work: {exc}")
        return 1
    print(f"✓ Bot found: @{bot['username']}\n")
    print(f"3. Open https://t.me/{bot['username']} and press START (or send any message).")
    input("   Press Enter here when done... ")

    found = find_chat_id(token)
    if not found:
        print("✗ No message received yet. Send the bot a message and run this again.")
        return 1
    chat_id, name = found
    print(f"✓ Chat found{f' ({name})' if name else ''}: {chat_id}")
    send_test(token, chat_id, "desde tu PC")
    print("✓ Test message sent. Check Telegram.\n")

    repo = github_repo(root)
    if not repo:
        print("No GitHub remote found. Add these repository secrets by hand:")
        print(f"  TELEGRAM_BOT_TOKEN = (the token)\n  TELEGRAM_CHAT_ID   = {chat_id}")
        return 0
    print(f"Saving secrets to GitHub repo {repo}...")
    ok = set_secret(repo, "TELEGRAM_BOT_TOKEN", token) and set_secret(repo, "TELEGRAM_CHAT_ID", str(chat_id))
    if not ok:
        print("Could not save the secrets. Add them in GitHub: Settings → Secrets and variables → Actions.")
        return 1
    print("✓ Secrets saved. GitHub scans will now alert you on Telegram.")
    return 0
