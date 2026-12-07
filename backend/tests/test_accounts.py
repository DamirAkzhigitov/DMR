from urllib.parse import parse_qs, urlsplit

import pytest
from accounts.models import RegistrationAllowlist, User
from django.core import mail
from django.core.cache import cache
from rest_framework.test import APIClient

EMAIL = "player@example.test"
PASSWORD = "Bright-candle-71-wins"
NEW_PASSWORD = "Quiet-river-28-ascends"


@pytest.fixture
def client():
    cache.clear()
    return APIClient(enforce_csrf_checks=True)


def post(client, endpoint, data=None):
    csrf = client.get("/api/v1/account/session/").json()["csrfToken"]
    return client.post(
        f"/api/v1/account/{endpoint}/", data or {}, format="json", HTTP_X_CSRFTOKEN=csrf
    )


def emailed_fields():
    return {
        key: values[0] for key, values in parse_qs(urlsplit(mail.outbox[-1].body).fragment).items()
    }


def test_guest_cannot_post_without_csrf(client):
    session = client.get("/api/v1/account/session/")
    assert session.json()["player"] is None
    assert "no-store" in session.headers["Cache-Control"]
    assert (
        client.post("/api/v1/account/invite/", {"email": EMAIL}, format="json").status_code == 403
    )
    assert (
        post(
            client, "join", {"token": "forged", "handle": "player", "password": PASSWORD}
        ).status_code
        == 400
    )


@pytest.mark.django_db
def test_allowlisted_player_verifies_email_before_creating_account(client):
    assert post(client, "invite", {"email": EMAIL}).status_code == 202
    assert not mail.outbox
    RegistrationAllowlist.objects.create(email=EMAIL.upper())
    assert post(client, "invite", {"email": EMAIL}).status_code == 202
    assert len(mail.outbox) == 1
    assert not User.objects.filter(email=EMAIL).exists()
    signup = {**emailed_fields(), "handle": "dmr_player", "password": PASSWORD}
    assert post(client, "join", signup).status_code == 201
    assert post(client, "join", signup).status_code == 400
    assert User.objects.get(email=EMAIL).is_verified
    response = post(client, "sign-in", {"email": EMAIL.upper(), "password": PASSWORD})
    assert response.json()["player"] == {"handle": "dmr_player"}
    assert post(client, "sign-out").status_code == 204
    assert client.get("/api/v1/account/session/").json()["player"] is None


@pytest.mark.django_db
def test_removed_allowlist_entry_invalidates_registration_link(client):
    entry = RegistrationAllowlist.objects.create(email=EMAIL)
    assert post(client, "invite", {"email": EMAIL}).status_code == 202
    entry.delete()
    signup = {**emailed_fields(), "handle": "dmr_player", "password": PASSWORD}
    assert post(client, "join", signup).status_code == 400
    assert not User.objects.filter(email=EMAIL).exists()


@pytest.mark.django_db
def test_verified_player_can_reset_password_only_once(client):
    user = User.objects.create_user(EMAIL, "dmr_player", PASSWORD, is_verified=True)
    assert post(client, "reset-request", {"email": EMAIL}).status_code == 202
    reset = {**emailed_fields(), "password": NEW_PASSWORD}
    assert post(client, "reset", reset).status_code == 204
    assert post(client, "reset", reset).status_code == 400
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)
    assert post(client, "sign-in", {"email": EMAIL, "password": PASSWORD}).status_code == 400
    assert post(client, "sign-in", {"email": EMAIL, "password": NEW_PASSWORD}).status_code == 200
