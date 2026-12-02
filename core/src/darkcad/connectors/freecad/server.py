"""The bridge server itself: the command `darkcad bruecke`.

DarkCAD carries the server of the Robust MCP Bridge in one fixed version and starts it as its
own program. So no second installation is needed and the list of tools always fits.
"""

import os
import sys


def run() -> int:
    """Runs the bridge server on standard input and output until its client is gone."""
    # Python of the constructor is allowed (decision E2). Whether a call may pass is decided by
    # the door before it reaches this server.
    os.environ["FREECAD_ALLOW_UNSAFE_CODE"] = "true"
    # DarkCAD opens and saves the model itself, at its fixed place: no question for that.
    os.environ["FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS"] = "true"
    os.environ["FREECAD_TRANSPORT"] = "stdio"
    sys.argv = ["freecad-mcp"]
    # Loaded only here: the server is large, and no other command of DarkCAD needs it.
    from freecad_mcp.server import main  # noqa: PLC0415

    main()
    return 0
