import pandas as pd
from database.connection import Database
from loaders.base_loader import BaseLoader
from logger.logger import Logger
from sqlalchemy import text

LOGGER = Logger.get_logger(__name__)


class ManualTableLoader(BaseLoader):
    """
    Base class for the manual tables imported from the periodic folder
    (one Excel file per table).

    load() is the same for every manual table: transform -> validate ->
    empty values to None -> upsert of every record in a single transaction.
    Each loader defines its configuration (LABEL, COLUMN_MAP, upsert and
    length settings) and its own transform() and validate(), built with the
    helpers of this class.
    """

    # Nombre de la tabla en los mensajes; el Excel se llama <LABEL>.xlsx
    LABEL = ""

    # Columnas del Excel -> columnas de la tabla, en orden
    COLUMN_MAP: dict[str, str] = {}

    def __init__(self, database: Database):
        """
        Args:
            database (Database): Database connection.
        """
        self.database = database

    def load(self, dataframe: pd.DataFrame):
        """
        Loads the Excel data of the table into PostgreSQL.

        Args:
            dataframe (pd.DataFrame): DataFrame containing the Excel data.

        Raises:
            ValueError: If the required columns are missing or invalid data
                is found.
            Exception: If the database insertion fails.
        """
        LOGGER.info(
            "Preparing %s insertion. Records: %s",
            self.LABEL,
            len(dataframe),
        )

        dataframe = self.transform(dataframe)

        self.validate(dataframe)

        # Convert NaN / NaT to None real para PostgreSQL
        dataframe = self.nulls_to_none(dataframe)

        records = dataframe.to_dict(orient="records")

        sql = self.upsert_sql()

        with self.database.engine.begin() as connection:

            try:
                connection.execute(text(sql), records)

            except Exception as e:

                LOGGER.error("Error inserting %s data in batch", self.LABEL)

                if records:
                    self.debug_record(records[0])

                raise e

        LOGGER.info("%s insertion completed successfully", self.LABEL)

    def transform(self, dataframe: pd.DataFrame) -> pd.DataFrame:
        """
        Transforms the Excel data into the table structure.

        Args:
            dataframe (pd.DataFrame): Input Excel DataFrame.

        Returns:
            pd.DataFrame: Transformed DataFrame.
        """
        raise NotImplementedError

    def validate(self, dataframe: pd.DataFrame) -> None:
        """
        Validates the transformed data.

        Args:
            dataframe (pd.DataFrame): Transformed DataFrame.

        Raises:
            ValueError: If invalid data is detected.
        """
        raise NotImplementedError

    @staticmethod
    def normalize_column_names(dataframe: pd.DataFrame) -> pd.DataFrame:
        """
        Returns a copy whose column names have no leading/trailing spaces
        and no non-breaking spaces.

        Args:
            dataframe (pd.DataFrame): Input Excel DataFrame.

        Returns:
            pd.DataFrame: Copy with normalised column names.
        """
        dataframe = dataframe.copy()

        dataframe.columns = (
            dataframe.columns.astype(str)
            .str.replace(" ", " ", regex=False)
            .str.strip()
        )

        return dataframe

    def select_columns(self, dataframe: pd.DataFrame) -> pd.DataFrame:
        """
        Checks that every Excel column of COLUMN_MAP exists, keeps only those
        columns (in COLUMN_MAP order) and renames them to the table columns.

        Args:
            dataframe (pd.DataFrame): Input Excel DataFrame.

        Returns:
            pd.DataFrame: New DataFrame with the table columns.

        Raises:
            ValueError: If any required column is missing.
        """
        required_columns = list(self.COLUMN_MAP)

        missing_columns = [
            column for column in required_columns if column not in dataframe.columns
        ]

        if missing_columns:
            LOGGER.error(
                "Columns received from Excel: %s",
                list(dataframe.columns),
            )

            raise ValueError(
                f"Missing required columns in {self.LABEL}.xlsx: "
                + ", ".join(missing_columns)
            )

        dataframe = dataframe[required_columns].copy()

        return dataframe.rename(columns=self.COLUMN_MAP)

    @staticmethod
    def strip_text(dataframe: pd.DataFrame, columns) -> pd.DataFrame:
        """
        Converts the given columns to text and removes leading/trailing spaces.

        Args:
            dataframe (pd.DataFrame): Transformed DataFrame.
            columns (Iterable[str]): Columns to normalise.

        Returns:
            pd.DataFrame: Same DataFrame, modified in place.
        """
        for column in columns:
            dataframe[column] = dataframe[column].astype(str).str.strip()

        return dataframe

    def require_records(self, dataframe: pd.DataFrame) -> None:
        """
        Raises:
            ValueError: If the Excel file has no records.
        """
        if dataframe.empty:
            raise ValueError(f"{self.LABEL}.xlsx does not contain any records")

    @staticmethod
    def require_values(dataframe: pd.DataFrame, fields, blank_is_empty=True) -> None:
        """
        Checks, field by field and in order, that no value is empty.

        Args:
            dataframe (pd.DataFrame): Transformed DataFrame.
            fields (Iterable[str]): Mandatory fields.
            blank_is_empty (bool): True to treat blank text as empty, False to
                check only missing values (NaN / None).

        Raises:
            ValueError: On the first field with an empty value.
        """
        for field in fields:

            empty = dataframe[field].isna()

            if blank_is_empty:
                empty = empty | (dataframe[field].astype(str).str.strip() == "")

            invalid = dataframe[empty]

            if not invalid.empty:
                LOGGER.error(
                    "Empty %s values found: %s",
                    field,
                    invalid.to_dict(),
                )

                raise ValueError(f"{field} cannot be empty")

    @staticmethod
    def require_unique(dataframe: pd.DataFrame, field: str) -> None:
        """
        Checks that a field has no duplicated values.

        Raises:
            ValueError: If the field contains duplicated values.
        """
        duplicates = dataframe[dataframe[field].duplicated(keep=False)]

        if not duplicates.empty:
            LOGGER.error(
                "Duplicate %s values found: %s",
                field,
                duplicates[[field]].to_dict(),
            )

            raise ValueError(f"{field} contains duplicate values")
