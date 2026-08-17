from pathlib import Path
import re


class PromptService:
    """
    Prompt Service

    Responsibilities
    ----------------
    • Load prompt files
    • Cache prompts
    • Replace placeholders
    • Validate placeholders
    • Provide prompt wrappers for each agent

    Singleton:
        Only one instance exists across the application.
    """

    _instance = None

    def __new__(cls):

        if cls._instance is None:

            cls._instance = super().__new__(cls)

            cls._instance.cache = {}

            cls._instance.prompt_directory = Path("prompts")

        return cls._instance

    # ==========================================================
    # Read Prompt File
    # ==========================================================

    def _read_prompt(self, filename: str) -> str:

        if filename in self.cache:
            return self.cache[filename]

        path = self.prompt_directory / filename

        if not path.exists():

            raise FileNotFoundError(
                f"Prompt file not found: {path}"
            )

        prompt = path.read_text(
            encoding="utf-8"
        )

        self.cache[filename] = prompt

        return prompt

    # ==========================================================
    # Load Prompt
    # ==========================================================

    def load(
        self,
        filename: str,
        **kwargs
    ) -> str:

        prompt = self._read_prompt(filename)

        # Replace placeholders
        for key, value in kwargs.items():

            placeholder = f"<<{key.upper()}>>"

            prompt = prompt.replace(
                placeholder,
                str(value)
            )

        # Check for missing placeholders
        remaining = re.findall(
            r"<<(.*?)>>",
            prompt
        )

        if remaining:

            raise ValueError(
                f"Missing placeholder values: {remaining}"
            )

        return prompt

    # ==========================================================
    # Planner Prompt
    # ==========================================================

    def planner(self, **kwargs) -> str:
        return self.load(
            "planner.md",
            **kwargs
        )

    # ==========================================================
    # Coder Prompt
    # ==========================================================

    def coder(
    self,
    task_description: str,
    project_name: str = "LoqAI"
):
        return self.load(
            "coder.md",
            TASK_DESCRIPTION=task_description,
            PROJECT_NAME=project_name
        )

    # ==========================================================
    # Reviewer Prompt
    # ==========================================================

    def reviewer(
    self,
    code: str,
    project_name: str
):
        return self.load(
            "reviewer.md",
            PROJECT_NAME=project_name,
            CODE=code,
        )
    

    def fixer(
        self,
        *,
        project_name: str,
        review: str,
        code: str,
    ):

        return self.load(
            "fixer.md",
            PROJECT_NAME=project_name,
            REVIEW=review,
            CODE=code,
        )
    # ==========================================================
    # Validator Prompt
    # ==========================================================

    def validator(self, **kwargs) -> str:
        return self.load(
            "validator.md",
            **kwargs
        )

    # ==========================================================
    # Tester Prompt
    # ==========================================================

    def tester(self, **kwargs) -> str:
        return self.load(
            "tester.md",
            **kwargs
        )

    # ==========================================================
    # Browser Prompt
    # ==========================================================

    def browser(self, **kwargs) -> str:
        return self.load(
            "browser.md",
            **kwargs
        )

    # ==========================================================
    # Memory Prompt
    # ==========================================================

    def memory(self, **kwargs) -> str:
        return self.load(
            "memory.md",
            **kwargs
        )

    # ==========================================================
    # Clear Cache
    # ==========================================================

    def clear_cache(self):

        self.cache.clear()