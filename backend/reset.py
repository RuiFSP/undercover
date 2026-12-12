"""Reset the UnderCover database."""

from backend import db

if __name__ == "__main__":
    print(f"Seeded {db.reset_db()} claims")
