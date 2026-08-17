from __future__ import annotations

import traceback

from fastapi import FastAPI
from fastapi import Request
from fastapi.responses import JSONResponse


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

        traceback.print_exc()

        return JSONResponse(

            status_code=500,

            content={

                "success": False,

                "error": str(exc),

            },

        )