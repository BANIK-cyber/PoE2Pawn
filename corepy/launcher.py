"""Точка входа PoE2Pawn: запуск из исходников и собранного .exe."""
import multiprocessing
import sys

from corepy.desktop.launcher import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
