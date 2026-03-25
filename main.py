from enum import Enum
from typing import Optional

import phonenumbers
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


class PhoneType(str, Enum):
    mobile = "mobile"
    fixed_line = "fixed_line"
    fixed_line_or_mobile = "fixed_line_or_mobile"
    toll_free = "toll_free"
    premium_rate = "premium_rate"
    voip = "voip"
    personal_number = "personal_number"
    pager = "pager"
    uan = "uan"
    voicemail = "voicemail"
    shared_cost = "shared_cost"
    unknown = "unknown"


class PhoneCategory(str, Enum):
    mobile = "mobile"
    landline = "landline"
    other = "other"
    unknown = "unknown"


class PhoneClassificationRequest(BaseModel):
    phone_number: str = Field(..., description="Phone number in E.164 (+123...) or local format")
    region: Optional[str] = Field(
        None,
        description="Optional 2-letter country code (e.g. 'US', 'IN') used for local-format numbers",
        max_length=2,
        min_length=2,
    )
    strict_validation: bool = Field(
        True,
        description=(
            "If True (default), uses strict validity check against real numbering plans. "
            "If False, numbers that are structurally possible but not known-valid will still be classified."
        ),
    )


class PhoneClassificationResponse(BaseModel):
    is_valid: bool
    is_possible: bool
    type: PhoneType
    category: PhoneCategory
    country_code: Optional[int] = None
    national_number: Optional[int] = None
    e164_format: Optional[str] = None
    error: Optional[str] = None


app = FastAPI(title="Phone Number Classification API")


def _map_number_type_to_phone_type(num_type: int) -> PhoneType:
    if num_type == phonenumbers.PhoneNumberType.MOBILE:
        return PhoneType.mobile
    if num_type == phonenumbers.PhoneNumberType.FIXED_LINE:
        return PhoneType.fixed_line
    if num_type == phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE:
        return PhoneType.fixed_line_or_mobile
    if num_type == phonenumbers.PhoneNumberType.TOLL_FREE:
        return PhoneType.toll_free
    if num_type == phonenumbers.PhoneNumberType.PREMIUM_RATE:
        return PhoneType.premium_rate
    if num_type == phonenumbers.PhoneNumberType.VOIP:
        return PhoneType.voip
    if num_type == phonenumbers.PhoneNumberType.PERSONAL_NUMBER:
        return PhoneType.personal_number
    if num_type == phonenumbers.PhoneNumberType.PAGER:
        return PhoneType.pager
    if num_type == phonenumbers.PhoneNumberType.UAN:
        return PhoneType.uan
    if num_type == phonenumbers.PhoneNumberType.VOICEMAIL:
        return PhoneType.voicemail
    if num_type == phonenumbers.PhoneNumberType.SHARED_COST:
        return PhoneType.shared_cost
    return PhoneType.unknown


def _map_phone_type_to_category(phone_type: PhoneType) -> PhoneCategory:
    if phone_type == PhoneType.mobile:
        return PhoneCategory.mobile
    if phone_type == PhoneType.fixed_line:
        return PhoneCategory.landline
    # Ambiguous between fixed line and mobile
    if phone_type == PhoneType.fixed_line_or_mobile:
        return PhoneCategory.unknown
    if phone_type == PhoneType.unknown:
        return PhoneCategory.unknown
    # Toll free, premium, voip, etc.
    return PhoneCategory.other


@app.post("/classify-number", response_model=PhoneClassificationResponse)
async def classify_number(payload: PhoneClassificationRequest) -> PhoneClassificationResponse:
    raw_number = payload.phone_number.strip()
    region = payload.region.upper() if payload.region else None

    # Decide how to parse:
    # - If number starts with '+', treat as E.164 and ignore region
    # - If region is provided, treat the number as local for that region
    # - If region is not provided and number has no '+', assume it is an international number
    #   including country code and try by prepending '+' (best-effort guess)
    try:
        if raw_number.startswith("+"):
            parsed = phonenumbers.parse(raw_number, None)
        else:
            if region:
                parsed = phonenumbers.parse(raw_number, region)
            else:
                # Best-effort: try to interpret as full international number with country code
                # e.g. "441234567890" -> "+441234567890"
                parsed = phonenumbers.parse("+" + raw_number, None)
    except phonenumbers.NumberParseException as exc:
        return PhoneClassificationResponse(
            is_valid=False,
            is_possible=False,
            type=PhoneType.unknown,
            category=PhoneCategory.unknown,
            error=f"Number parsing failed: {exc}",
        )

    is_valid_strict = phonenumbers.is_valid_number(parsed)
    is_possible = phonenumbers.is_possible_number(parsed)

    num_type = phonenumbers.number_type(parsed)
    phone_type = _map_number_type_to_phone_type(num_type)
    category = _map_phone_type_to_category(phone_type)

    # If strict_validation is disabled, treat "possible" numbers as effectively valid
    if payload.strict_validation:
        is_valid = is_valid_strict
    else:
        is_valid = is_valid_strict or is_possible

    e164 = None
    if is_possible:
        # Only attempt formatting when at least structurally possible
        e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)

    error: Optional[str] = None
    if not is_possible:
        error = "Number is not even structurally possible for its region/country."
    elif not is_valid_strict:
        error = "Number is structurally possible but not confirmed valid for its region/country."

    return PhoneClassificationResponse(
        is_valid=is_valid,
        is_possible=is_possible,
        type=phone_type,
        category=category,
        country_code=parsed.country_code,
        national_number=parsed.national_number,
        e164_format=e164,
        error=error,
    )


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


# For local development: `python main.py`
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
