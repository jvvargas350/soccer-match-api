from typing import Annotated

from fastapi import Path, Query

MAX_EXTERNAL_ID = 2_147_483_647
MIN_SEASON = 2000
MAX_SEASON = 2100

ExternalIdPath = Annotated[int, Path(gt=0, le=MAX_EXTERNAL_ID)]
ExternalIdQuery = Annotated[int, Query(gt=0, le=MAX_EXTERNAL_ID)]
OptionalExternalIdQuery = Annotated[int | None, Query(gt=0, le=MAX_EXTERNAL_ID)]
SeasonQuery = Annotated[int, Query(ge=MIN_SEASON, le=MAX_SEASON)]
OptionalSeasonQuery = Annotated[int | None, Query(ge=MIN_SEASON, le=MAX_SEASON)]
