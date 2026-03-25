"""
Shared phone classification logic (used by FastAPI and Streamlit).
"""

from enum import Enum
from typing import Any, Optional

import phonenumbers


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
    if phone_type == PhoneType.fixed_line_or_mobile:
        return PhoneCategory.unknown
    if phone_type == PhoneType.unknown:
        return PhoneCategory.unknown
    return PhoneCategory.other


def classify_phone(
    phone_number: str,
    region: Optional[str],
    strict_validation: bool,
) -> dict[str, Any]:
    """
    Classify a phone number. Returns a JSON-serializable dict matching the /classify-number API.
    """
    raw_number = phone_number.strip()
    reg = region.upper() if region else None

    try:
        if raw_number.startswith("+"):
            parsed = phonenumbers.parse(raw_number, None)
        else:
            if reg:
                parsed = phonenumbers.parse(raw_number, reg)
            else:
                parsed = phonenumbers.parse("+" + raw_number, None)
    except phonenumbers.NumberParseException as exc:
        return {
            "is_valid": False,
            "is_possible": False,
            "type": PhoneType.unknown.value,
            "category": PhoneCategory.unknown.value,
            "country_code": None,
            "national_number": None,
            "e164_format": None,
            "error": f"Number parsing failed: {exc}",
        }

    is_valid_strict = phonenumbers.is_valid_number(parsed)
    is_possible = phonenumbers.is_possible_number(parsed)

    num_type = phonenumbers.number_type(parsed)
    phone_type = _map_number_type_to_phone_type(num_type)
    category = _map_phone_type_to_category(phone_type)

    if strict_validation:
        is_valid = is_valid_strict
    else:
        is_valid = is_valid_strict or is_possible

    e164: Optional[str] = None
    if is_possible:
        e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)

    error: Optional[str] = None
    if not is_possible:
        error = "Number is not even structurally possible for its region/country."
    elif not is_valid_strict:
        error = "Number is structurally possible but not confirmed valid for its region/country."

    return {
        "is_valid": is_valid,
        "is_possible": is_possible,
        "type": phone_type.value,
        "category": category.value,
        "country_code": parsed.country_code,
        "national_number": parsed.national_number,
        "e164_format": e164,
        "error": error,
    }
