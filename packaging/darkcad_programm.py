"""The entry of the built program `darkcad`: the command line of the core, nothing else."""

import sys

from darkcad.cli import main

if __name__ == "__main__":
    sys.exit(main())
