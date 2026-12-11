"""Java/Gradle project inspection, indexing, and safe editing."""

from .detection import inspect_project
from .editing import ProjectEditor
from .index import ProjectIndex, build_index
from .java import JavaParser

__all__ = [
    "JavaParser",
    "ProjectEditor",
    "ProjectIndex",
    "build_index",
    "inspect_project",
]
