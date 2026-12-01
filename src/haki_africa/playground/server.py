"""Compatibility entry point for the packaged standalone backend."""

from ..backend.api import create_app as create_backend_app
from ..backend.config import Settings
from ..backend.designs import Design, ObservedDesign, cell_targets


__all__ = ["Design", "ObservedDesign", "cell_targets", "create_app"]


def create_app(output=None, observed_results=None, observed_source=None):
    settings = Settings.from_env(state=output, observed_report=observed_results, observed_source=observed_source)
    return create_backend_app(settings, embedded_worker=True)
