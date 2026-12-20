#!/usr/bin/env python3
import os
import asyncio
from pathlib import Path
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, ConversationHandler,
    MessageHandler, filters, ContextTypes
)
from instagrapi import Client
from instagrapi.exceptions import TwoFactorRequired, ChallengeRequired
import db

ALLOWED_ID = int(os.environ["TG_ALLOWED_USER_ID"])
CLIPS_DIR = Path(__file__).parent / "clips"
TOTAL_CLIPS = len([
    p for p in CLIPS_DIR.iterdir() if p.suffix.lower() in {".mp4", ".mov", ".m4v"}
])

ASK_PASS, ASK_2FA = range(2)

def is_allowed(update):
    return update.effective_user.id == ALLOWED_ID

async def cmd_start(update, ctx):
    if not is_allowed(update): return
    await update.message.reply_text(
        "Commands:\n"
        "/login <account> — add or re-login an account\n"
        "/status — show all accounts\n"
        "/pause <account> — pause an account\n"
        "/resume <account> — resume an account"
    )

async def cmd_status(update, ctx):
    if not is_allowed(update): return
    db.init_db()
    rows = db.list_accounts()
    if not rows:
        await update.message.reply_text("No accounts.")
        return
    lines = []
    for r in rows:
        lines.append(
            f"{r['account']}: {r['current_index']}/{r['total_clips']} "
            f"[{r['status']}] last={r['last_posted_at'] or '—'}"
        )
    await update.message.reply_text("\n".join(lines))

async def cmd_login_start(update, ctx):
    if not is_allowed(update): return ConversationHandler.END
    parts = update.message.text.split()
    if len(parts) < 2:
        await update.message.reply_text("Usage: /login <account>")
        return ConversationHandler.END
    ctx.user_data["account"] = parts[1].strip().lower()
    await update.message.reply_text(f"Password for {ctx.user_data['account']}?")
    return ASK_PASS

async def ask_pass(update, ctx):
    ctx.user_data["password"] = update.message.text.strip()
    try: await update.message.delete()
    except Exception: pass
    await update.message.reply_text("Logging in...")
    cl = Client()
    try:
        cl.login(ctx.user_data["account"], ctx.user_data["password"])
    except TwoFactorRequired:
        await update.message.reply_text("2FA code?")
        return ASK_2FA
    except ChallengeRequired:
        await update.message.reply_text(
            "Challenge required. Open Instagram app on this network, verify, then /login again."
        )
        return ConversationHandler.END
    except Exception as e:
        await update.message.reply_text(f"Login failed: {e}")
        return ConversationHandler.END

    db.init_db()
    db.upsert_account(ctx.user_data["account"], cl.get_settings(), TOTAL_CLIPS)
    await update.message.reply_text(f"✅ {ctx.user_data['account']} logged in (index 0)")
    return ConversationHandler.END

async def ask_2fa(update, ctx):
    code = update.message.text.strip()
    try: await update.message.delete()
    except Exception: pass
    cl = Client()
    try:
        cl.login(ctx.user_data["account"], ctx.user_data["password"], verification_code=code)
    except Exception as e:
        await update.message.reply_text(f"2FA failed: {e}")
        return ConversationHandler.END

    db.init_db()
    db.upsert_account(ctx.user_data["account"], cl.get_settings(), TOTAL_CLIPS)
    await update.message.reply_text(f"✅ {ctx.user_data['account']} logged in (index 0)")
    return ConversationHandler.END

async def cmd_pause(update, ctx):
    if not is_allowed(update): return
    parts = update.message.text.split()
    if len(parts) < 2:
        await update.message.reply_text("Usage: /pause <account>")
        return
    with db.conn() as c, c.cursor() as cur:
        cur.execute("UPDATE accounts SET status='paused' WHERE account=%s", (parts[1],))
    await update.message.reply_text(f"Paused {parts[1]}")

async def cmd_resume(update, ctx):
    if not is_allowed(update): return
    parts = update.message.text.split()
    if len(parts) < 2:
        await update.message.reply_text("Usage: /resume <account>")
        return
    with db.conn() as c, c.cursor() as cur:
        cur.execute("UPDATE accounts SET status='pending' WHERE account=%s AND status='paused'", (parts[1],))
    await update.message.reply_text(f"Resumed {parts[1]}")

def main():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    app = Application.builder().token(os.environ["TG_BOT_TOKEN"]).build()
    conv = ConversationHandler(
        entry_points=[CommandHandler("login", cmd_login_start)],
        states={
            ASK_PASS: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_pass)],
            ASK_2FA: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_2fa)],
        },
        fallbacks=[CommandHandler("cancel", lambda u, c: ConversationHandler.END)],
    )
    app.add_handler(conv)
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("pause", cmd_pause))
    app.add_handler(CommandHandler("resume", cmd_resume))
    print("[bot] started", flush=True)
    app.run_polling(close_loop=False)

if __name__ == "__main__":
    main()