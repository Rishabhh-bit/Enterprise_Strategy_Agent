from esa.email import EmailMessage


class FakeEmailProvider:
    """In-memory email capture for pytest runs."""

    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    def send(self, msg: EmailMessage) -> None:
        self.sent.append(msg)
