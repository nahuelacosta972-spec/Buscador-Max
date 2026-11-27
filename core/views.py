import hashlib
from datetime import timedelta
from django.contrib.auth.views import LoginView
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import render
from django.http import JsonResponse
from django.utils import timezone
from django.db import transaction
from .models import LoginAttempt, Operator

class OperatorLoginForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff or not Operator.objects.filter(user=user, client__active=True).exists():
            raise ValidationError("Acceso no autorizado", code="invalid_login")

class PrivateLogin(LoginView):
    template_name = "core/login.html"
    authentication_form = OperatorLoginForm
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        # Do not trust forwarded headers. The direct peer is the throttle identity.
        digest = hashlib.sha256((request.META.get("REMOTE_ADDR", "") + "|" +
                                  request.POST.get("username", "")[:150]).encode()).hexdigest()
        now = timezone.now()
        with transaction.atomic():
            obj, _ = LoginAttempt.objects.get_or_create(digest=digest, defaults={"started_at": now})
            obj = LoginAttempt.objects.select_for_update().get(pk=obj.pk)
            if now - obj.started_at > timedelta(minutes=15):
                obj.started_at, obj.count = now, 0
            if obj.count >= 10:
                return render(request, self.template_name, {"throttled": True}, status=429)
            obj.count += 1
            obj.save()
        return super().post(request, *args, **kwargs)

def is_operator(user):
    return user.is_active and user.is_staff and Operator.objects.filter(user=user, client__active=True).exists()

@login_required
@user_passes_test(is_operator)
def panel(request):
    return render(request, "core/panel.html")

@login_required
@user_passes_test(is_operator)
def openapi(request):
    from .api import api
    return JsonResponse(api.get_openapi_schema())

@login_required
@user_passes_test(is_operator)
def docs(request):
    return render(request, "core/docs.html")
