import hashlib
from typing import Any

import phonenumbers
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction

from apps.advertisements.models import Advertisement
from apps.contacts.models import (
    AdvertisementContact,
    Contact,
    ContactMethod,
    ContactMethodType,
)


def normalize_contact_phone(raw_phone: str | None, default_region: str = "IN") -> tuple[str, bool]:
    """Normalize a phone/WhatsApp number to E.164 when valid; never fabricate digits."""
    if not raw_phone or not raw_phone.strip():
        return "", False
    cleaned = raw_phone.strip()
    try:
        parsed = phonenumbers.parse(cleaned, default_region)
        if phonenumbers.is_valid_number(parsed):
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164), True
    except phonenumbers.NumberParseException:
        pass
    return cleaned, False


def normalize_contact_email(raw_email: str | None) -> tuple[str, bool]:
    if not raw_email or not raw_email.strip():
        return "", False
    cleaned = raw_email.strip().lower()
    try:
        validate_email(cleaned)
        return cleaned, True
    except DjangoValidationError:
        return cleaned, False


def _compute_dedup_key(
    *,
    company_name: str,
    contact_person: str,
    primary_method: str,
    fallback_seed: str,
) -> str:
    anchor = primary_method or company_name.lower().strip() or contact_person.lower().strip() or fallback_seed
    key_material = f"{company_name.lower().strip()}|{anchor}".encode()
    return hashlib.sha256(key_material).hexdigest()


@transaction.atomic
def upsert_contact_for_advertisement(
    *,
    advertisement: Advertisement,
    extraction_run: Any,
    company_name: str | None = None,
    contact_person: str | None = None,
    phone: str | None = None,
    whatsapp: str | None = None,
    email: str | None = None,
    website: str | None = None,
    address: str | None = None,
    social_profile_url: str | None = None,
    evidence_text: str = "",
    confidence: float = 0.0,
) -> Contact | None:
    """Create or link a deduplicated public business Contact for an Advertisement."""
    clean_company = (company_name or "").strip()
    clean_person = (contact_person or "").strip()
    norm_phone, phone_valid = normalize_contact_phone(phone)
    norm_wa, wa_valid = normalize_contact_phone(whatsapp)
    norm_email, email_valid = normalize_contact_email(email)
    clean_website = (website or "").strip()
    clean_social = (social_profile_url or "").strip()
    clean_address = (address or "").strip()

    if not any([clean_company, clean_person, norm_phone, norm_wa, norm_email, clean_website, clean_social]):
        return None

    primary_method = norm_phone or norm_email or norm_wa or clean_website or clean_social
    dedup_key = _compute_dedup_key(
        company_name=clean_company,
        contact_person=clean_person,
        primary_method=primary_method,
        fallback_seed=str(advertisement.id),
    )

    # Also match an existing contact by normalized phone or email if present
    existing_contact: Contact | None = None
    if primary_method:
        existing_method = (
            ContactMethod.objects.select_related("contact")
            .filter(normalized_value=primary_method, is_valid=True)
            .first()
        )
        if existing_method is not None:
            existing_contact = existing_method.contact

    if existing_contact is None:
        existing_contact, _ = Contact.objects.get_or_create(
            dedup_key=dedup_key,
            defaults={
                "company_name": clean_company[:255],
                "contact_person": clean_person[:255],
                "website": clean_website[:300],
                "address": clean_address,
                "social_profile_url": clean_social[:400],
            },
        )
    else:
        updated: list[str] = []
        if clean_company and not existing_contact.company_name:
            existing_contact.company_name = clean_company[:255]
            updated.append("company_name")
        if clean_person and not existing_contact.contact_person:
            existing_contact.contact_person = clean_person[:255]
            updated.append("contact_person")
        if clean_website and not existing_contact.website:
            existing_contact.website = clean_website[:300]
            updated.append("website")
        if updated:
            updated.append("updated_at")
            existing_contact.save(update_fields=updated)

    method_candidates = [
        (ContactMethodType.PHONE, phone or "", norm_phone, phone_valid),
        (ContactMethodType.WHATSAPP, whatsapp or "", norm_wa, wa_valid),
        (ContactMethodType.EMAIL, email or "", norm_email, email_valid),
        (ContactMethodType.WEBSITE, clean_website, clean_website.lower(), bool(clean_website)),
        (ContactMethodType.SOCIAL, clean_social, clean_social.lower(), bool(clean_social)),
    ]
    for m_type, raw_val, norm_val, is_val in method_candidates:
        if norm_val:
            ContactMethod.objects.get_or_create(
                contact=existing_contact,
                method_type=m_type,
                normalized_value=norm_val[:300],
                defaults={
                    "raw_value": raw_val.strip()[:300],
                    "is_valid": is_val,
                },
            )

    AdvertisementContact.objects.update_or_create(
        advertisement=advertisement,
        contact=existing_contact,
        defaults={
            "extraction_run": extraction_run,
            "evidence_text": evidence_text,
            "confidence": confidence,
        },
    )
    return existing_contact
