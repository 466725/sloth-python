"""Compatibility entry point for the DSA command-line application."""

import multiprocessing
import sys

from ai_stock.cli import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
