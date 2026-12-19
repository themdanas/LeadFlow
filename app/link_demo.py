"""Locally simulate an operator confirming a pre-verified synthetic pair."""
from argparse import ArgumentParser
from pathlib import Path

from app.storage import IntakeConflict, link_verified_email


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    if not args.database.is_file():
        parser.error("Start the API and submit the first demo event first")

    # This fixture represents an independent verification result. Never read
    # the pair from a message, webhook flag or user-supplied contact list.
    try:
        link_verified_email(args.database, sender_id="demo-7", email="demo@example.test")
    except (ValueError, IntakeConflict) as exc:
        parser.error(str(exc))
    print("Synthetic link confirmed for demo-7 and demo@example.test")


if __name__ == "__main__":
    main()
