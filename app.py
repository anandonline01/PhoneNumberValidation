"""
Streamlit UI for phone number classification.

- Streamlit Community Cloud: leave "API base URL" empty to use bundled logic (no separate server).
- Local + FastAPI: run `python main.py`, then set API base URL to http://localhost:8000 in the sidebar.
- Optional: set PHONE_API_URL in app secrets (Streamlit Cloud) or environment to pre-fill the URL.
"""

from __future__ import annotations

import os

import pandas as pd
import requests
import streamlit as st

from classification import classify_phone

try:
    import pycountry  # type: ignore
except Exception:  # pragma: no cover
    pycountry = None  # type: ignore


def _default_api_url() -> str:
    v = os.environ.get("PHONE_API_URL", "").strip()
    if v:
        return v
    try:
        secret = st.secrets.get("PHONE_API_URL", "")
        if secret:
            return str(secret).strip()
    except Exception:
        pass
    return ""


def _uses_remote_api(api_url: str) -> bool:
    return bool(api_url and api_url.strip())


def run_classification(
    api_url: str,
    phone_number: str,
    region: str | None,
    strict_validation: bool,
) -> dict | None:
    """
    Classify one number: in-process if api_url is empty, else HTTP POST to FastAPI.
    Returns None only when remote call fails (errors are shown via st.error).
    """
    reg = region.strip().upper()[:2] if region and region.strip() else None
    if not _uses_remote_api(api_url):
        return classify_phone(phone_number.strip(), reg, strict_validation)

    url = f"{api_url.rstrip('/')}/classify-number"
    payload = {
        "phone_number": phone_number.strip(),
        "strict_validation": strict_validation,
    }
    if reg:
        payload["region"] = reg
    try:
        r = requests.post(url, json=payload, timeout=10)
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        st.error(f"Request failed: {e}")
        if hasattr(e, "response") and e.response is not None and e.response.text:
            st.code(e.response.text, language="text")
        return None


def classify_number(api_url: str, phone_number: str, region: str | None, strict_validation: bool) -> dict | None:
    """Backward-compatible name for single-number flow."""
    return run_classification(api_url, phone_number, region, strict_validation)


def _to_bool(value, default: bool = False) -> bool:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return default
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in {"true", "1", "yes", "y", "t"}:
        return True
    if s in {"false", "0", "no", "n", "f"}:
        return False
    return default


_COUNTRY_ALIASES: dict[str, str] = {
    "united states": "US",
    "united states of america": "US",
    "usa": "US",
    "u.s.a.": "US",
    "u.s.": "US",
    "america": "US",
    "united kingdom": "GB",
    "uk": "GB",
    "u.k.": "GB",
    "great britain": "GB",
    "britain": "GB",
    "england": "GB",
    "scotland": "GB",
    "wales": "GB",
    "north ireland": "GB",
    "russia": "RU",
    "south korea": "KR",
    "north korea": "KP",
    "vietnam": "VN",
    "laos": "LA",
    "czech republic": "CZ",
    "bolivia": "BO",
    "tanzania": "TZ",
    "iran": "IR",
    "syria": "SY",
    "venezuela": "VE",
}


def _normalize_country_name(name: str) -> str:
    return " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in name).split())


def country_name_to_region(country_name: str) -> str | None:
    if not country_name or not country_name.strip():
        return None

    norm = _normalize_country_name(country_name)
    if norm in _COUNTRY_ALIASES:
        return _COUNTRY_ALIASES[norm]

    if pycountry is not None:
        try:
            # pycountry search_fuzzy is tolerant of variations/typos
            match = pycountry.countries.search_fuzzy(country_name)[0]
            if hasattr(match, "alpha_2") and match.alpha_2:
                return str(match.alpha_2).upper()
        except Exception:
            return None
    else:
        # Without pycountry we only support explicit aliases above.
        return None

    return None


