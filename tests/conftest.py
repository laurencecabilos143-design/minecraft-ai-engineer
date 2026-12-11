"""Shared pytest fixtures."""

from __future__ import annotations

import logging

import pytest

from mcai.logging import clear_context


@pytest.fixture(autouse=True)
def reset_mcai_logging():
    """Detach handlers and clear log context after every test."""
    yield
    logger = logging.getLogger("mcai")
    for handler in list(logger.handlers):
        if getattr(handler, "_mcai_handler", False):
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(logging.NOTSET)
    logger.propagate = True
    clear_context()
