"""Errors that carry a message written for the person using the app."""


class FriendlyError(Exception):
    """A problem the user can fix themselves (wrong file, file open in Excel, typo in mapping.json...).

    The message is shown as-is in the app, so it is written in plain language.
    """

    def __init__(self, message: str, title: str = "Something needs your attention") -> None:
        super().__init__(message)
        self.title = title
        self.message = message
