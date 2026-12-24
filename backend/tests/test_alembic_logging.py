"""Running migrations must not disable the application's existing loggers.

alembic/env.py used to call fileConfig() with the default
disable_existing_loggers=True, which silently turned off loggers such as
LoqAI.API for the rest of the process (and broke caplog-based tests that ran
after any migration test).
"""

import logging

from alembic import command
from alembic.config import Config


def test_alembic_upgrade_does_not_disable_app_loggers(tmp_path):
    app_logger = logging.getLogger("LoqAI.API")
    other_logger = logging.getLogger("LoqAI.SomethingElse")
    assert not app_logger.disabled and not other_logger.disabled

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{tmp_path / 'a.sqlite'}")
    command.upgrade(cfg, "head")

    assert not app_logger.disabled
    assert not other_logger.disabled