def main():
    st.set_page_config(page_title="Phone Number Classifier", page_icon="📞", layout="centered")
    st.title("📞 Phone Number Classifier")
    st.caption("Enter a phone number and optional region to check if it's mobile or landline.")

    with st.sidebar:
        st.subheader("API settings")
        api_url = st.text_input(
            "API base URL (optional)",
            value=_default_api_url(),
            placeholder="Empty = bundled engine (recommended on Streamlit Cloud)",
            help=(
                "Leave empty to classify in this app (works on share.streamlit.io without a separate server). "
                "Set to http://localhost:8000 when running the FastAPI server locally (python main.py). "
                "Or set PHONE_API_URL in secrets / environment to default a remote API."
            ),
        )
        if not _uses_remote_api(api_url):
            st.caption("Using bundled classification (no HTTP API).")

    st.subheader("CSV upload (batch)")
    st.caption(
        "Upload a CSV with columns: `phone_number`, `region` (or `country`/`country_name`), `strict_validation`. "
        "Each row is classified (bundled logic or your API URL from the sidebar) and you can download the updated CSV."
    )
    uploaded = st.file_uploader("Upload CSV", type=["csv"])

    if uploaded is not None:
        try:
            df = pd.read_csv(uploaded)
        except Exception as e:
            st.error(f"Could not read CSV: {e}")
            return

        required_cols = {"phone_number", "strict_validation"}
        missing = required_cols - set(df.columns)
        if missing:
            st.error(f"CSV is missing required column(s): {', '.join(sorted(missing))}")
            st.stop()

        has_region = "region" in df.columns
        has_country = "country" in df.columns or "country_name" in df.columns
        if not has_region and not has_country:
            st.error("CSV must include either a `region` column or a `country`/`country_name` column.")
            st.stop()

        st.write("Preview")
        st.dataframe(df.head(20), use_container_width=True)

        if st.button("Process CSV", type="primary"):
            session = requests.Session() if _uses_remote_api(api_url) else None
            remote_url = f"{api_url.rstrip('/')}/classify-number" if _uses_remote_api(api_url) else ""

            out_rows = []
            progress = st.progress(0)
            status = st.empty()

            total = len(df)
            for i, row in df.iterrows():
                phone_number = "" if pd.isna(row.get("phone_number")) else str(row.get("phone_number"))
                raw_region = None
                if "region" in row and not pd.isna(row.get("region")):
                    raw_region = str(row.get("region")).strip()

                country_val = None
                if "country" in row and not pd.isna(row.get("country")):
                    country_val = str(row.get("country")).strip()
                elif "country_name" in row and not pd.isna(row.get("country_name")):
                    country_val = str(row.get("country_name")).strip()

                region = (raw_region.upper()[:2] if raw_region else None) or (
                    country_name_to_region(country_val) if country_val else None
                )
                strict_validation = _to_bool(row.get("strict_validation"), default=True)

                payload = {"phone_number": phone_number.strip(), "strict_validation": strict_validation}
                if region:
                    payload["region"] = region

                result = {
                    "is_valid": None,
                    "is_possible": None,
                    "type": None,
                    "category": None,
                    "country_code": None,
                    "national_number": None,
                    "e164_format": None,
                    "error": None,
                }

                try:
                    if session is not None:
                        r = session.post(remote_url, json=payload, timeout=15)
                        if r.ok:
                            data = r.json()
                            for k in result.keys():
                                if k in data:
                                    result[k] = data.get(k)
                        else:
                            result["error"] = f"HTTP {r.status_code}: {r.text}"
                    else:
                        data = classify_phone(
                            payload["phone_number"],
                            payload.get("region"),
                            payload["strict_validation"],
                        )
                        for k in result.keys():
                            if k in data:
                                result[k] = data.get(k)
                except requests.RequestException as e:
                    result["error"] = str(e)

                merged = dict(row)
                if "region" not in merged or not merged.get("region"):
                    # helpful: write back derived region for traceability
                    merged["region"] = region
                merged.update(result)
                out_rows.append(merged)

                if total:
                    progress.progress(min((i + 1) / total, 1.0))
                status.text(f"Processed {i + 1}/{total}")

            out_df = pd.DataFrame(out_rows)
            st.success("Done. Download the updated CSV below.")
            st.dataframe(out_df.head(50), use_container_width=True)

            csv_bytes = out_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                "Download updated CSV",
                data=csv_bytes,
                file_name="phone_classification_output.csv",
                mime="text/csv",
            )

        st.divider()

    st.subheader("Single number (manual)")
    phone_number = st.text_input(
        "Phone number",
        value="322-464-2611",
        placeholder="e.g. 322-464-2611, +44151-705-2680",
        help="E.164 or local format; hyphens/spaces are fine.",
    )
    region = st.text_input(
        "Region (country code)",
        value="BE",
        placeholder="e.g. US, GB, BE, FR",
        max_chars=2,
        help="2-letter ISO country code (e.g. US, GB). Leave empty if number is in E.164 with +.",
    )
    country_name = st.text_input(
        "Country name (optional)",
        value="",
        placeholder="e.g. Belgium, United States, United Kingdom",
        help="If you don't know the region code, enter the country name and the app will auto-detect the region.",
    )
    strict_validation = st.checkbox(
        "Strict validation",
        value=False,
        help="If unchecked, structurally possible numbers are still classified even if not confirmed valid.",
    )

    if st.button("Classify number", type="primary"):
        if not phone_number.strip():
            st.warning("Please enter a phone number.")
            return

        resolved_region = region.strip().upper()[:2] if region and region.strip() else None
        if not resolved_region and country_name.strip():
            resolved_region = country_name_to_region(country_name)
            if not resolved_region:
                st.warning("Could not map country name to a region code. Try a different spelling (e.g. 'United Kingdom').")

        with st.spinner("Classifying…"):
            result = classify_number(api_url, phone_number, resolved_region, strict_validation)

        if result is None:
            return

        st.success("Classification result")
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Valid", "Yes" if result.get("is_valid") else "No")
        with col2:
            st.metric("Possible", "Yes" if result.get("is_possible") else "No")
        with col3:
            st.metric("Category", result.get("category", "—").replace("_", " ").title())

        st.subheader("Details")
        details = {
            "Type": result.get("type", "—"),
            "Country code": result.get("country_code"),
            "National number": result.get("national_number"),
            "E.164 format": result.get("e164_format"),
        }
        if result.get("error"):
            details["Error / note"] = result["error"]
        for label, value in details.items():
            if value is not None:
                st.text(f"{label}: {value}")

        with st.expander("Raw response"):
            st.json(result)


if __name__ == "__main__":
    main()
