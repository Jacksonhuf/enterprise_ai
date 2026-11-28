"""Provide a single management service with category-bound professional operations."""

from .b3_model import DEFINITIONS, B3Error
from .b32_service import B32Service, CategoryService


class B3Service:
    def __init__(self, repository, *, access, references):
        self._categories = {
            kind: (B32Service(repository.for_kind(kind), access=access, references=references)
                   if kind == "B3.2" else CategoryService(kind, repository.for_kind(kind), access=access,
                                                          references=references))
            for kind in DEFINITIONS
        }

    def for_kind(self, kind):
        if type(kind) is not str or kind not in self._categories:
            raise B3Error("INVALID_INPUT")
        return self._categories[kind]
