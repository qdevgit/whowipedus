"""Errors that cross layers."""


class RequestRejected(Exception):
    """The request can't be served as asked. The message says why and is safe to show the user.

    Core and adapters raise it; channels reply with its message. Any other exception is a bug or
    an outage: channels log it and reply with a generic error.
    """
