"""Scheduled jobs: `python -m cityfix.interface.jobs purge|rescore`. Run as ECS scheduled tasks."""

import sys

from cityfix.infrastructure.settings import Settings
from cityfix.interface.main import build


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in {"purge", "rescore"}:
        print("usage: python -m cityfix.interface.jobs purge|rescore", file=sys.stderr)
        return 2
    services, retention, pool, _auth, telemetry = build(Settings.from_env())
    try:
        if argv[1] == "purge":
            retention.purge()
        else:
            services.issues.rescore_all()
    finally:
        pool.close()
        telemetry.shutdown()  # a short-lived job must flush before it exits
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
