from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator, model_validator

Gender = Literal['woman', 'man', 'nonbinary', 'other']
Preference = Literal['woman', 'man', 'nonbinary', 'other', 'everyone']
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=50)]
Password = Annotated[str, StringConstraints(min_length=10, max_length=128)]
Interest = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24)]
Id = Annotated[int, Field(gt=0, le=9007199254740991, strict=True)]


def age(dob: date, today: date | None = None) -> int:
    today = today or date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=False)


class Profile(Input):
    name: Name
    dob: date
    gender: Gender
    interested: Preference = 'everyone'
    city: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ''
    bio: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ''
    interests: list[Interest] = Field(default_factory=list, max_length=8)
    min_age: Annotated[int, Field(ge=18, le=120, strict=True)] = 18
    max_age: Annotated[int, Field(ge=18, le=120, strict=True)] = 80
    active: bool = True

    @field_validator('dob')
    @classmethod
    def adult(cls, dob):
        if not 18 <= age(dob) <= 120:
            raise ValueError('Only adults aged 18–120 may register')
        return dob

    @model_validator(mode='after')
    def preferences(self):
        if self.min_age > self.max_age:
            raise ValueError('Minimum age cannot exceed maximum age')
        self.interests = list(dict.fromkeys(self.interests))
        return self


class Login(Input):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class Registration(Profile):
    email: EmailStr
    password: Password
    adult_consent: Literal[True]

    def profile(self):
        return Profile.model_validate(self.model_dump(exclude={'email', 'password', 'adult_consent'}))


class Onboarding(Profile):
    adult_consent: Literal[True]

    def profile(self):
        return Profile.model_validate(self.model_dump(exclude={'adult_consent'}))


class Recovery(Input):
    email: EmailStr


class PasswordReset(Input):
    token_hash: Annotated[str, StringConstraints(min_length=16, max_length=512)]
    password: Password


class Swipe(Input):
    target: Id
    decision: Literal['like', 'pass']


class Block(Input):
    target: Id


class Report(Block):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class Message(Input):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Photo(Input):
    image: Annotated[str, StringConstraints(max_length=2666668)]
    type: Literal['image/jpeg', 'image/png', 'image/webp']


class DeleteAccount(Input):
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
