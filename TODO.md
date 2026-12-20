todo:
  - feature: Cloud password recovery with email verification
    dependency:
      - Cloud authentication API with a password reset request endpoint
      - Verified account email stored by the cloud identity service
      - Configured transactional email delivery service
      - Cryptographically random, single-use reset tokens stored as hashes with expiry
      - Rate limits for reset requests and token verification attempts
      - Audit logging for request, verification, and password update outcomes
      - Generic responses that do not disclose whether an account exists
