"""Trainer Session Timer - start the application.

Run from a command prompt with:  .venv\\Scripts\\python main.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from timer_app.app import main  # noqa: E402

if __name__ == "__main__":
    main()
