from typing import Optional

from fastapi import FastAPI
from pydantic import BaseModel, Field

from classification import PhoneCategory, PhoneType, classify_phone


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


@app.post("/classify-number", response_model=PhoneClassificationResponse)
async def classify_number(payload: PhoneClassificationRequest) -> PhoneClassificationResponse:
    data = classify_phone(
        payload.phone_number,
        payload.region,
        payload.strict_validation,
    )
    return PhoneClassificationResponse(
        is_valid=data["is_valid"],
        is_possible=data["is_possible"],
        type=PhoneType(data["type"]),
        category=PhoneCategory(data["category"]),
        country_code=data["country_code"],
        national_number=data["national_number"],
        e164_format=data["e164_format"],
        error=data["error"],
    )


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


# For local development: `python main.py`
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
