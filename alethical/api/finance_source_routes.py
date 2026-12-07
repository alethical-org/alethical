"""Apply current source access after rendering JSON, including previously saved evidence."""

import json

from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse


class FinanceSourceRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def with_source_access(request):
            response = await handler(request)
            sources = getattr(request.state, "finance_reader_sources", None)
            if (
                sources is not None
                and response.status_code < 300
                and response.media_type == "application/json"
                and response.body
            ):

                def render():
                    return JSONResponse(sources.project(json.loads(response.body))).body

                response.body = await run_in_threadpool(render)
                response.headers["content-length"] = str(len(response.body))
            return response

        return with_source_access
