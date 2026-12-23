import httpx

from api.onlinejournals_record import Record
from api.results import BaseFilter, BaseResults, FilterHandler, SolrFilterQuery
from api.services import S


async def get_onlinejournals_results(query_params: dict):
    parser_params = {
        "query": query_params["query"],
        "start": query_params["offset"],
        "rows": query_params["limit"],
        "fq[]": FilterQuery(query_params).query(),
        "sort": BaseResults.sort_map[query_params["sort"]],
        "include_facets": query_params["include_filters"],
    }
    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.get(
            f"{S.parser_url}/onlinejournals/search", params=parser_params
        )
    return Results(data=response.json(), query_params=query_params)


async def get_onlinejournals_browse_academic_discipline(query_params: dict):
    parser_params = {
        "start": query_params["offset"],
        "rows": query_params["limit"],
    }

    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.get(
            f"{S.parser_url}/onlinejournals/browse_academic_discipline/{query_params['academic_discipline']}",
            params=parser_params,
        )
    return Results(
        data=response.json(),
        query_params=query_params,
        recommended_academic_discipline=query_params["academic_discipline"],
    )


filter_handler = FilterHandler(
    {
        "subject": "topicStr",
        "language": "language",
        "place_of_publication": "place_of_publication",
        "academic_discipline": "hlb3Str",
    }
)


class Results(BaseResults):
    fh = filter_handler

    def __init__(
        self, data: dict, query_params: dict, recommended_academic_discipline=None
    ):
        self.data = data
        self.query_params = query_params
        self.recommended_academic_discipline = recommended_academic_discipline

    @property
    def records(self):
        return [
            Record.create(
                data=data,
                recommended_academic_discipline=self.recommended_academic_discipline,
            )
            for data in self.data["response"]["docs"]
        ]

    @property
    def filters(self):
        if self.query_params.get("include_filters", True) is False:
            return None
        facet_fields = self.data["facet_counts"]["facet_fields"]

        result = []
        for f, v in facet_fields.items():
            if f in self.fh.facet_to_filter:
                result.append(Filter(field=f, values=v))

        return result


class FilterQuery(SolrFilterQuery):
    fh = filter_handler

    def query(self):
        result = []
        for field, values in self.facets.items():
            result.append(self.basic_facet(field, values))

        return result


class Filter(BaseFilter):
    fh = filter_handler
