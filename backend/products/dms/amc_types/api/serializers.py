"""DMS's own serializers for AMC Types (2026-12-17). Same shapes as SMS's; separate on purpose."""

from __future__ import annotations

from rest_framework import serializers

from products.sms.site_services.models import (
    AmcPlanType,
)


def territory_name(serializer, territory_id) -> str:
    """
    A territory's name, looked up once per territory per response (cached on
    the root serializer): the root shows the organisation's name.
    """
    from core.organizations.models import Territory

    cache = serializer.root.__dict__.setdefault("_territory_names", {})
    if territory_id not in cache:
        place = Territory.objects.select_related("organization").filter(id=territory_id).first()
        cache[territory_id] = place.display_name if place else ""
    return cache[territory_id]


def amc_type_documents(serializer, plan_type: AmcPlanType) -> list[dict]:
    """A type's documents with their addresses (Q48: public to whoever has one)."""
    request = serializer.context.get("request")
    return [
        {
            "id": str(doc.id),
            "title": doc.title,
            "url": request.build_absolute_uri(doc.file.url) if request else doc.file.url,
            "created_at": doc.created_at,
        }
        for doc in plan_type.documents.all()
    ]


class AmcTypeWriteSerializer(serializers.Serializer):
    """
    New / Edit AMC Type. Name unique and required: the services' rules.
    `territory_id` is New only (where it is filed; the view checks it is a
    place this person may file at) and IGNORED on Edit: a type never moves.
    """

    territory_id = serializers.UUIDField(required=False, allow_null=True)
    name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    description = serializers.CharField(max_length=255, required=False, allow_blank=True)
    covers_parts = serializers.BooleanField(required=False)
    is_active = serializers.BooleanField(required=False)
    clauses = serializers.ListField(
        child=serializers.CharField(allow_blank=True), required=False, allow_null=True
    )


class AmcTypeDocumentWriteSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255, required=False, allow_blank=True)
    file = serializers.FileField()


class AmcTypeRecordSerializer(serializers.ModelSerializer):
    """
    An AMC type on Masters -> AMC Types: its clauses in order, its documents,
    and how many plans are on it (a type in use is made inactive, not deleted).

    WHERE IT IS FILED (2026-12-08): `territory_id`, `territory_name` (the
    organisation's name for the root) and `editable` -- False for a type above
    this person's places, which they see and may not change.
    """

    territory_name = serializers.SerializerMethodField()
    editable = serializers.SerializerMethodField()
    clauses = serializers.SerializerMethodField()
    documents = serializers.SerializerMethodField()
    plan_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = AmcPlanType
        fields = [
            "id",
            "territory_id",
            "territory_name",
            "editable",
            "name",
            "description",
            "covers_parts",
            "is_active",
            "clauses",
            "documents",
            "plan_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_territory_name(self, obj: AmcPlanType) -> str:
        return territory_name(self, obj.territory_id)

    def get_editable(self, obj: AmcPlanType) -> bool:
        from shared.base_models import NOT_SET, allowed_territories

        allowed = allowed_territories.get()
        if allowed is NOT_SET:
            return False
        return allowed is None or obj.territory_id in allowed

    def get_clauses(self, obj: AmcPlanType) -> list[dict]:
        return [{"id": str(c.id), "text": c.text} for c in obj.clauses.all()]

    def get_documents(self, obj: AmcPlanType) -> list[dict]:
        return amc_type_documents(self, obj)
