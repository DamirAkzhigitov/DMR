from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import RegistrationAllowlist, User, canonical_email

INVITE_SALT = "dmr-registration-v1"


class Address(serializers.Serializer):
    email = serializers.EmailField(max_length=254)

    def validate_email(self, value):
        return canonical_email(value)


class Credentials(Address):
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class NewAccount(serializers.Serializer):
    token = serializers.CharField(max_length=1024)
    handle = serializers.RegexField(r"\A[A-Za-z0-9_]{3,24}\Z")
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class ResetPassword(serializers.Serializer):
    token = serializers.CharField(max_length=128)
    uid = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    password = serializers.CharField(max_length=128, trim_whitespace=False)


def validated(serializer_class, request):
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def check_password(password, user):
    try:
        validate_password(password, user)
    except ValidationError as exc:
        raise serializers.ValidationError({"password": exc.messages}) from exc


def send_link(email, path, subject, **fields):
    url = f"{settings.PUBLIC_ORIGIN}/{path}#{urlencode(fields)}"
    send_mail(subject, url, settings.DEFAULT_FROM_EMAIL, [email])


def session_payload(user):
    return {
        "player": {"handle": user.handle} if user.is_authenticated and user.is_verified else None
    }


@method_decorator(never_cache, name="dispatch")
@method_decorator(csrf_protect, name="dispatch")
class AccountView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "account"


class SessionView(AccountView):
    throttle_classes = []

    def get(self, request):
        return Response({**session_payload(request.user), "csrfToken": get_token(request)})


class SignIn(AccountView):
    def post(self, request):
        user = authenticate(request, **validated(Credentials, request))
        if user is None or not user.is_verified:
            return Response(
                {"detail": _("Invalid sign-in details.")}, status=status.HTTP_400_BAD_REQUEST
            )
        login(request, user)
        return Response({**session_payload(user), "csrfToken": get_token(request)})


class SignOut(AccountView):
    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RequestInvite(AccountView):
    throttle_scope = "email"

    def post(self, request):
        email = validated(Address, request)["email"]
        if (
            RegistrationAllowlist.objects.filter(email=email).exists()
            and not User.objects.filter(email=email).exists()
        ):
            token = signing.dumps(email, salt=INVITE_SALT)
            send_link(email, "join", _("Complete your DMR registration"), token=token)
        return Response(status=status.HTTP_202_ACCEPTED)


class CompleteInvite(AccountView):
    def post(self, request):
        data = validated(NewAccount, request)
        try:
            email = signing.loads(data["token"], salt=INVITE_SALT, max_age=3600)
        except signing.BadSignature as exc:
            raise serializers.ValidationError(
                {"detail": _("This registration link is invalid or expired.")}
            ) from exc
        handle = data["handle"]
        password = data["password"]
        with transaction.atomic():
            eligible = RegistrationAllowlist.objects.select_for_update().filter(email=email).first()
            if not eligible or User.objects.filter(email=email).exists():
                raise serializers.ValidationError(
                    {"detail": _("This registration link can no longer be used.")}
                )
            check_password(password, User(email=email, handle=handle))
            try:
                with transaction.atomic():
                    User.objects.create_user(email, handle, password, is_verified=True)
            except IntegrityError as exc:
                raise serializers.ValidationError(
                    {"handle": _("This handle is unavailable.")}
                ) from exc
        return Response(status=status.HTTP_201_CREATED)


class RequestReset(AccountView):
    throttle_scope = "email"

    def post(self, request):
        email = validated(Address, request)["email"]
        user = User.objects.filter(email=email, is_active=True, is_verified=True).first()
        if user and user.has_usable_password():
            send_link(
                email,
                "reset",
                _("Reset your DMR password"),
                uid=user.pk,
                token=default_token_generator.make_token(user),
            )
        return Response(status=status.HTTP_202_ACCEPTED)


class CompleteReset(AccountView):
    def post(self, request):
        data = validated(ResetPassword, request)
        with transaction.atomic():
            user = (
                User.objects.select_for_update()
                .filter(pk=data["uid"], is_active=True, is_verified=True)
                .first()
            )
            if user is None or not default_token_generator.check_token(user, data["token"]):
                raise serializers.ValidationError(
                    {"detail": _("This reset link is invalid or expired.")}
                )
            check_password(data["password"], user)
            user.set_password(data["password"])
            user.save(update_fields=["password"])
        return Response(status=status.HTTP_204_NO_CONTENT)
