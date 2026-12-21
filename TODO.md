todo:
  - feature: Restore business database from a portable switch snapshot
    dependency:
      - Dialect-specific SQL source and target snapshots with per-table chunks under 100 MB
      - Native Access database file snapshots
      - Snapshot validation for schema version, backend metadata, and complete data payload
      - A confirmation flow that prevents restoring into a non-empty database without explicit replacement handling
  - feature: Cloud password recovery with email verification
    dependency:
      - Cloud authentication API with a password reset request endpoint
      - Verified account email stored by the cloud identity service
      - Configured transactional email delivery service
      - Cryptographically random, single-use reset tokens stored as hashes with expiry
      - Rate limits for reset requests and token verification attempts
      - Audit logging for request, verification, and password update outcomes
      - Generic responses that do not disclose whether an account exists
  - feature: Company user onboarding with OAuth 2.0 and verified email
    dependency:
      - Configured company OAuth 2.0 identity provider
      - Verified company email claim and domain policy
      - Invitation or account activation flow for managed users
