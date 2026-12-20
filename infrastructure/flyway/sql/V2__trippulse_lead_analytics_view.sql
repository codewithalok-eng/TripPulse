-- TripPulse Flyway Migration V2: PostgreSQL Lead Pipeline Reporting View
-- Provides instant cross-hotel lead funnel visibility in DBeaver & BI tools.

CREATE OR REPLACE VIEW vw_hotel_lead_pipeline_summary AS
SELECT
    o.id AS organization_id,
    o.name AS organization_name,
    h.id AS hotel_id,
    h.name AS hotel_name,
    h.city AS hotel_city,
    h.is_active AS hotel_is_active,
    COUNT(lm.id) AS total_leads,
    COUNT(lm.id) FILTER (WHERE lm.priority_tier = 'HIGH_PRIORITY') AS high_priority_leads,
    COUNT(lm.id) FILTER (WHERE lm.overnight_classification = 'CONFIRMED_OVERNIGHT') AS confirmed_overnight_leads,
    COUNT(lm.id) FILTER (WHERE lm.crm_status = 'BOOKING_CONFIRMED') AS confirmed_bookings,
    COALESCE(SUM(lm.booking_value) FILTER (WHERE lm.crm_status = 'BOOKING_CONFIRMED'), 0) AS total_booking_value_inr
FROM organizations_organization o
JOIN hotels_hotel_profile h ON h.organization_id = o.id
LEFT JOIN leads_lead_match lm ON lm.hotel_id = h.id AND lm.is_duplicate_secondary = FALSE
GROUP BY o.id, o.name, h.id, h.name, h.city, h.is_active;
