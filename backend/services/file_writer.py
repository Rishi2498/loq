from pathlib import Path
import shutil


class FileWriter:

    def __init__(self, workspace: str):

        self.workspace = Path(workspace)

        self.workspace.mkdir(parents=True, exist_ok=True)

    # ----------------------------------------

    def write(self, relative_path: str, content: str):

        file_path = self.workspace / relative_path

        file_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        file_path.write_text(
            content,
            encoding="utf-8",
        )

        return str(file_path)

    # ----------------------------------------

    def append(self, relative_path, content):

        file_path = self.workspace / relative_path

        file_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with open(
            file_path,
            "a",
            encoding="utf-8",
        ) as f:

            f.write(content)

        return str(file_path)

    # ----------------------------------------

    def read(self, relative_path):

        file_path = self.workspace / relative_path

        return file_path.read_text(
            encoding="utf-8"
        )

    # ----------------------------------------

    def exists(self, relative_path):

        return (
            self.workspace / relative_path
        ).exists()

    # ----------------------------------------

    def delete(self, relative_path):

        file_path = self.workspace / relative_path

        if file_path.exists():

            file_path.unlink()

    # ----------------------------------------

    def mkdir(self, folder):

        path = self.workspace / folder

        path.mkdir(
            parents=True,
            exist_ok=True,
        )

    # ----------------------------------------

    def copy(self, src, dst):

        shutil.copy2(
            self.workspace / src,
            self.workspace / dst,
        )