"""Phase 1 guards: CWD-independent settings and test isolation.

These tests lock in the configuration behaviour established in
Phase 1A (deterministic, CWD-independent paths) and Phase 1E (the
test session never writes into the real backend/workspace tree).
"""
import os

from pathlib import Path

from config.settings import (
    BACKEND_DIR,
    ENV_FILE,
    PROJECT_ROOT,
    resolve_path,
    settings,
)


REAL_WORKSPACE = (BACKEND_DIR / "workspace").resolve()


def test_env_file_is_absolute_and_exists():

    assert ENV_FILE.is_absolute()
    assert ENV_FILE.name == ".env"
    assert ENV_FILE.exists()
    assert ENV_FILE.parent == BACKEND_DIR


def test_backend_and_project_dirs_are_absolute():

    assert BACKEND_DIR.is_absolute()
    assert PROJECT_ROOT.is_absolute()
    assert PROJECT_ROOT == BACKEND_DIR.parent


def test_executor_settings_are_declared():

    assert settings.EXECUTOR_MODEL
    assert isinstance(
        settings.EXECUTOR_TEMPERATURE,
        float,
    )


def test_every_declared_model_setting_resolves():

    for name in (
        "DEFAULT_MODEL",
        "PLANNER_MODEL",
        "CODER_MODEL",
        "REVIEWER_MODEL",
        "EXECUTOR_MODEL",
        "FIXER_MODEL",
        "EMBEDDING_MODEL",
    ):

        assert getattr(settings, name), name


def test_resolve_path_anchors_relative_values_to_backend_dir():

    assert Path(
        resolve_path("workspace"),
    ) == REAL_WORKSPACE

    assert Path(
        resolve_path("memory/chroma_db"),
    ) == (BACKEND_DIR / "memory" / "chroma_db").resolve()


def test_resolve_path_keeps_absolute_values():

    # A genuinely absolute path must be returned unchanged (and not
    # re-anchored to the backend directory).
    absolute = os.path.join(
        os.environ.get("TEMP") or os.sep,
        "loqai-absolute-path-check",
    )

    assert Path(
        resolve_path(absolute),
    ) == Path(absolute)


def test_paths_are_absolute_at_runtime():

    assert Path(settings.WORKSPACE).is_absolute()
    assert Path(settings.CHROMA_DIR).is_absolute()


def test_test_mode_flag_is_active_inside_the_suite():

    assert settings.TEST_MODE is True


def test_session_does_not_write_into_the_real_workspace():

    assert Path(settings.WORKSPACE) != REAL_WORKSPACE
    assert Path(settings.WORKSPACE).is_absolute()
    assert Path(settings.WORKSPACE).exists()
    assert Path(settings.WORKSPACE).name.startswith(
        "loqai-test-workspace-"
    )
