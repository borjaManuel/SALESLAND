"""
Definition of a single database table and its CREATE TABLE statement.
"""

from collections.abc import Sequence

from config.database import DB_SCHEMA


class TableSchema:
    """
    A table of the application schema, defined by its name and its column list.

    It exposes statements() like the other schema classes (e.g. ReceivedInvoicesSchema),
    so DatabaseInitializer can run every schema the same way.
    The statement is idempotent (CREATE TABLE IF NOT EXISTS).
    """

    def __init__(self, name: str, definition: str):
        """
        Args:
            name (str): Table name without schema (e.g. "anla").
            definition (str): Columns and constraints, as written inside CREATE TABLE ( ... ).
        """
        self.name = name
        self.definition = definition

    @property
    def qualified_name(self) -> str:
        """
        Returns:
            str: Table name with its schema (e.g. "exchange.anla").
        """
        return f"{DB_SCHEMA}.{self.name}"

    def statements(self) -> Sequence[str]:
        """
        Returns:
            Sequence[str]: CREATE TABLE IF NOT EXISTS statement of the table.
        """
        return (
            f"CREATE TABLE IF NOT EXISTS {self.qualified_name} (\n{self.definition}\n);",
        )
