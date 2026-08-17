from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import Optional


# ---------------------------------------------------------
# Parsed CLI Arguments
# ---------------------------------------------------------

@dataclass
class CLIArguments:

    command: str

    prompt: Optional[str] = None

    workspace: Optional[str] = None

    verbose: bool = False

    config: Optional[str] = None


# ---------------------------------------------------------
# CLI Parser
# ---------------------------------------------------------

class CLIParser:
    """
    Parses command-line arguments.

    Supported Commands
    ------------------
    generate
    review
    fix
    run
    analyze
    metrics
    history
    memory
    chat
    status
    reset
    """

    def __init__(self):

        self.parser = argparse.ArgumentParser(

            prog="loqai",

            description="LoqAI Autonomous Software Engineer",

        )

        self._build()

    # ---------------------------------------------------------

    def _build(self):

        subparsers = self.parser.add_subparsers(

            dest="command",

            required=True,

            help="Available commands",

        )

        # =====================================================
        # Generate
        # =====================================================

        generate = subparsers.add_parser(

            "generate",

            help="Generate a project from a prompt",

        )

        generate.add_argument(

            "prompt",

            type=str,

            help="User request",

        )

        # =====================================================
        # Review
        # =====================================================

        subparsers.add_parser(

            "review",

            help="Review generated code",

        )

        # =====================================================
        # Fix
        # =====================================================

        subparsers.add_parser(

            "fix",

            help="Fix project",

        )

        # =====================================================
        # Run
        # =====================================================

        subparsers.add_parser(

            "run",

            help="Execute project",

        )

        # =====================================================
        # Analyze
        # =====================================================

        subparsers.add_parser(

            "analyze",

            help="Analyze existing project",

        )

        # =====================================================
        # Memory
        # =====================================================

        subparsers.add_parser(

            "memory",

            help="Inspect repository memory",

        )

        # =====================================================
        # Metrics
        # =====================================================

        subparsers.add_parser(

            "metrics",

            help="Show pipeline metrics",

        )

        # =====================================================
        # History
        # =====================================================

        subparsers.add_parser(

            "history",

            help="Show execution history",

        )

        # =====================================================
        # Chat
        # =====================================================

        subparsers.add_parser(

            "chat",

            help="Interactive chat mode",

        )

        # =====================================================
        # Status
        # =====================================================

        subparsers.add_parser(

            "status",

            help="Current engine status",

        )

        # =====================================================
        # Reset
        # =====================================================

        subparsers.add_parser(

            "reset",

            help="Reset session",

        )

        # =====================================================
        # Global Options
        # =====================================================

        self.parser.add_argument(

            "-w",

            "--workspace",

            type=str,

            help="Workspace path",

        )

        self.parser.add_argument(

            "-v",

            "--verbose",

            action="store_true",

            help="Verbose logging",

        )

        self.parser.add_argument(

            "--config",

            type=str,

            help="Configuration file",

        )

    # ---------------------------------------------------------

    def parse(

        self,

        argv: list[str],

    ) -> CLIArguments:

        args = self.parser.parse_args(argv)

        return CLIArguments(

            command=args.command,

            prompt=getattr(args, "prompt", None),

            workspace=args.workspace,

            verbose=args.verbose,

            config=args.config,

        )