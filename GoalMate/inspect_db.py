import sqlite3
import os
import sys

# Set output encoding for Windows terminal
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

db_path = os.path.join(os.path.dirname(__file__), "goalmate.db")

def inspect_db():
    if not os.path.exists(db_path):
        print(f"Database file not found at: {db_path}")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    tables = cursor.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()
    table_names = [t[0] for t in tables if not t[0].startswith("sqlite_")]

    print("==========================================")
    print("      GoalMate SQLite Database Viewer     ")
    print("==========================================")
    print(f"Database Path: {db_path}\n")

    for name in table_names:
        count = cursor.execute(f"SELECT COUNT(*) FROM [{name}]").fetchone()[0]
        print(f"[TABLE] {name} ({count} rows)")

        # Show columns
        columns = [col[1] for col in cursor.execute(f"PRAGMA table_info([{name}])").fetchall()]
        print(f"  Columns: {', '.join(columns)}")

        # Show first 3 sample rows
        rows = cursor.execute(f"SELECT * FROM [{name}] LIMIT 3").fetchall()
        if rows:
            print("  Sample Rows:")
            for r in rows:
                print(f"    - {r}")
        print("-" * 50)

    conn.close()

if __name__ == "__main__":
    inspect_db()
