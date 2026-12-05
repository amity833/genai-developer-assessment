class InputError(ValueError):
    """A problem with the uploaded file. The code lets the UI show it in the chosen language."""

    def __init__(self, code: str, message: str, **params):
        super().__init__(message)
        self.code = code
        self.params = params
