from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class VSCodeUnavailable(RuntimeError):
    """The VS Code CLI is not installed or not on PATH."""


class VSCodeProvider:
    """
    VS Code automation provider.
    """

    @classmethod
    def is_available(cls) -> bool:
        """
        Whether the `code` CLI can be launched.

        Checked without raising so the API can report the CLI as
        unavailable instead of failing the request.
        """

        return shutil.which("code") is not None

    @classmethod
    def locate(cls) -> str | None:
        """Absolute path to the `code` CLI, or None."""

        return shutil.which("code")

    def __init__(self):

        self.code_cmd = shutil.which("code")

        if self.code_cmd is None:

            raise VSCodeUnavailable(
                "VS Code CLI ('code') not found in PATH."
            )

    def open_workspace(
    self,
    workspace: str,
    reuse_window: bool = True,
):
        """
        Open a workspace folder in VS Code.

        `reuse_window` focuses an already-open window instead of
        spawning another one, so repeatedly opening the same project
        does not pile up windows.
        """

        args = [self.code_cmd]

        if reuse_window:
            args.append("--reuse-window")

        args.append(str(workspace))

        subprocess.Popen(args)

        return {
            "success": True,
            "workspace": workspace,
            "command": args,
        }
    def open_file(
    self,
    file: str,
):

        subprocess.Popen(
            [self.code_cmd, file]
        )

        return {
            "success": True,
            "file": file,
        }
    def reveal_file(
    self,
    file: str,
):

            subprocess.Popen(
                [
                    self.code_cmd,
                    "--goto",
                    file,
                ]
            )

            return {
                "success": True,
            }
    def install_extension(
    self,
    extension: str,
):

        subprocess.run(
            [
                self.code_cmd,
                "--install-extension",
                extension,
            ]
        )

        return {
            "success": True,
        }
    def command(
    self,
    command: str,
):

        subprocess.Popen(
            [
                self.code_cmd,
                "--command",
                command,
            ]
        )

        return {
            "success": True,
        }
    def close(self):

        subprocess.run(
            [
                "taskkill",
                "/IM",
                "Code.exe",
                "/F",
            ],
            capture_output=True,
        )

        return {
            "success": True,
        }
    