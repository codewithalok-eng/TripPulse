-- V3: Add hashed 6-digit OTP support and attempt counter for email verification
ALTER TABLE accounts_email_verification_token
    ADD COLUMN IF NOT EXISTS otp_hash varchar(64) NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS failed_attempts integer NOT NULL DEFAULT 0;
