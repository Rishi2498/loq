from pathlib import Path
import shutil
import json
import logging

from models.scaffold_report import ScaffoldReport

SUPPORTED_FRAMEWORKS = {
    "django",
    "react",
    "vite",
    "fastapi",
    "flask",
}


class ScaffoldService:

    def __init__(self):

        self.template_root = Path("templates")

        self.logger = logging.getLogger("LoqAI.Scaffold")

    # --------------------------------------------------

    def create_project(
        self,
        framework: str,
        workspace: str,
    ) -> ScaffoldReport:

        report = ScaffoldReport()

        report.framework = framework

        workspace = Path(workspace)

        # Validate framework

        if framework not in SUPPORTED_FRAMEWORKS:

            report.success = False

            report.errors.append(
                f"Unsupported framework: {framework}"
            )

            return report

        template = self.template_root / framework

        # Template exists?

        if not template.exists():

            report.success = False

            report.errors.append(
                f"No template found for '{framework}'"
            )

            return report

        self.logger.info(
            f"Generating {framework} project..."
        )

        # Copy template

        self.copy_tree(
            template,
            workspace,
            report,
        )

        # Validate scaffold

        self.validate_project(
            workspace,
            framework,
            report,
        )

        return report

    # --------------------------------------------------

    def copy_tree(
        self,
        source: Path,
        destination: Path,
        report: ScaffoldReport,
    ):

        destination.mkdir(
            parents=True,
            exist_ok=True,
        )

        if str(destination) not in report.created_directories:

            report.created_directories.append(
                str(destination)
            )

        for item in source.iterdir():

            target = destination / item.name

            # Folder

            if item.is_dir():

                self.copy_tree(
                    item,
                    target,
                    report,
                )

                continue

            # Already exists

            if target.exists():

                report.skipped_files.append(
                    str(target)
                )

                continue

            try:

                shutil.copyfile(
                    item,
                    target,
                )

                report.created_files.append(
                    str(target)
                )

                self.logger.info(
                    f"Created {target}"
                )

            except Exception as e:

                report.success = False

                report.errors.append(
                    str(e)
                )

    # --------------------------------------------------

    def validate_project(
        self,
        workspace: Path,
        framework: str,
        report: ScaffoldReport,
    ):

        manifest = self.template_root / framework / "scaffold.json"

        if not manifest.exists():

            report.warnings.append(
                "No scaffold.json found."
            )

            return

        try:

            data = json.loads(
                manifest.read_text(
                    encoding="utf-8"
                )
            )

        except Exception as e:

            report.success = False

            report.errors.append(str(e))

            return

        required = data.get(
            "required",
            [],
        )

        for file in required:

            if not (workspace / file).exists():

                report.success = False

                report.errors.append(
                    f"Missing required file: {file}"
                )