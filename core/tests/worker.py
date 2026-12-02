"""Test helper, not part of the product: one of many processes that change the same things at
the same time.

    python worker.py rule <number of the worker> <number of the project>
    python worker.py project <number of the worker>
    python worker.py revision <number of the worker> <number of the project>

`rule` adds one rule of its own to the rules of the project and to the rules for drawings. A
change that is refused because somebody else was faster is read anew and tried again, with a
new request id, as the interface does it.
"""

import sys
from datetime import datetime

from darkcad.domain.command import Request
from darkcad.domain.rejection import Code
from darkcad.domain.rules import DrawingRules, ProjectRules, Scope
from darkcad.services import projects, rules


def add_rule(scope: Scope, worker: str, text: str) -> None:
    attempt = 0
    while True:
        attempt += 1
        seen = rules.read(scope)[1]
        request = Request(f"worker-{worker}-{type(scope).__name__}-{attempt}", seen)
        receipt = rules.add(scope, text, request)
        if receipt.rejected is None:
            return
        assert receipt.rejected is Code.VERSION_CONFLICT, receipt.text


def main() -> None:
    task, worker, *more = sys.argv[1:]
    print("ready", flush=True)
    sys.stdin.readline()
    if task == "rule":
        revision = projects.find(int(more[0]))
        add_rule(ProjectRules(revision), worker, f"Projektregel von {worker}.")
        add_rule(DrawingRules(), worker, f"Zeichnungsregel von {worker}.")
    elif task == "project":
        receipt = projects.create("Blech", f"Teil {worker}", Request(f"worker-{worker}-project"))
        assert receipt.rejected is None, receipt.text
    else:
        source = projects.find(int(more[0]), 1)
        request = Request(f"worker-{worker}-revision")
        receipt = projects.create_revision(source, request, datetime.now().astimezone())
        assert receipt.rejected is None, receipt.text


if __name__ == "__main__":
    main()
