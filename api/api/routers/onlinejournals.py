from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from api import specialists
from api.academic_disciplines import get_onlinejournals_academic_disciplines
from api.clients.solr_client import NotFoundError
from api.metrics import REQUEST_HISTOGRAM
from api.onlinejournals_record import record_for
from api.onlinejournals_results import (
    get_onlinejournals_browse_academic_discipline,
    get_onlinejournals_results,
)
from api.schemas import main as schemas

router = APIRouter(prefix="/onlinejournals", tags=["onlinejournals"])


@router.get(
    "/records/{id}",
    responses={
        404: {
            "description": "Bad request: The record was not found",
            "model": schemas.Response404,
        }
    },
    response_model_exclude_none=True,
    response_model_exclude_defaults=True,
)
@REQUEST_HISTOGRAM.labels(datastore="onlinejournals", route="record").time()
async def get_record(id: str) -> schemas.OnlinejournalsRecord:
    """
    Gets a record from catalog solr. The record is fetched by the solr id, which
    is the mms_id for an Alma record or a htid with a 11 prefix for a HathiTrust
    record
    """
    try:
        result = await record_for(id)
        return result
    except NotFoundError:
        raise HTTPException(status_code=404, detail="Item not found")


@REQUEST_HISTOGRAM.labels(datastore="onlinejournals", route="results").time()
@router.get(
    "/search",
    response_model_exclude_none=True,
    response_model_exclude_defaults=True,
)
async def get_search_results(
    query: str = "",
    offset: int = 0,
    limit: int = 10,
    filters: Annotated[list[str] | None, Query()] = None,
    include_filters: bool = True,
    sort: schemas.Sort = schemas.Sort.relevance,
) -> schemas.OnlinejournalsResults:
    """
    Does a search in catalog solr
    """
    results = await get_onlinejournals_results(
        {
            "query": query,
            "offset": offset,
            "limit": limit,
            "filters": filters or [],
            "include_filters": include_filters,
            "sort": sort,
        }
    )
    return results


@REQUEST_HISTOGRAM.labels(datastore="onlinejournals", route="specialists").time()
@router.get(
    "/specialists",
    response_model_exclude_none=True,
    response_model_exclude_defaults=True,
)
async def get_specialists(
    query: str = "",
    filters: Annotated[list[str] | None, Query()] = None,
) -> schemas.Specialists:
    """
    Looks up specialists associated with given query
    """
    results = await specialists.get_specialists(
        "onlinejournals",
        {
            "query": query,
            "filters": filters or [],
        },
    )
    return results


@router.get("/academic_disciplines")
async def get_academic_disciplines() -> list[schemas.BrowseAcademicDiscipline]:
    return await get_onlinejournals_academic_disciplines()


@REQUEST_HISTOGRAM.labels(
    datastore="onlinejournals", route="browse_academic_discipline"
).time()
@router.get(
    "/browse_academic_discipline/{academic_discipline}",
    response_model_exclude_none=True,
)
async def get_browse_academic_discipline(
    academic_discipline: str, offset: int = 0, limit: int = 10
) -> schemas.OnlinejournalsResults:
    return await get_onlinejournals_browse_academic_discipline(
        {"limit": limit, "offset": offset, "academic_discipline": academic_discipline}
    )
