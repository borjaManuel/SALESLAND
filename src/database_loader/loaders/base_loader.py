import pandas as pd

from logger.logger import Logger

LOGGER = Logger.get_logger(__name__)


class BaseLoader:
    """
    Base class providing common functionality for data loaders.

    This class contains reusable transformation methods that can be
    extended by specific loaders to process and prepare data before
    loading it into the target database.
    """

    # Longitud máxima de cada campo: cada loader define la suya
    MAX_LENGTHS: dict[str, int] = {}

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
