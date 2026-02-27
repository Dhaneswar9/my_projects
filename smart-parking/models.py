import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'parking.db')


def get_db():
    """Get a database connection with row factory."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables if they don't exist."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS slots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slot_number TEXT NOT NULL UNIQUE,
            slot_type TEXT NOT NULL CHECK(slot_type IN ('2-wheeler', '4-wheeler')),
            is_available BOOLEAN NOT NULL DEFAULT 1,
            price_per_hour REAL NOT NULL
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vehicle_no TEXT NOT NULL,
            phone_no TEXT NOT NULL,
            slot_id INTEGER NOT NULL,
            vehicle_type TEXT NOT NULL CHECK(vehicle_type IN ('2-wheeler', '4-wheeler')),
            entry_time DATETIME NOT NULL DEFAULT (datetime('now', 'localtime')),
            exit_time DATETIME,
            is_active BOOLEAN NOT NULL DEFAULT 1,
            FOREIGN KEY (slot_id) REFERENCES slots(id)
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS fines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_id INTEGER NOT NULL,
            fine_type TEXT NOT NULL CHECK(fine_type IN ('wrong_slot', 'wrong_parking')),
            amount REAL NOT NULL,
            message TEXT,
            created_at DATETIME NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (registration_id) REFERENCES registrations(id)
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_id INTEGER NOT NULL,
            parking_fee REAL NOT NULL,
            fine_amount REAL NOT NULL DEFAULT 0,
            total REAL NOT NULL,
            paid_at DATETIME NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (registration_id) REFERENCES registrations(id)
        )
    ''')

    conn.commit()
    conn.close()


def seed_slots():
    """Seed initial parking slots if the table is empty."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM slots")
    if cursor.fetchone()[0] > 0:
        conn.close()
        return

    # 2-wheeler slots: A1 - A10 at Rs.20/hr
    for i in range(1, 11):
        cursor.execute(
            "INSERT INTO slots (slot_number, slot_type, is_available, price_per_hour) VALUES (?, ?, ?, ?)",
            (f"A{i}", "2-wheeler", True, 20.0)
        )

    # 4-wheeler slots: B1 - B10 at Rs.40/hr
    for i in range(1, 11):
        cursor.execute(
            "INSERT INTO slots (slot_number, slot_type, is_available, price_per_hour) VALUES (?, ?, ?, ?)",
            (f"B{i}", "4-wheeler", True, 40.0)
        )

    conn.commit()
    conn.close()
    print("Database seeded with 20 parking slots (10 x 2-wheeler, 10 x 4-wheeler)")


if __name__ == '__main__':
    init_db()
    seed_slots()
    print("Database initialized successfully.")
