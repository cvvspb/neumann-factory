"""Local, file-based coordination for Neumann Factory."""
# Both modules are already loaded. A further import here could run a stray file from the Factory folder.
import os
import sys


def _refuse_replaced_modules(folder):
    """Python prefers a folder or a compiled module over the .py file of the same name."""
    names = set(os.listdir(folder))
    planted = sorted(name for name in names
                     if (name.endswith(".so") or "." not in name) and name.partition(".")[0] + ".py" in names)
    if planted:
        print(f"Refused: these would replace the Factory's own modules: {', '.join(planted)}. "
              f"Remove them from {folder}.", file=sys.stderr)
        sys.exit(2)


_refuse_replaced_modules(os.path.dirname(os.path.abspath(__file__)))
