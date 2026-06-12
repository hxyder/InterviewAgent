from __future__ import annotations

import argparse
import multiprocessing
import os

import uvicorn

from shadowtwin_worker.api import app


def main() -> None:
    multiprocessing.freeze_support()
    parser = argparse.ArgumentParser(description="ShadowTwin local worker sidecar")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8765, type=int)
    parser.add_argument("--log-level", default="warning")
    args = parser.parse_args()

    os.environ.setdefault("SHADOWTWIN_WORKER_SIDECAR", "1")
    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        log_level=args.log_level,
        access_log=False,
    )


if __name__ == "__main__":
    main()
