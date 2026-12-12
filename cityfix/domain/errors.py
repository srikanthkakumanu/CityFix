"""Domain errors. Application and interface layers translate these; the domain never knows how."""


class DomainError(Exception):
    """Base class for rule violations."""


class ValidationError(DomainError):
    """A value breaks a domain rule (for example a password shorter than 8 characters)."""


class InvalidTransition(DomainError):
    """A state change the issue lifecycle does not allow."""
