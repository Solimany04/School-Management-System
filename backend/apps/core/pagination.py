from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """?page=N&page_size=M. The frontend client sends page_size, so we must opt in to it."""

    page_size = 10  # same as ITEM_PER_PAGE in frontend/src/lib/settings.ts
    page_size_query_param = "page_size"  # PageNumberPagination ignores page_size unless set
    max_page_size = 100  # cap it so one request can't dump a whole table
