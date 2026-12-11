"""Allow running the control plane with ``python -m mcai``."""

from mcai.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
