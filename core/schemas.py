from typing import Annotated, Literal
from ninja import Schema
from pydantic import ConfigDict, Field, field_validator
from .auth import PERMISSIONS

class StrictSchema(Schema):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

Short = Annotated[str, Field(min_length=1, max_length=120)]
Id = Annotated[str, Field(min_length=1, max_length=40)]

class SearchIn(StrictSchema):
    name: str = Field(min_length=2, max_length=300)
    profile: str = Field(default="universal", pattern=r"^[a-z0-9_-]{1,50}$")
    brand: str = Field(default="", max_length=120)
    manufacturer_code: str = Field(default="", max_length=100)
    barcode: str = Field(default="", max_length=80)
    attributes: dict[str, str] = Field(default_factory=dict, max_length=40)
    limit: int = Field(default=20, ge=1, le=50)

    @field_validator("attributes")
    @classmethod
    def attributes_bounded(cls, value):
        if any(len(k) > 40 or len(v) > 200 for k, v in value.items()):
            raise ValueError("Atributos demasiado extensos")
        return value

class BatchIn(StrictSchema):
    kind: Literal["products", "images"] = "products"
    searches: list[SearchIn] = Field(min_length=1, max_length=25)

class ClientIn(StrictSchema):
    name: Short
    active: bool = True
    profiles: list[str] = Field(min_length=1, max_length=20)
    sources: list[int] = Field(default_factory=list, max_length=4)
    permissions: list[str] = Field(default_factory=lambda: ["search", "library"])
    per_minute: int = Field(default=30, ge=0, le=10000)
    per_day: int = Field(default=1000, ge=0, le=1000000)
    storage_limit: int = Field(default=1024**3, ge=0, le=1024**4)
    max_concurrent: int = Field(default=1, ge=1, le=4)
    configuration: dict = Field(default_factory=dict)

    @field_validator("configuration")
    @classmethod
    def configuration_known(cls, value):
        if set(value) - {"cache_seconds"}:
            raise ValueError("Configuración desconocida")
        if "cache_seconds" in value and (type(value["cache_seconds"]) is not int or not 0 <= value["cache_seconds"] <= 86400):
            raise ValueError("Duración de caché inválida")
        return value

    @field_validator("permissions")
    @classmethod
    def permissions_known(cls, value):
        if not set(value).issubset(PERMISSIONS):
            raise ValueError("Permiso desconocido")
        return sorted(set(value))

class KeyIn(StrictSchema):
    client_id: Id
    label: Short
    permissions: list[str]

class ProfileIn(StrictSchema):
    slug: str = Field(pattern=r"^[a-z0-9_-]{1,50}$")
    name: Short
    description: str = Field(default="", max_length=300)
    rules: dict

class SourceIn(StrictSchema):
    name: Short
    kind: Literal["searxng", "catalog"]
    base_url: str = Field(max_length=1000)
    enabled: bool = False
    terms_accepted: bool = False
    import_allowed: bool = False
    trusted_internal: bool = False
    usage_notes: str = Field(default="", max_length=500)
    interval_seconds: int = Field(default=2, ge=1, le=86400)

class ImportIn(StrictSchema):
    candidate_id: Id
    rights: str = Field(min_length=10, max_length=500)

class ApprovalIn(StrictSchema):
    state: Literal["approved", "rejected", "pending"]
    visual_confirmed: bool = False
    rights_confirmed: bool = False

class ShareIn(StrictSchema):
    clients: list[str] = Field(max_length=100)

class ProductIn(StrictSchema):
    client_id: Id
    source_id: int | None = None
    name: str = Field(min_length=2, max_length=500)
    brand: str = Field(default="", max_length=120)
    attributes: dict[str, str] = Field(default_factory=dict, max_length=40)
    url: str = Field(default="", max_length=2000)
    image_url: str = Field(default="", max_length=2000)
    manufacturer_code: str = Field(default="", max_length=100)
    barcode: str = Field(default="", max_length=80)


class OriginalIn(StrictSchema):
    expected_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    rights: str = Field(min_length=10, max_length=500)
    visual_confirmed: bool
    rights_confirmed: bool


class ThumbnailBatchIn(StrictSchema):
    candidate_ids: list[Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]] = Field(min_length=1, max_length=10)
