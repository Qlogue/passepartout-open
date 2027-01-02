# Configuration

All values are process environment variables. See `.env.example`; it does not
contain credentials or get automatically loaded.

- `FREE_DB`: local SQLite path; use a separate file per environment.
- `DAILY_FREE`: maximum attempted search reservations per day (default 10);
  it is a request limit, not a guarantee of provider expenditure.
- `HOUSE_API_KEY`, `PASSEPARTOUT_MODEL`: account-specific API credential and
  model identifier. The operator is responsible for provider eligibility,
  terms, billing, real spending caps and model availability.
- `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET`, `VISITOR_SALT`: bot checking and
  pseudonymous quota identifiers. Generate the salt independently.
- `PUBLIC_SOURCE_REVISION`: exact public commit of the hosted reference edition; verify the source exists before inviting remote users. The source route only links to Qlogue's public Passepartout repository.
- `RESEND_API_KEY`, `MAIL_FROM`, `PUBLIC_URL`: account verification and
  password recovery; all required for registration. The public URL must be
  HTTPS. Do not trust a user-supplied Host header for recovery links.

The example application does not provision cloud resources, set up a paid
instance or auto-deploy. Use a dedicated non-production environment before
configuring live keys, provider spend or real data. Supply TLS and trusted
proxy configuration, explicit origin controls, external rate limits,
appropriate access logging, monitored delivery, tested backups and deletion
procedures before inviting users. Before exposing a modified AGPL version, verify its corresponding-source offer, licence notices and rights. Never import a real account database into
tests. Write an accurate privacy notice identifying the actual controller,
processors, retention, contact and rights handling.
