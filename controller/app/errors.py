class AppError(Exception):
    status_code = 500
    error = "internal_error"

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class BadRequestError(AppError):
    status_code = 400
    error = "bad_request"


class NotFoundError(AppError):
    status_code = 404
    error = "not_found"


class ConflictError(AppError):
    status_code = 409
    error = "conflict"


class DeviceUnreachableError(AppError):
    status_code = 502
    error = "device_unreachable"


class DeviceTimeoutError(AppError):
    status_code = 504
    error = "device_timeout"
