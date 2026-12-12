"""Application errors. The interface layer maps each one to an HTTP status."""


class ApplicationError(Exception):
    pass


class NotAuthenticated(ApplicationError):
    """Bad login details, or a missing, expired, or revoked token. One generic message."""


class Forbidden(ApplicationError):
    pass


class PasswordChangeRequired(Forbidden):
    """The account must change its password before anything else works."""


class NotFound(ApplicationError):
    pass


class Conflict(ApplicationError):
    pass
