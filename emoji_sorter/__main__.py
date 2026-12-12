"""Запуск папки как модуля: python -m emoji_sorter"""
import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main())
