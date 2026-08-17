from typing import List

from pydantic import BaseModel, ConfigDict

from models.task import Task


class Phase(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    phase: int

    name: str

    tasks: List[Task]