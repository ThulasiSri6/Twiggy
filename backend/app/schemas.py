"""Explicit API allowlists for identity and the competition profile format."""

from typing import Annotated, Literal, Self

from email_validator import EmailNotValidError, validate_email
from pydantic import (
    BaseModel, ConfigDict, Field, SecretStr, StringConstraints, field_validator, model_validator,
)

CITY_CENTRES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}

Diet = Literal["veg", "nonveg", "jain", "eggetarian"]
Allergen = Literal["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"]
ALIASES = {
    "peanuts": "peanut", "groundnut": "peanut", "groundnuts": "peanut",
    "tree_nuts": "tree_nut", "treenut": "tree_nut", "treenuts": "tree_nut",
    "milk": "dairy", "eggs": "egg", "soya": "soy", "soybean": "soy",
    "shell_fish": "shellfish",
}


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class AllergenInput(Input):
    allergens: list[Allergen] = Field(default_factory=list)

    @field_validator("allergens", mode="before")
    @classmethod
    def canonical_allergens(cls, values):
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise ValueError("Expected a list of allergens")
        result = {}
        for value in values:
            key = "_".join(value.strip().casefold().replace("-", " ").split())
            # Unknown labels continue to Literal validation and fail the entire request.
            label = ALIASES.get(key, key)
            result[label] = None
        return list(result)


class ProfileData(AllergenInput):
    address: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                           max_length=500)] | None = None
    city: str = "Bengaluru"
    lat: Annotated[float, Field(strict=True, ge=-90, le=90)] | None = None
    lng: Annotated[float, Field(strict=True, ge=-180, le=180)] | None = None
    diet: Diet = "veg"
    budget: Annotated[int, Field(strict=True, gt=0, le=2_147_483_647)] | None = None

    @field_validator("city")
    @classmethod
    def canonical_city(cls, value: str) -> str:
        for city in CITY_CENTRES:
            if city.casefold() == value.strip().casefold():
                return city
        raise ValueError("Unsupported city")

    @model_validator(mode="after")
    def paired_coordinates(self) -> Self:
        supplied = self.model_fields_set & {"lat", "lng"}
        if len(supplied) == 1 or (self.lat is None) != (self.lng is None):
            raise ValueError("Supply or clear lat and lng together")
        return self


class DeliveryCoordinates(BaseModel):
    lat: float
    lng: float
    source: Literal["provided", "city_centre"]


class ProfileView(ProfileData):
    delivery_coordinates: DeliveryCoordinates


class Credentials(Input):
    email: str = Field(max_length=320)
    password: SecretStr = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def normalized_email(cls, value: str) -> str:
        try:
            email = validate_email(value.strip(), check_deliverability=False)
        except EmailNotValidError as error:
            raise ValueError("Invalid email") from error
        return email.normalized.casefold()


class Signup(Credentials):
    password: SecretStr = Field(min_length=12, max_length=256)
    profile: ProfileData = Field(default_factory=ProfileData)

    @field_validator("password")
    @classmethod
    def reject_blank(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("A password cannot be blank")
        return value


class Identity(BaseModel):
    id: int
    email: str


class Token(BaseModel):
    token: str = Field(repr=False)
