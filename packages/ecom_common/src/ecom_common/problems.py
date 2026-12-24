"""Lỗi API theo API_GUIDELINES mục 4 (problem+json, có `code` để client xử lý).

    raise ProblemError(409, "OUT_OF_STOCK", "Biến thể var_123 chỉ còn 1",
                       errors=[{"field": "items[0].quantity", "code": "MAX_EXCEEDED"}])
"""

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ecom_common.auth import _trace_id, install_auth_error_handler


class ProblemError(Exception):
    def __init__(self, status: int, code: str, detail: str, *,
                 errors: list[dict] | None = None, headers: dict | None = None):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.errors = errors
        self.headers = headers

    def body(self) -> dict:
        out = {
            "type": f"https://errors.ecom.local/{self.code.lower().replace('_', '-')}",
            "title": HTTPStatus(self.status).phrase,
            "status": self.status,
            "code": self.code,
            "detail": self.detail,
            "trace_id": _trace_id(),
        }
        if self.errors:
            out["errors"] = self.errors
        return out


def not_found(what: str) -> ProblemError:
    return ProblemError(404, "NOT_FOUND", f"Không tìm thấy {what}")


def _response(exc: ProblemError) -> JSONResponse:
    return JSONResponse(exc.body(), status_code=exc.status, headers=exc.headers,
                        media_type="application/problem+json")


def _field(loc: tuple) -> str:
    out = ""
    for part in loc[1:]:  # bỏ "body" / "query" / "path"
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out


async def _problem_handler(_: Request, exc: ProblemError) -> JSONResponse:
    return _response(exc)


async def _validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Không đưa giá trị người dùng gửi vào phản hồi/log: có thể là địa chỉ, SĐT
    errors = [{"field": _field(e["loc"]), "code": e["type"].upper()} for e in exc.errors()]
    return _response(ProblemError(400, "INVALID_REQUEST", "Dữ liệu gửi lên không hợp lệ", errors=errors))


def install_problem_handlers(app: FastAPI) -> None:
    install_auth_error_handler(app)
    app.add_exception_handler(ProblemError, _problem_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
