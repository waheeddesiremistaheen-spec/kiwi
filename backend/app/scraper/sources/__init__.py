"""Source adapter registry.

Add a new authorized source by creating a module here that subclasses
``BaseSource`` (see ``example_template.py``), then add it to ``ALL_SOURCES``.
"""
from __future__ import annotations

from app.scraper.base import BaseSource
from app.scraper.sources.demo_local import DemoLocalSource
from app.scraper.sources.example_template import ExampleAuthorizedSource
from app.scraper.sources.generic_html import GenericHtmlSource

ALL_SOURCES: dict[str, type[BaseSource]] = {
    DemoLocalSource.id: DemoLocalSource,
    GenericHtmlSource.id: GenericHtmlSource,
    ExampleAuthorizedSource.id: ExampleAuthorizedSource,
}


def get_adapter_class(source_id: str) -> type[BaseSource] | None:
    return ALL_SOURCES.get(source_id)
