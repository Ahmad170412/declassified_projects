import os
import sys

# Prefer the project's virtualenv if present, so dependencies (and their
# compatible versions) are used instead of whatever system python has.
root = os.path.dirname(os.path.abspath(__file__))
if os.name == "nt":
    venv_py = os.path.join(root, ".venv", "Scripts", "python.exe")
else:
    venv_py = os.path.join(root, ".venv", "bin", "python")
if os.path.exists(venv_py) and os.path.abspath(sys.executable) != os.path.abspath(venv_py):
    os.execv(venv_py, [venv_py, os.path.abspath(__file__)] + sys.argv[1:])

sys.path.insert(0, os.path.join(root, "src"))

from sovietsound.cli import main

if __name__ == "__main__":
    main()