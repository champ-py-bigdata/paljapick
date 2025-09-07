from django.conf import settings
from django.db import models
from django.utils import timezone
from django.core.serializers.json import DjangoJSONEncoder


class UserSaju(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saju_profile")
    result = models.JSONField(default=dict, encoder=DjangoJSONEncoder, blank=True)
    completed_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"SajuProfile<{self.user.email}>"
