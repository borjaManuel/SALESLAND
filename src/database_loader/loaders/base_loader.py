import pandas as pd

from config.database import DB_SCHEMA
from logger.logger import Logger

LOGGER = Logger.get_logger(__name__)


class BaseLoader:
    """
    Base class providing common functionality for data loaders.

    This class contains reusable transformation methods that can be
    extended by specific loaders to process and prepare data before
    loading it into the target database.
    """

    # Tabla destino (sin esquema), columnas del INSERT y clave del ON CONFLICT: cada loader define las suyas
    TABLE_NAME = ""
    UPSERT_COLUMNS: tuple[str, ...] = ()
    CONFLICT_KEY: tuple[str, ...] = ()

    # Longitud máxima de cada campo: cada loader define la suya
    MAX_LENGTHS: dict[str, int] = {}

    # Columnas de fecha que convierte transform_dates (vacío = el loader no tiene fechas)
    DATE_COLUMNS: tuple[str, ...] = ()

    # True: las fechas se leen como día/mes/año
    DATE_DAYFIRST = False

    # True: se guarda solo la fecha (sin hora)
    DATES_AS_DATE = False

    def transform(self, dataframe: pd.DataFrame, mapping: dict) -> pd.DataFrame:
        """
        Transforms a DataFrame according to the provided field mapping.

        The transformation renames the DataFrame columns using the specified
        mapping and returns only the columns required by the target structure.

        Args:
            dataframe (pd.DataFrame): Source DataFrame containing the original
                data structure.
            mapping (dict): Dictionary mapping source column names to target
                column names.

        Returns:
            pd.DataFrame: Transformed DataFrame ready for database insertion.
        """
        dataframe = dataframe.rename(columns=mapping)
        dataframe = dataframe[list(mapping.values())]

        return dataframe[list(mapping.values())]

    def upsert_sql(self) -> str:
        """
        Builds the INSERT ... ON CONFLICT DO UPDATE statement of the loader.

        Every column of UPSERT_COLUMNS is inserted from the parameter of the same name
        (:column); on conflict with CONFLICT_KEY, every column that is not part of the key
        is updated with the new value (EXCLUDED.column).

        Returns:
            str: Upsert statement for TABLE_NAME in DB_SCHEMA.

        Raises:
            ValueError: When the key is not among the columns or no column would be updated.
        """
        missing = [column for column in self.CONFLICT_KEY if column not in self.UPSERT_COLUMNS]
        updated = [column for column in self.UPSERT_COLUMNS if column not in self.CONFLICT_KEY]

        # Protección ante una configuración incoherente del loader
        if missing or not updated:
            raise ValueError(f"Invalid upsert configuration for table {self.TABLE_NAME}")

        columns = ",\n    ".join(self.UPSERT_COLUMNS)
        values = ",\n    ".join(f":{column}" for column in self.UPSERT_COLUMNS)
        updates = ",\n    ".join(f"{column} = EXCLUDED.{column}" for column in updated)

        return (
            f"INSERT INTO {DB_SCHEMA}.{self.TABLE_NAME} (\n    {columns}\n)\n"
            f"VALUES (\n    {values}\n)\n"
            f"ON CONFLICT ({', '.join(self.CONFLICT_KEY)}) DO UPDATE SET\n    {updates}"
        )

    def nulls_to_none(self, dataframe: pd.DataFrame) -> pd.DataFrame:
        """
        Replaces every empty value (NaN, NaT, None) with None, as the database driver expects.

        Args:
            dataframe (pd.DataFrame): DataFrame to convert.

        Returns:
            pd.DataFrame: Object DataFrame where empty values are None.
        """
        return dataframe.astype(object).where(pd.notnull(dataframe), None)

    def transform_dates(self, dataframe: pd.DataFrame) -> pd.DataFrame:
        """
        Converts the DATE_COLUMNS to dates; values that are not valid dates become empty.

        - DATES_AS_DATE = False: datetime values (DATE_DAYFIRST for day/month/year text).
        - DATES_AS_DATE = True: date values without time, and every empty value of the
          DataFrame is turned into None.

        Args:
            dataframe (pd.DataFrame): Transformed DataFrame.

        Returns:
            pd.DataFrame: DataFrame with the date columns converted.
        """
        if self.DATES_AS_DATE:
            for column in self.DATE_COLUMNS:
                dataframe[column] = pd.to_datetime(
                    dataframe[column],
                    errors="coerce",
                ).dt.date

            return self.nulls_to_none(dataframe)

        for column in self.DATE_COLUMNS:
            dataframe[column] = pd.to_datetime(
                dataframe[column],
                errors="coerce",
                dayfirst=self.DATE_DAYFIRST,
            )

            dataframe[column] = dataframe[column].where(
                dataframe[column].notna(),
                None,
            )

        return dataframe

    def debug_record(self, record: dict) -> None:
        """
        Logs the contents and lengths of a record that caused a database insertion error,
        flagging the fields longer than their MAX_LENGTHS limit.

        Args:
            record (dict): Database-ready record.
        """
        for field, value in record.items():

            if value is not None:

                length = len(str(value))
                limit = self.MAX_LENGTHS.get(field)

                LOGGER.error(
                    "%s -> value=%r length=%s limit=%s",
                    field,
                    value,
                    length,
                    limit,
                )

                if limit and length > limit:
                    LOGGER.error(
                        "!!! FIELD EXCEEDS LIMIT: %s",
                        field,
                    )

    def validate_lengths(self, dataframe: pd.DataFrame) -> None:
        """
        Checks that no value exceeds the maximum length of its field (MAX_LENGTHS).

        Fields are checked in MAX_LENGTHS order; empty values are not checked.

        Args:
            dataframe (pd.DataFrame): Transformed DataFrame.

        Raises:
            ValueError: On the first field with a value longer than its limit.
        """
        for field, size in self.MAX_LENGTHS.items():

            invalid = dataframe[
                dataframe[field].notna()
                & (dataframe[field].astype(str).str.len() > size)
            ]

            if not invalid.empty:
                LOGGER.error("Field %s exceeds limit %s", field, size)

                LOGGER.error(invalid[[field]].to_dict())

                raise ValueError(f"{field} exceeds maximum length {size}")
