from django.db.models import Q
from rest_framework.filters import BaseFilterBackend


def build_cyrillic_search_query(search, search_fields):
    query = Q()
    for term in search.split():
        term_query = Q()
        for variant in {term, term.capitalize(), term.upper(), term.lower()}:
            for field in search_fields:
                term_query |= Q(**{f"{field}__contains": variant})
        query &= term_query
    return query


class CyrillicSearchFilter(BaseFilterBackend):
    search_param = "search"

    def filter_queryset(self, request, queryset, view):
        search_fields = getattr(view, "search_fields", None)
        search = (request.query_params.get(self.search_param) or "").strip()
        if not search or not search_fields:
            return queryset

        return queryset.filter(build_cyrillic_search_query(search, search_fields)).distinct()
