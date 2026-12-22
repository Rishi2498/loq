from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi import Request
from fastapi.responses import JSONResponse

from config.settings import settings

logger = logging.getLogger("LoqAI.API")


# ---------------------------------------------------------
# API Exception
# ---------------------------------------------------------

class APIException(Exception):

    def __init__(

        self,

        message: str,

        status_code: int = 500,

    ):

        self.message = message

        self.status_code = status_code

        super().__init__(message)


# ---------------------------------------------------------
# Register Exception Handlers
# ---------------------------------------------------------

def register_exception_handlers(

    app: FastAPI,

):

    @app.exception_handler(APIException)

    async def api_exception_handler(

        request: Request,

        exc: APIException,

    ):

        return JSONResponse(

            status_code=exc.status_code,

            content={

                "success": False,

                "error": exc.message,

            },

        )

    @app.exception_handler(Exception)

    async def unhandled_exception(

        request: Request,

        exc: Exception,

    ):

        # Full detail goes to the server log only; clients get a generic
        # message so internal paths and driver errors are never exposed.
        logger.error(
            "Unhandled API exception on %s %s",
            request.method,
            request.url.path,
            exc_info=exc,
        )

        # Starlette runs this handler outside CORSMiddleware, so allowed
        # origins must be echoed here for the browser to read the 500.
        headers = {}

        origin = request.headers.get("origin")

        if origin and origin in settings.cors_origins:

            headers["access-control-allow-origin"] = origin

            headers["vary"] = "Origin"

        return JSONResponse(

            status_code=500,

            headers=headers,

            content={

                "success": False,

                "error": "Internal server error.",

            },

        )