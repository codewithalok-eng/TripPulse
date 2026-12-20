import uuid

from django.db import models


class UUIDModel(models.Model):
    """Abstract base model using UUID primary keys to avoid sequential ID enumeration."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class TimeStampedModel(models.Model):
    """Abstract base model tracking creation and update timestamps."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class BaseModel(UUIDModel, TimeStampedModel):
    """Standard abstract base combining UUID PK and timestamps."""

    class Meta:
        abstract = True


class TenantQuerySet(models.QuerySet):
    """QuerySet enforcing explicit organization scoping for tenant-owned models."""

    def for_organization(self, organization_id: uuid.UUID | str) -> "TenantQuerySet":
        if organization_id is None:
            raise ValueError("organization_id must not be None when scoping tenant queries.")
        return self.filter(organization_id=organization_id)


class TenantManager(models.Manager):
    """Manager exposing tenant-scoped query helpers."""

    def get_queryset(self) -> TenantQuerySet:
        return TenantQuerySet(self.model, using=self._db)

    def for_organization(self, organization_id: uuid.UUID | str) -> TenantQuerySet:
        return self.get_queryset().for_organization(organization_id)


class TenantScopedModel(BaseModel):
    """Abstract base model for all organization-owned entities."""

    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        db_index=True,
    )

    objects = TenantManager()

    class Meta:
        abstract = True


class SystemConfiguration(BaseModel):
    """Database-backed platform-level configuration key/value store."""

    key = models.CharField(max_length=120, unique=True)
    value = models.JSONField(default=dict)
    description = models.TextField(blank=True)

    class Meta:
        db_table = "core_system_configuration"
        ordering = ["key"]

    def __str__(self) -> str:
        return self.key
