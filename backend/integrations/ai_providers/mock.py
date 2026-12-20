from typing import Any

from pydantic import BaseModel

from .base import AIExtractionResponse, BaseAIProvider


class MockAIProvider(BaseAIProvider):
    """Deterministic AI provider for offline development and pytest suites."""

    provider_code = "mock"

    def __init__(self, canned_payload: dict[str, Any] | None = None) -> None:
        self._canned_payload = canned_payload

    def _infer_fixture_payload(self, user_content: str) -> dict[str, Any]:
        lower = user_content.lower()

        if "delhi to varanasi and ayodhya" in lower and "travel through lucknow" in lower:
            company = "Bharat Yatra Travels" if "bharat yatra travels" in lower else None
            return {
                "business_contact": (
                    {
                        "company_name": company,
                        "evidence_text": "Organized by Bharat Yatra Travels.",
                        "confidence": 0.95,
                    }
                    if company
                    else None
                ),
                "package_name": "Delhi to Varanasi and Ayodhya Group Tour - December 2026",
                "origin_city": "Delhi",
                "destination_city": "Ayodhya",
                "route": ["Delhi", "Lucknow", "Varanasi", "Ayodhya"],
                "departure_date": "2026-12-22",
                "return_date": None,
                "duration_days": None,
                "duration_nights": None,
                "group_size": 20,
                "transport_details": None,
                "itinerary_days": [],
                "itinerary_nights": [],
                "field_evidences": [
                    {
                        "field_name": "origin_city",
                        "extracted_value": "Delhi",
                        "evidence_text": "Group tour from Delhi to Varanasi and Ayodhya",
                        "confidence": 0.95,
                    },
                    {
                        "field_name": "departure_date",
                        "extracted_value": "2026-12-22",
                        "evidence_text": "starting on 22 December 2026",
                        "confidence": 0.96,
                    },
                    {
                        "field_name": "route",
                        "extracted_value": "Delhi -> Lucknow -> Varanasi -> Ayodhya",
                        "evidence_text": "The group will travel through Lucknow.",
                        "confidence": 0.94,
                    },
                    {
                        "field_name": "group_size",
                        "extracted_value": "20",
                        "evidence_text": "expecting approximately 20 travellers",
                        "confidence": 0.92,
                    },
                ],
            }

        if "awadh holidays" in lower and "charbagh" in lower:
            return {
                "business_contact": {
                    "company_name": "Awadh Holidays Pvt Ltd",
                    "contact_person": "Rajesh Verma",
                    "phone": "+91-9839001122",
                    "email": "groups@awadhholidays.example",
                    "evidence_text": "Operated by Awadh Holidays Pvt Ltd (Contact: Rajesh Verma).",
                    "confidence": 0.97,
                },
                "package_name": "Lucknow & Ayodhya Spiritual Group Package (25 Pax)",
                "origin_city": "Lucknow",
                "destination_city": "Ayodhya",
                "route": ["Lucknow", "Ayodhya"],
                "departure_date": "2026-12-23",
                "duration_days": 6,
                "duration_nights": 5,
                "group_size": 25,
                "itinerary_nights": [
                    {
                        "night_number": 1,
                        "city_name": "Lucknow",
                        "accommodation_status": "CONFIRMED_OVERNIGHT",
                        "evidence_text": "2 nights hotel stay in Lucknow near Charbagh",
                    },
                    {
                        "night_number": 2,
                        "city_name": "Lucknow",
                        "accommodation_status": "CONFIRMED_OVERNIGHT",
                        "evidence_text": "2 nights hotel stay in Lucknow near Charbagh",
                    },
                ],
                "field_evidences": [
                    {
                        "field_name": "company_name",
                        "extracted_value": "Awadh Holidays Pvt Ltd",
                        "evidence_text": "Operated by Awadh Holidays Pvt Ltd",
                        "confidence": 0.97,
                    },
                    {
                        "field_name": "overnight_stay",
                        "extracted_value": "Lucknow (2 nights)",
                        "evidence_text": "2 nights hotel stay in Lucknow near Charbagh",
                        "confidence": 0.96,
                    },
                ],
            }

        if "awadh yatra vlogs" in lower:
            return {
                "business_contact": {
                    "company_name": "Awadh Spiritual Tours & Travels",
                    "contact_person": "Vivek Tiwari",
                    "phone": "+91-9415002233",
                    "whatsapp": "+91-9415002244",
                    "email": "bookings@awadhyatravlogs.example",
                    "social_profile_url": "https://www.youtube.com/@awadhyatravlogs",
                    "evidence_text": (
                        "Official Booking Desk: Awadh Spiritual Tours & Travels "
                        "(Coordinator: Vivek Tiwari)"
                    ),
                    "confidence": 0.97,
                },
                "package_name": "Ayodhya Kashi Lucknow 30 Pax Group Yatra",
                "origin_city": "Lucknow",
                "destination_city": "Ayodhya",
                "route": ["Lucknow", "Ayodhya", "Varanasi"],
                "departure_date": "2026-12-24",
                "duration_days": 4,
                "duration_nights": 3,
                "group_size": 30,
                "itinerary_days": [
                    {
                        "day_number": 1,
                        "calendar_date": "2026-12-24",
                        "from_city": "Lucknow",
                        "to_city": "Lucknow",
                        "summary": "Arrive in Lucknow railway station (Charbagh) and local sightseeing.",
                    },
                    {
                        "day_number": 2,
                        "calendar_date": "2026-12-25",
                        "from_city": "Lucknow",
                        "to_city": "Ayodhya",
                        "summary": "Morning departure from Lucknow to Ayodhya for Ram Mandir darshan.",
                    },
                ],
                "itinerary_nights": [
                    {
                        "night_number": 1,
                        "city_name": "Lucknow",
                        "accommodation_status": "CONFIRMED_OVERNIGHT",
                        "evidence_text": "Night 1: Confirmed overnight hotel stay in Lucknow.",
                    }
                ],
                "field_evidences": [
                    {
                        "field_name": "overnight_stay",
                        "extracted_value": "Lucknow (Night 1)",
                        "evidence_text": "Night 1: Confirmed overnight hotel stay in Lucknow.",
                        "confidence": 0.98,
                    },
                    {
                        "field_name": "group_size",
                        "extracted_value": "30",
                        "evidence_text": "for 30 senior pilgrims",
                        "confidence": 0.96,
                    },
                ],
            }

        if "ganga heritage holidays" in lower:
            return {
                "business_contact": {
                    "company_name": "Ganga Heritage Holidays",
                    "contact_person": "Sunita Mishra",
                    "phone": "+91-9839554411",
                    "whatsapp": "+91-9839554411",
                    "social_profile_url": "https://www.facebook.com/gangaheritageholidays",
                    "evidence_text": "Posted by Ganga Heritage Holidays",
                    "confidence": 0.95,
                },
                "package_name": "North India Heritage Coach Tour (22 Guests)",
                "origin_city": "Agra",
                "destination_city": "Varanasi",
                "route": ["Agra", "Lucknow", "Ayodhya", "Varanasi"],
                "departure_date": "2026-12-26",
                "duration_days": 5,
                "duration_nights": 4,
                "group_size": 22,
                "itinerary_nights": [
                    {
                        "night_number": 2,
                        "city_name": "Lucknow",
                        "accommodation_status": "CONFIRMED_OVERNIGHT",
                        "evidence_text": (
                            "The group halts for 1 night hotel accommodation in Lucknow on 27 December 2026"
                        ),
                    }
                ],
                "field_evidences": [
                    {
                        "field_name": "overnight_stay",
                        "extracted_value": "Lucknow (1 night on 27 Dec 2026)",
                        "evidence_text": (
                            "The group halts for 1 night hotel accommodation in Lucknow on 27 December 2026"
                        ),
                        "confidence": 0.97,
                    },
                ],
            }

        return {}

    def extract_structured[TModel: BaseModel](
        self,
        *,
        system_prompt: str,
        user_content: str,
        response_schema: type[TModel],
        model: str | None = None,
    ) -> AIExtractionResponse[TModel]:
        payload = (
            self._canned_payload
            if self._canned_payload is not None
            else self._infer_fixture_payload(user_content)
        )
        parsed = response_schema.model_validate(payload)
        return AIExtractionResponse[TModel](
            parsed=parsed,
            provider_name=self.provider_code,
            model_name=model or "mock-structured-v1",
            input_tokens=120,
            output_tokens=80,
        )
