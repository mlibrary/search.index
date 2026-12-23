import json
import re
from datetime import datetime, timedelta
from types import MappingProxyType

import httpx

from api.clients.solr_client import WebsiteSolrClient
from api.csl import BaseCSL
from api.entities import LinkField
from api.results import BaseFilter, BaseResults, FilterHandler, SolrFilterQuery
from api.services import S
from api.solr import SolrDocProcessor


async def record_for(id: str):
    data = await WebsiteSolrClient().get_record(id)
    return Record(data)


async def get_results(query_params: dict):
    parser_params = {
        "query": query_params["query"],
        "start": query_params["offset"],
        "rows": query_params["limit"],
        "fq[]": FilterQuery(query_params).query(),
        "sort": Results.sort_map[query_params["sort"]],
        "include_facets": query_params["include_filters"],
    }
    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.get(
            f"{S.parser_url}/databases/search", params=parser_params
        )
    return Results(data=response.json(), query_params=query_params)


async def get_browse_academic_discipline(query_params: dict):
    parser_params = {
        "start": query_params["offset"],
        "rows": query_params["limit"],
    }

    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.get(
            f"{S.parser_url}/databases/browse_academic_discipline/{query_params['academic_discipline']}",
            params=parser_params,
        )
    return Results(
        data=response.json(),
        query_params=query_params,
        recommended_academic_discipline=query_params["academic_discipline"],
    )


filter_handler = FilterHandler(
    {
        "academic_discipline": "og_groups_both",
        "access_type": "smfield_access_type",
        "database_type": "category",
    }
)


class Results(BaseResults):
    sort_map = MappingProxyType(
        {
            "relevance": "score desc",
            "title_asc": "sort_title asc",
            "title_desc": "sort_title desc",
        }
    )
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
            Record(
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


class Record:
    def __init__(
        self,
        data: dict,
        recommended_academic_discipline=None,
    ):
        self.data = data
        self.solr_processor = SolrDocProcessor(data)
        self.recommended_academic_discipline = recommended_academic_discipline

    @property
    def id(self):
        return self._get("id", kind="plain")

    @property
    def recommended_resource(self):
        if self.recommended_academic_discipline:
            normalized_ad = re.sub(
                r"\s+", "_", self.recommended_academic_discipline
            ).lower()
            result = SolrDocProcessor(self.data).get(f"isfield-order-{normalized_ad}")

            if type(result) is int:
                return result < 100
            return False

    @property
    def title(self):
        return self._get("title")

    # this is probably wrong
    @property
    def description(self):
        return self._get("body")

    @property
    def brief_description(self):
        return self._get("teaser")

    @property
    def type(self):
        return self._get("category", kind="list")

    @property
    def access_type(self):
        return self._get("smfield_access_type")

    @property
    def alt_title(self):
        return self._get("alt")

    @property
    def coverage(self):
        return self._get("smfield_coverage")

    @property
    def special_message(self):
        special_message = self._get("ssfield_special_message")
        if special_message:
            date_format = "%Y-%m-%dT$H:%M:%SZ"
            start_raw = self._get("special_message_start", kind="plain")
            end_raw = self._get("special_message_end", kind="plain")
            if start_raw:
                start = datetime.strptime(start_raw, date_format)
            else:
                start = datetime.now() - timedelta(days=1)

            if end_raw:
                end = datetime.strptime(end_raw, date_format)
            else:
                end = datetime.now() + timedelta(days=1)

            now = datetime.now()
            if start < now < end:
                return special_message
        return []

    @property
    def more_information(self):
        result = []
        for link in self._get("smfield_help_links", kind="list"):
            link = json.loads(link)
            result.append(LinkField(text=link["text"], url=link["href"]))
        return result

    @property
    def platform(self):
        return self._get("smfield_platform")

    @property
    def new(self):
        return bool(self._get("new", kind="plain"))

    @property
    def trial(self):
        return bool(self._get("bsfield_trial", kind="plain"))

    @property
    def permalink(self):
        return self._get("ssfield_permalink", kind="plain")

    @property
    def academic_discipline(self):
        return self._get("smfield_taxonomy_delimited", kind="academic_discipline")

    @property
    def citation(self):
        return Citation(self.data)

    def _get(self, field: str, kind: str = "text_field"):
        return self.solr_processor.get_kind(field, kind)


class TaggedCitation:
    TAG_MAPPING = (
        {"field": "id", "ris": ["ID"], "meta": ["id"]},
        {"field": "title", "ris": ["T1", "TI"], "meta": ["title"]},
        {"field": "ssfield_special_message", "ris": ["N2"], "meta": []},
        {"field": "permalink", "ris": ["L2"], "meta": []},
        {"field": "alt", "ris": ["J2"], "meta": []},
        {"field": "teaser", "ris": ["N2"], "meta": []},
        {"field": "body", "ris": ["N2"], "meta": []},
        {"field": "taxonomy_name", "ris": ["KY"], "meta": ["keywords"]},
    )

    def __init__(self, doc):
        self.doc = doc

    def to_list(self, tag_mapping=TAG_MAPPING):
        result = self._non_record_tags()
        for element in tag_mapping:
            contents = self.doc.get(element["field"])
            if contents is None:
                continue
            elif type(contents) is str:
                contents = [contents]
            for content in contents:
                result.append(
                    {
                        "content": content,
                        "ris": element.get("ris", []),
                        "meta": element.get("meta", []),
                    }
                )
        result += self._end_record_tag()
        return result

    def _non_record_tags(self):
        return [
            {
                "content": "DBASE",
                "ris": ["TY"],
                "meta": [],
            },
            {
                "content": "U-M Database Search",
                "ris": ["DB"],
                "meta": [],
            },
            {
                "content": "University of Michigan Library",
                "ris": ["DP"],
                "meta": [],
            },
            {
                "content": datetime.now().strftime("%Y-%m-%d"),
                "ris": ["Y2"],
                "meta": ["online_date"],
            },
        ]

    def _end_record_tag(self):
        return [
            {
                "content": "",
                "ris": ["ER"],
                "meta": [],
            },
        ]


class CSL(BaseCSL):
    def __init__(self, doc):
        self.doc = doc

    @property
    def id(self):
        return self.doc.get("id")

    @property
    def title(self):
        return self.doc.get("title")


class Citation:
    def __init__(self, doc):
        self.doc = doc

    @property
    def tagged(self):
        return TaggedCitation(self.doc).to_list()

    @property
    def csl(self):
        return CSL(self.doc)


class FilterQuery(SolrFilterQuery):
    fh = filter_handler

    def query(self):
        result = []
        for field, values in self.facets.items():
            result.append(self.basic_facet(field, values))

        return result


class Filter(BaseFilter):
    fh = filter_handler
