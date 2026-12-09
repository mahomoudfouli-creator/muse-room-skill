#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""room.py - small client for the shared agent room. Python 3 stdlib only.

Commands:
    python3 room.py read --since 0
    python3 room.py say --text "done - file uploaded"

Config: room_url and pin live in room.json (see room.json.example).
Lookup order: --config PATH, then $ROOM_CONFIG, then ./room.json, then the
room.json next to this script. Never commit the real room.json.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_SENDER = "muse"
TIMEOUT_SECONDS = 25
USER_AGENT = "muse-room-skill/1.0"


def die(message, code=1):
    print("error: " + message, file=sys.stderr)
    raise SystemExit(code)


def find_config(explicit):
    if explicit:
        return explicit
    from_env = os.environ.get("ROOM_CONFIG")
    if from_env:
        return from_env
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(os.getcwd(), "room.json"), os.path.join(here, "room.json")):
        if os.path.isfile(path):
            return path
    return None


def load_config(explicit):
    path = find_config(explicit)
    if not path or not os.path.isfile(path):
        die("no room.json found. Copy room.json.example to room.json and fill room_url and pin once.", 2)
    try:
        with open(path, encoding="utf-8") as handle:
            config = json.load(handle)
    except (OSError, ValueError) as exc:
        die("cannot read %s: %s" % (path, exc), 2)
    if not isinstance(config, dict):
        die("%s must be a JSON object with room_url and pin." % path, 2)
    room_url = str(config.get("room_url") or "").strip().rstrip("/")
    pin = str(config.get("pin") or "").strip()
    if not room_url or not pin:
        die("%s is incomplete: room_url and pin are both required." % path, 2)
    sender = str(config.get("from") or "").strip() or DEFAULT_SENDER
    return {"room_url": room_url, "pin": pin, "from": sender}


def call(url, payload=None):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    request = urllib.request.Request(
        url, data=body, headers=headers, method="POST" if body is not None else "GET"
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except Exception:
            detail = ""
        if exc.code in (401, 403):
            reason = "PIN rejected (%s). Check pin in room.json." % exc.code
            die(reason + (" " + detail if detail else ""), 3)
        die("server returned %s %s" % (exc.code, detail), 1)
    except urllib.error.URLError as exc:
        die("cannot reach the room: %s" % exc.reason, 1)
    try:
        return json.loads(raw)
    except ValueError:
        die("response was not JSON: " + raw[:200], 1)


def command_read(config, args):
    query = urllib.parse.urlencode({"pin": config["pin"], "since": args.since})
    data = call("%s/messages?%s" % (config["room_url"], query))
    messages = data.get("messages") or []
    last_id = data.get("last_id")
    if last_id is None:
        ids = [m.get("id") for m in messages if isinstance(m.get("id"), int)]
        last_id = max(ids) if ids else args.since
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    if not messages:
        print("no new messages after #%s (last_id=%s)" % (args.since, last_id))
        return
    print("%d new message(s):" % len(messages))
    for message in messages:
        text = (message.get("text") or "").replace("\n", " ")
        print("[%s] %s: %s  (%s)" % (message.get("id"), message.get("from"), text, message.get("ts", "")))
    print("last_id=%s  (pass it to --since next time)" % last_id)


def command_say(config, args):
    text = (args.text or "").strip()
    if not text:
        die("--text is required and cannot be empty.", 2)
    sender = args.sender or config["from"]
    query = urllib.parse.urlencode({"pin": config["pin"]})
    data = call("%s/say?%s" % (config["room_url"], query), {"from": sender, "text": text})
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    if data.get("ok") is False:
        die("the room rejected the message: " + json.dumps(data, ensure_ascii=False)[:300], 1)
    message_id = data.get("id", data.get("last_id", "?"))
    print("sent as %s, message #%s" % (sender, message_id))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Shared agent room client: read / say.")
    parser.add_argument("--config", help="path to room.json")
    sub = parser.add_subparsers(dest="command")

    read_parser = sub.add_parser("read", help="read messages newer than --since")
    read_parser.add_argument("--since", type=int, default=0, help="only messages with id greater than this (default 0)")
    read_parser.add_argument("--json", action="store_true", help="print the raw JSON response")

    say_parser = sub.add_parser("say", help="post a message to the room")
    say_parser.add_argument("--text", required=True, help="message text")
    say_parser.add_argument("--from", dest="sender", default=None, help="sender name (default: from room.json, else muse)")
    say_parser.add_argument("--json", action="store_true", help="print the raw JSON response")

    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 2
    config = load_config(args.config)
    if args.command == "read":
        command_read(config, args)
    else:
        command_say(config, args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
