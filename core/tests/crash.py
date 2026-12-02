"""Test helper, not part of the product: runs the command line and ends the process the hard
way at one chosen point, as a crash or a kill would.

    python crash.py <before|after> <module>:<function>[@<call>] <arguments of darkcad ...>

The process ends before or after the given call of the function (the first one without
`@<call>`), without cleaning up anything. The exit code tells the test that it got that far.
"""

import importlib
import os
import sys
from typing import Any

CRASHED = 70


def main() -> int:
    when, where, *arguments = sys.argv[1:]
    target, _, call = where.partition("@")
    module_name, _, function_name = target.partition(":")
    module = importlib.import_module(module_name)
    original = getattr(module, function_name)
    calls_left = int(call or 1)

    def crashing(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls_left
        calls_left -= 1
        if calls_left > 0:
            return original(*args, **kwargs)
        if when == "after":
            original(*args, **kwargs)
        os._exit(CRASHED)

    setattr(module, function_name, crashing)
    from darkcad import cli  # noqa: PLC0415

    return cli.main(arguments)


if __name__ == "__main__":
    sys.exit(main())
