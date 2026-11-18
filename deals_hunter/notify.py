"""Alert channels. Each one is used only when its environment variables are present.

Telegram       TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID
GitHub issue   GITHUB_TOKEN + GITHUB_REPOSITORY (automatic inside GitHub Actions)
"""
from __future__ import annotations

import os

import requests

from .deals import cop
from .models import Deal


def format_deal(deal: Deal) -> str:
    o = deal.offer
    tag = "✅ Verificada" if deal.verified else "⚠️ Sin verificar"
    lines = [f"{tag} · {o.store_name}", o.title, f"{cop(o.price)}"]
    lines += [f"• {r}" for r in deal.reasons]
    if o.note:
        lines.append(f"• {o.note}")
    lines.append(o.url)
    return "\n".join(lines)


def send(deals: list[Deal]) -> list[str]:
    """Send alerts through every configured channel. Returns the channels used."""
    if not deals:
        return []
    used = []
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat:
        _telegram(token, chat, deals)
        used.append("telegram")
    gh_token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if gh_token and repo:
        _github_issue(gh_token, repo, deals)
        used.append("github-issue")
    return used


def telegram_text(text: str) -> bool:
    """Send one HTML-formatted message (split if too long). False if not configured."""
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return False
    chunks, chunk = [], ""
    for line in text.splitlines():
        if chunk and len(chunk) + len(line) + 1 > 3900:   # Telegram limit is 4096
            chunks.append(chunk)
            chunk = ""
        chunk += line + "\n"
    if chunk:
        chunks.append(chunk)
    for part in chunks:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": part, "parse_mode": "HTML",
                  "disable_web_page_preview": True},
            timeout=30,
        )
        resp.raise_for_status()
    return True


def _telegram(token: str, chat: str, deals: list[Deal]) -> None:
    for deal in deals[:20]:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": "🔥 Deals Hunter\n" + format_deal(deal)},
            timeout=30,
        )
        resp.raise_for_status()


def _github_issue(token: str, repo: str, deals: list[Deal]) -> None:
    verified = sum(d.verified for d in deals)
    title = f"🔥 {len(deals)} oferta(s) nueva(s)" + (f" · {verified} verificada(s)" if verified else "")
    body = "\n\n---\n\n".join(format_deal(d).replace("\n", "  \n") for d in deals)
    resp = requests.post(
        f"https://api.github.com/repos/{repo}/issues",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        # Assigning the owner makes GitHub notify them even if they don't watch the repo.
        json={"title": title, "body": body, "labels": ["deal"], "assignees": [repo.split("/")[0]]},
        timeout=30,
    )
    resp.raise_for_status()
