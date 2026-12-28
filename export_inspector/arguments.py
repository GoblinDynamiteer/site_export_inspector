"""Argument parsing shared by the commands."""

from __future__ import annotations

import argparse


def parse_args_with_query(parser: argparse.ArgumentParser) -> argparse.Namespace:
    """Parse the command line, accepting the optional ``query`` after options too.

    In older Python 3.12 releases (such as 3.12.3), argparse fills an optional positional
    together with the one before it, so for ``search FILE --option words`` it leaves the
    query empty and rejects the words. Newer ones accept them.
    ``parse_intermixed_args`` would solve that, but doesn't support subcommands.
    """
    args, extra = parser.parse_known_args()
    if len(extra) == 1 and not extra[0].startswith("-") and getattr(args, "query", None) == "":
        args.query = extra[0]
    elif extra:
        parser.error(f"unrecognized arguments: {' '.join(extra)}")
    return args
