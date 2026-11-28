"""GRIT team only, run on this laptop: list reports where a staff member was named.
Names are stored encrypted; this decrypts them with the key in .env.
    .venv/bin/python show_names.py"""
import sqlite3

from app import crypto
from app.config import DB_PATH

con = sqlite3.connect(DB_PATH)
rows = con.execute("SELECT ref, created_at, service, area, place, staff_role, staff_name_enc FROM reports "
                   "WHERE staff_name_enc != '' ORDER BY created_at DESC").fetchall()
for ref, day, service, area, place, role, enc in rows:
    print(f"{ref:8} {day}  {service}/{area} {place or ''}  {role}: {crypto.decrypt_text(enc)}")
print(f"{len(rows)} report(s) with a staff name")
