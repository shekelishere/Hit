"""Entry point for the packaged Windows program (PyInstaller)."""

import sys

from alpha.app import main

if __name__ == "__main__":
    sys.exit(main())
