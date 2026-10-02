from pathlib import Path

import pytest
import tempfile

import os
import shutil
import sys

ROOT_DIR = os.path.abspath(
    os.path.join(
        os.path.dirname(__file__),
        "..",
    )
)

if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


# ============================================================
# Test isolation
#
# The shared workspace and the vector database that live inside it
# are redirected to a throwaway directory BEFORE config.settings is
# imported anywhere. Without this, every agent that persists a plan
# or an index writes into the real backend/workspace tree.
# ============================================================

_TEST_WORKSPACE = tempfile.mkdtemp(
    prefix="loqai-test-workspace-",
)

os.environ["WORKSPACE"] = _TEST_WORKSPACE

os.environ["CHROMA_DIR"] = os.path.join(
    _TEST_WORKSPACE,
    "memory",
    "chroma_db",
)

os.environ["LOQAI_TEST_MODE"] = "true"

from services.service_container import ServiceContainer


@pytest.fixture(
    scope="session",
    autouse=True,
)
def isolated_workspace():
    """
    Remove the throwaway workspace when the session ends.
    """

    yield _TEST_WORKSPACE

    shutil.rmtree(
        _TEST_WORKSPACE,
        ignore_errors=True,
    )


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
