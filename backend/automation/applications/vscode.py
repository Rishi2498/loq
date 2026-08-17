from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class VSCodeProvider:
    """
    VS Code automation provider.
    """

    def __init__(self):

        self.code_cmd = shutil.which("code")

        if self.code_cmd is None:

            raise RuntimeError(
                "VS Code CLI ('code') not found in PATH."
            )
        
    def open_workspace(
    self,
    workspace: str,
):

        subprocess.Popen(
            [self.code_cmd, workspace]
        )

        return {
            "success": True,
            "workspace": workspace,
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
    