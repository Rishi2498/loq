from pathlib import Path

import pytest
import tempfile


import os
import sys

ROOT_DIR = os.path.abspath(
    os.path.join(
        os.path.dirname(__file__),
        "..",
    )
)

if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

os.environ["LOQAI_TEST_MODE"] = "true"
from services.service_container import ServiceContainer


@pytest.fixture
def services():
    workspace = Path(tempfile.mkdtemp())
    return ServiceContainer(workspace)
from models.agent_state import AgentState
from models.retry_info import RetryInfo
@pytest.fixture
def sample_workspace(tmp_path):

    workspace = tmp_path / "workspace"

    workspace.mkdir()

    return workspace


@pytest.fixture
def sample_state(sample_workspace):

    return AgentState(

        user_request="Create a calculator",

        metadata={

            "workspace": str(sample_workspace),

        },

        retry_info=RetryInfo(),

    )