"""Helpers shared by the API tests."""

import re

from app.mailer import Email

_TOKEN = re.compile(r"token=([\w-]+)")


class Outbox(list[Email]):
    """A fake mailer that keeps what it was asked to send."""

    def send(self, email: Email) -> None:
        self.append(email)

    def to(self, address: str) -> list[Email]:
        return [email for email in self if email.to == address.lower()]

    def last_token(self, address: str) -> str:
        """The token in the last link sent to this address."""
        return _TOKEN.findall(self.to(address)[-1].text)[-1]


def signup(client, data: dict, prefix: str = ""):
    """Register, then open the verification link: the client ends up logged in and verified."""
    response = client.post(f"{prefix}/auth/register", json=data)
    assert response.status_code == 202, response.text
    token = client.outbox.last_token(data["email"])
    response = client.post(f"{prefix}/auth/verify-email", json={"token": token})
    assert response.status_code == 200, response.text
    return response
