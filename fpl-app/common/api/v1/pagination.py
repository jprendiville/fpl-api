from rest_framework.pagination import PageNumberPagination

from fpl.properties.properties import get_properties


class ConfiguredPagination(PageNumberPagination):
    def get_page_size(self, request):
        return get_properties().page_size

    def get_paginated_response(self, data):
        response = super().get_paginated_response(data)
        response.data["page_size"] = self.page.paginator.per_page
        return response

    def get_paginated_response_schema(self, schema):
        result = super().get_paginated_response_schema(schema)
        result["properties"]["page_size"] = {"type": "integer", "minimum": 1}
        result["required"].append("page_size")
        return result
