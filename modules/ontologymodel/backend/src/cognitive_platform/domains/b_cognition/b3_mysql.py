"""Use the shared append-only version table for all B3 categories."""

from .b3_model import B3Error, DEFINITIONS
from .b32_mysql import MySQLRepository as CategoryRepository


class MySQLRepository:
    def __init__(self, connect):
        self._connect = connect

    def for_kind(self, kind):
        if type(kind) is not str or kind not in DEFINITIONS:
            raise B3Error("INVALID_INPUT")
        return CategoryRepository(self._connect, _kind=kind)
