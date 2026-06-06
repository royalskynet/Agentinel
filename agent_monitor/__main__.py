"""Allows `python -m agent_monitor <subcmd>` to dispatch to the CLI."""
import sys

from .cli import main

sys.exit(main())
