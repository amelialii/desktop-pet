"""Run the desktop frog:  .venv/bin/python main.py"""
import sys

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        from frog.selftest import run
        run()
    else:
        from frog.app import main
        main()
