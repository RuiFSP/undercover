"""Reset the UnderCover database."""

from backend import schema

if __name__ == "__main__":
    print(f"Seeded {schema.reset_db()} claims")
