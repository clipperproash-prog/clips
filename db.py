import os
import json
import psycopg2
from psycopg2.extras import RealDictCursor

DB_URL = os.environ.get("DATABASE_URL")

def conn():
    c = psycopg2.connect(DB_URL)
    c.autocommit = True
    return c

def init_db():
    with conn() as c, c.cursor() as cur:
        cur.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            account TEXT PRIMARY KEY,
            session_json JSONB,
            current_index INT DEFAULT 0,
            total_clips INT DEFAULT 36,
            status TEXT DEFAULT 'pending',
            last_posted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
        """)

def upsert_account(account, session_json, total_clips):
    with conn() as c, c.cursor() as cur:
        cur.execute("""
            INSERT INTO accounts (account, session_json, total_clips, status)
            VALUES (%s, %s, %s, 'pending')
            ON CONFLICT (account) DO UPDATE
              SET session_json = EXCLUDED.session_json,
                  status = 'pending'
        """, (account, json.dumps(session_json), total_clips))

def pick_next_account():
    with conn() as c, c.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT account, session_json, current_index, total_clips
            FROM accounts
            WHERE status = 'pending' AND current_index < total_clips
            ORDER BY last_posted_at ASC NULLS FIRST
            LIMIT 1
        """)
        return cur.fetchone()

def advance_account(account, new_index, total_clips):
    done = new_index >= total_clips
    with conn() as c, c.cursor() as cur:
        cur.execute("""
            UPDATE accounts
            SET current_index = %s,
                last_posted_at = NOW(),
                status = %s
            WHERE account = %s
        """, (new_index, 'done' if done else 'pending', account))
    return done

def list_accounts():
    with conn() as c, c.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT account, current_index, total_clips, status, last_posted_at
            FROM accounts ORDER BY created_at
        """)
        return cur.fetchall()