import argparse
import getpass
import os
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "schema.sql"


def connect(password):
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"),
        password=password,
        charset="utf8mb4",
    )


def run_schema(conn, reset=False):
    cur = conn.cursor()
    try:
        db_name = os.getenv("DB_NAME", "foodiehub")
        if reset:
            cur.execute(f"DROP DATABASE IF EXISTS `{db_name}`")
            print(f"Dropped existing database `{db_name}`.")

        cur.execute(
            f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
        cur.execute(f"USE `{db_name}`")

        sql = SCHEMA_PATH.read_text(encoding="utf-8")
        statements = [s.strip() for s in sql.split(";") if s.strip()]
        has_hotels = False

        if not reset:
            cur.execute("SHOW TABLES LIKE 'hotels'")
            if cur.fetchone():
                cur.execute("SELECT COUNT(*) FROM hotels")
                has_hotels = cur.fetchone()[0] > 0

        for stmt in statements:
            if has_hotels and stmt.upper().startswith("INSERT INTO"):
                continue
            cur.execute(stmt)
        conn.commit()
        if has_hotels and not reset:
            print(f"Database `{db_name}` schema verified (existing data preserved).")
        else:
            print(f"Database `{db_name}` created and sample Chennai kitchens loaded!")
    finally:
        cur.close()


def create_admin(conn):
    name = input("Admin name: ").strip()
    email = input("Admin email: ").strip().lower()
    pw = getpass.getpass("Admin password (8+ chars): ")
    if not name or "@" not in email or len(pw) < 8:
        print("Aborted: enter a name, valid email, and password with 8+ characters.")
        return

    db_name = os.getenv("DB_NAME", "foodiehub")
    cur = conn.cursor()
    try:
        cur.execute(f"USE `{db_name}`")
        cur.execute(
            """INSERT INTO users(name, email, password_hash, role)
               VALUES(%s, %s, %s, 'admin')
               ON DUPLICATE KEY UPDATE role = 'admin', password_hash = VALUES(password_hash), name = VALUES(name)""",
            (name, email, generate_password_hash(pw)),
        )
        conn.commit()
        print(f"Admin account ready for {email}.")
    finally:
        cur.close()


def main():
    parser = argparse.ArgumentParser(description="Set up the FoodieHub MySQL database.")
    parser.add_argument("--reset", action="store_true", help="Drop and recreate the foodiehub database (deletes data).")
    parser.add_argument("--create-admin", action="store_true", help="Create or promote an admin user interactively.")
    args = parser.parse_args()

    password = os.getenv("DB_PASSWORD")
    if password is None:
        password = getpass.getpass(f"MySQL password for {os.getenv('DB_USER', 'root')}@{os.getenv('DB_HOST', 'localhost')}: ")

    try:
        conn = connect(password)
    except mysql.connector.Error as err:
        print(f"Could not connect to MySQL: {err}")
        print("Set DB_PASSWORD in your .env file (copy .env.example to .env) and verify MySQL is running.")
        raise SystemExit(1)

    try:
        run_schema(conn, reset=args.reset)
        if args.create_admin:
            create_admin(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
