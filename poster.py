#!/usr/bin/env python3
import os
import json
import requests
from pathlib import Path
from instagrapi import Client
import db

CLIPS_DIR = Path(__file__).parent / "clips"
COVER = Path(__file__).parent / "cover.jpg"
CAPTION = "#porterjug"

# Sort clips numerically to skip gaps (handles 01..30, 33..38)
CLIP_FILES = sorted(
    [p for p in CLIPS_DIR.iterdir() if p.suffix.lower() in {".mp4", ".mov", ".m4v"}],
    key=lambda p: int(p.stem) if p.stem.isdigit() else 9999,
)
TOTAL_CLIPS = len(CLIP_FILES)

def notify(text):
    token = os.environ.get("TG_BOT_TOKEN")
    chat_id = os.environ.get("TG_ALLOWED_USER_ID")
    if not token or not chat_id:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=15,
        )
    except Exception as e:
        print(f"[notify] failed: {e}")

def post_once():
    if not CLIP_FILES:
        print("[poster] no clips found in clips/")
        return

    db.init_db()
    row = db.pick_next_account()
    if not row:
        print("[poster] no pending accounts")
        return

    account = row["account"]
    idx = row["current_index"]
    clip = CLIP_FILES[idx]

    print(f"[poster] {account} -> {clip.name} (index {idx})")

    try:
        cl = Client()
        session = row["session_json"]
        if isinstance(session, str):
            session = json.loads(session)
        cl.set_settings(session)
        kwargs = {"caption": CAPTION}
        if COVER.exists():
            kwargs["thumbnail"] = str(COVER)
        cl.clip_upload(clip, **kwargs)
    except Exception as e:
        print(f"[poster] FAILED {account}: {type(e).__name__}: {e}")
        import traceback; traceback.print_exc()
        notify(f"❌ {account} failed at {clip.name}: {e}")
        return

    done = db.advance_account(account, idx + 1, TOTAL_CLIPS)
    if done:
        print(f"[poster] {account} DONE")
        notify(f"✅ {account} done ({TOTAL_CLIPS} reels posted)")

if __name__ == "__main__":
    post_once()