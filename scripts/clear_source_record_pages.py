#!/usr/bin/env python3
"""Retry committed source-record page clearing without recollecting records."""

import argparse
import json
from sqlalchemy import create_engine
from alethical.db.session import database_url_for_target, NO_PREPARED_STATEMENTS
from alethical.pipeline.source_record_clearing import drain_source_clearing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("local", "production"), required=True)
    args = parser.parse_args()
    engine = create_engine(
        database_url_for_target(args.target), connect_args=NO_PREPARED_STATEMENTS
    )
    try:
        drain = drain_source_clearing(engine, target=args.target)
        # A change committed while this clear ran is the next turn's work
        # (75, continuing), not a failure of the clear that just succeeded.
        status = (
            "pending"
            if not drain.cleared
            else "continuing"
            if drain.more_owed
            else "complete"
        )
        print(json.dumps({"status": status, "source_collected": False}))
        return {"complete": 0, "continuing": 75, "pending": 1}[status]
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
