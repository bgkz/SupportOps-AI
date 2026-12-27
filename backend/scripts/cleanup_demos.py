"""Run hourly: python -m backend.scripts.cleanup_demos."""
import argparse
import logging
import time

from backend.database import SessionLocal
from backend.services.demo_service import cleanup_expired_demos


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true", help="Clean expired demo data hourly")
    args = parser.parse_args()
    while True:
        try:
            with SessionLocal.begin() as db:
                count = cleanup_expired_demos(db)
            print(f"Removed {count} expired demo accounts and their synthetic data.")
        except Exception:
            if not args.loop:
                raise
            logging.exception("Demo cleanup failed; will retry")
            time.sleep(60)
            continue
        if not args.loop:
            break
        time.sleep(3600)


if __name__ == "__main__":
    main()
