"""python -m backend.scripts.seed_demo [--workspace UUID]"""
import argparse
from uuid import UUID

from backend.database import SessionLocal
from backend.services.demo_service import SEED_WORKSPACE_ID, seed_demo


def main():
    parser = argparse.ArgumentParser(description="Idempotent synthetic demo seed (no public passwords)")
    parser.add_argument("--workspace", type=UUID, default=SEED_WORKSPACE_ID)
    args = parser.parse_args()
    with SessionLocal.begin() as db:
        seed_demo(db, args.workspace)
    print(f"Demo workspace {args.workspace}: customer, agent and three orders ready.")


if __name__ == "__main__":
    main()
