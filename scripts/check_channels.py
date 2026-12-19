#!/usr/bin/env python3
"""Check IPTV HLS playlist URLs and email a report when any are unavailable."""

from __future__ import annotations

import argparse
import concurrent.futures
import http.client
import ipaddress
import os
import smtplib
import socket
import ssl
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path
from urllib.parse import urlsplit

TIMEOUT_SECONDS = 15
MAX_WORKERS = 10
MAX_PLAYLIST_BYTES = 64 * 1024
USER_AGENT = "My-Playlist-channel-monitor/1.0"


class CheckError(Exception):
    """A playlist entry cannot be safely checked."""


@dataclass(frozen=True)
class Channel:
    name: str
    url: str


def _validate_public_url(url: str) -> None:
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as exc:
        raise CheckError("malformed URL") from exc

    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise CheckError("URL must use HTTP or HTTPS and include a hostname")
    if parsed.username is not None or parsed.password is not None:
        raise CheckError("URLs containing credentials are not checked")

    port = port or (443 if parsed.scheme == "https" else 80)
    try:
        addresses = socket.getaddrinfo(
            parsed.hostname, port, type=socket.SOCK_STREAM
        )
    except OSError as exc:
        raise CheckError("hostname could not be resolved") from exc

    if not addresses:
        raise CheckError("hostname did not resolve")
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address[4][0].split("%", 1)[0])
        except ValueError as exc:
            raise CheckError("hostname resolved to an invalid address") from exc
        if not ip.is_global:
            raise CheckError("hostname does not resolve exclusively to public addresses")


class PublicRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def parse_playlist(path: Path) -> list[Channel]:
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if not any(line.strip() == "#EXTM3U" for line in lines[:5]):
        raise ValueError("missing #EXTM3U header")

    channels: list[Channel] = []
    pending_name: str | None = None

    for line_number, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if line.startswith("#EXTINF:"):
            if pending_name is not None:
                raise ValueError(f"channel entry before line {line_number} has no URL")
            _, separator, title = line.partition(",")
            name = title.strip() if separator else ""
            pending_name = "".join(char for char in name if char.isprintable())
        elif line and not line.startswith("#") and pending_name is not None:
            channels.append(Channel(pending_name or f"Channel {len(channels) + 1}", line))
            pending_name = None

    if pending_name is not None:
        raise ValueError("last channel entry has no URL")
    if not channels:
        raise ValueError("no channel entries found")
    return channels


def check_channel(channel: Channel) -> tuple[Channel, str | None]:
    try:
        _validate_public_url(channel.url)
        request = urllib.request.Request(
            channel.url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/vnd.apple.mpegurl, application/x-mpegURL, */*",
            },
        )
        opener = urllib.request.build_opener(PublicRedirectHandler())
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            if not 200 <= response.status < 300:
                return channel, f"HTTP {response.status}"
            body = response.read(MAX_PLAYLIST_BYTES)
        if not body.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"#EXTM3U"):
            return channel, "response is not a valid HLS playlist"
        return channel, None
    except urllib.error.HTTPError as exc:
        return channel, f"HTTP {exc.code}"
    except CheckError as exc:
        return channel, str(exc)
    except (urllib.error.URLError, TimeoutError, socket.timeout, OSError, http.client.HTTPException):
        return channel, "connection failed or timed out"


def _email_address(value: str, secret_name: str) -> str:
    address = value.strip()
    if not address or "\n" in address or "\r" in address or parseaddr(address)[1] != address:
        raise RuntimeError(f"{secret_name} must contain one email address")
    return address


def send_alert(failures: list[tuple[Channel, str]], total: int) -> None:
    sender_value = os.environ.get("GMAIL_USER", "")
    password = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "")
    recipient_value = os.environ.get("ALERT_EMAIL", "")
    if not sender_value or not password or not recipient_value:
        raise RuntimeError(
            "Set the GMAIL_USER, GMAIL_APP_PASSWORD, and ALERT_EMAIL Actions secrets "
            "to enable outage emails"
        )

    sender = _email_address(sender_value, "GMAIL_USER")
    recipient = _email_address(recipient_value, "ALERT_EMAIL")
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    message = EmailMessage()
    message["Subject"] = f"IPTV channel outage: {len(failures)} of {total} offline"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
        f"Channel check at {timestamp} found {len(failures)} offline "
        f"out of {total}:\n\n"
        + "\n".join(f"- {channel.name}: {reason}" for channel, reason in failures)
        + "\n\nThis check tests that each URL returns an HTTP response containing "
        "a valid HLS playlist from a GitHub Actions runner."
    )

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30, context=context) as smtp:
        smtp.login(sender, password)
        smtp.send_message(message)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--playlist", type=Path, default=Path("iptv.m3u"))
    args = parser.parse_args()

    try:
        channels = parse_playlist(args.playlist)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"Unable to read playlist: {exc}", file=sys.stderr)
        return 2

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=min(MAX_WORKERS, len(channels))
    ) as executor:
        results = list(executor.map(check_channel, channels))

    failures = [(channel, reason) for channel, reason in results if reason is not None]
    print(f"Checked {len(channels)} channels; {len(failures)} offline.")
    if not failures:
        return 0

    for channel, reason in failures:
        print(f"OFFLINE: {channel.name}: {reason}")

    try:
        send_alert(failures, len(channels))
    except (OSError, RuntimeError, smtplib.SMTPException) as exc:
        print(f"Unable to send outage email: {exc}", file=sys.stderr)
        return 1
    print("Outage email sent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
