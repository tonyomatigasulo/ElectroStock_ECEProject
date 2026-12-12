#!/usr/bin/env python3
"""ElectroStock - terminal inventory for electronics students."""
import os
import sqlite3
import sys

DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "electrostock.db")

DEFAULT_CATEGORIES = [
    "Resistors", "Capacitors", "Inductors", "Diodes", "Transistors",
    "Integrated Circuits", "Microcontrollers", "Sensors", "LEDs & Displays",
    "Switches & Relays", "Connectors & Wires", "Power Supplies",
    "Tools & Equipment", "Other",
]

COLOR = sys.stdout.isatty()


def paint(text, code):
    return f"\033[{code}m{text}\033[0m" if COLOR else text


def success(msg):
    print(paint(msg, "32"))


def error(msg):
    print(paint(msg, "31"))


def init_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS category (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 0,
            location TEXT NOT NULL,
            FOREIGN KEY (category_id) REFERENCES category (id)
        );
    """)
    if db.execute("SELECT COUNT(*) FROM category").fetchone()[0] == 0:
        db.executemany("INSERT INTO category (name) VALUES (?)",
                       [(c,) for c in DEFAULT_CATEGORIES])
    db.commit()
    return db


# ---------- Input helpers ----------
def ask(label, current=None):
    """Ask for text. When editing, Enter keeps the current value."""
    hint = f" [{current}]" if current is not None else ""
    while True:
        value = input(f"{label}{hint}: ").strip()
        if value:
            return value
        if current is not None:
            return current
        error("This field is required.")


def ask_quantity(current=None):
    while True:
        value = str(ask("Quantity", current))
        try:
            number = int(value)
            if 0 <= number <= 10**9:
                return number
        except ValueError:
            pass
        error("Quantity must be a whole number from 0 to 1,000,000,000.")


def ask_category(db, current=None):
    categories = db.execute("SELECT * FROM category ORDER BY name").fetchall()
    print("\nCategories:")
    for number, c in enumerate(categories, 1):
        print(f"  {number:>2}. {c['name']}")
    shown = next((n for n, c in enumerate(categories, 1) if c["id"] == current), None)
    while True:
        value = str(ask("Category number", shown))
        if value.isdecimal() and 1 <= int(value) <= len(categories):
            return categories[int(value) - 1]["id"]
        error("Pick a number from the list.")


def pick_item(db):
    """Ask for an item ID. Returns the row, or None."""
    value = input("Item ID (Enter to cancel): ").strip()
    if not value:
        return None
    item = None
    if value.isdecimal() and len(value) < 18:
        item = db.execute("SELECT * FROM inventory WHERE id = ?", (int(value),)).fetchone()
    if item is None:
        error("Item not found.")
    return item


# ---------- Actions ----------
def show_items(db, search=""):
    query = """
        SELECT inventory.id, inventory.name, category.name AS category,
               inventory.quantity, inventory.location
        FROM inventory
        JOIN category ON inventory.category_id = category.id
    """
    params = []
    if search:
        query += """ WHERE inventory.name LIKE ? OR category.name LIKE ?
                     OR inventory.location LIKE ?"""
        params = [f"%{search}%"] * 3
    query += " ORDER BY category.name, inventory.name"
    items = db.execute(query, params).fetchall()

    if not items:
        print(f'\nNo items found for "{search}".' if search
              else "\nYour inventory is empty. Add your first item!")
        return False

    headers = ["ID", "Item Name", "Category", "Qty", "Location"]
    rows = [[str(value) for value in item] for item in items]
    widths = [max(len(row[i]) for row in [headers] + rows) for i in range(5)]
    line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"

    def format_row(cells, qty_color=None):
        padded = [cell.ljust(w) for cell, w in zip(cells, widths)]
        if qty_color:
            padded[3] = paint(padded[3], qty_color)
        return "| " + " | ".join(padded) + " |"

    print("\n" + line)
    print(format_row(headers))
    print(line)
    for item, row in zip(items, rows):
        qty = item["quantity"]
        print(format_row(row, "31" if qty == 0 else "33" if qty <= 5 else None))
    print(line)
    low = sum(1 for item in items if item["quantity"] <= 5)
    print(f"{len(items)} item(s) shown, {low} low or out of stock (5 or fewer)")
    return True


def search_items(db):
    show_items(db, ask("Search name, category or location"))


def add_item(db):
    print("\n--- Add Item --- (Ctrl+C to cancel)")
    name = ask("Item name")
    category_id = ask_category(db)
    quantity = ask_quantity()
    location = ask("Storage location")
    with db:
        db.execute("INSERT INTO inventory (name, category_id, quantity, location) "
                   "VALUES (?, ?, ?, ?)", (name, category_id, quantity, location))
    success("Item added successfully.")


def edit_item(db):
    if not show_items(db):
        return
    item = pick_item(db)
    if item is None:
        return
    print("\n--- Edit Item --- (Enter keeps the current value, Ctrl+C cancels)")
    name = ask("Item name", item["name"])
    category_id = ask_category(db, item["category_id"])
    quantity = ask_quantity(item["quantity"])
    location = ask("Storage location", item["location"])
    with db:
        db.execute("UPDATE inventory SET name = ?, category_id = ?, quantity = ?, "
                   "location = ? WHERE id = ?",
                   (name, category_id, quantity, location, item["id"]))
    success("Item updated successfully.")


def delete_item(db):
    if not show_items(db):
        return
    item = pick_item(db)
    if item is None:
        return
    answer = input(f"Delete '{item['name']}'? This cannot be undone. (y/N): ")
    if answer.strip().lower() != "y":
        print("Nothing deleted.")
        return
    with db:
        db.execute("DELETE FROM inventory WHERE id = ?", (item["id"],))
    success("Item deleted.")


def main():
    if os.name == "nt":
        os.system("")  # enables colors in the Windows terminal
    db = init_db()
    actions = {"1": show_items, "2": search_items, "3": add_item,
               "4": edit_item, "5": delete_item}
    try:
        while True:
            print(paint("\n=== ElectroStock ===", "1;36"))
            print("1. View inventory\n2. Search\n3. Add item\n"
                  "4. Edit item\n5. Delete item\n0. Exit")
            choice = input("Choose: ").strip()
            if choice == "0":
                break
            if choice not in actions:
                error("Invalid choice.")
                continue
            try:
                actions[choice](db)
            except KeyboardInterrupt:
                print("\nCancelled.")
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        db.close()
    print("Goodbye!")


if __name__ == "__main__":
    main()
