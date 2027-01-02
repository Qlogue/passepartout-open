# Architecture and code boundaries

The ASGI entry point (`app.py`) composes the public routers and middleware. It
contains no provider prompts, account persistence or price decisions.

| Layer | Responsibility | Implementation |
| --- | --- | --- |
| Interface | HTTP validation, response and access control | `passepartout/api/` |
| Domain | Request/response contracts and deterministic evidence rules | `passepartout/domain/` |
| Services | Reference search, external model adapter, throttling | `passepartout/services/` |
| Infrastructure | SQLite persistence, quota and email delivery | `passepartout/infrastructure/` |
| Presentation | Page templates, shared/page styles and page scripts | `static/`, `static/css/`, `static/js/` |
| Verification | Offline policy, account, recovery and ASGI checks | `tests/` |

The dependency direction is from interfaces to services, domain rules and
adapters. Domain checks are independently callable and do not invoke the model
or database. External provider output is not an authorization decision.

## Request sequence

1. Validate input and external-processing acknowledgment; check configured
   bot verification and reserve a request allowance.
2. Perform one reference source-discovery request.
3. Validate the final response with bounded typed output schemas.
4. Apply deterministic HTTPS/source-membership, duplicate and price checks.
5. Return source links and limitations, or an explicit failure.

A failed discovery or malformed synthesis cannot produce a completed shortlist.
The result is not a proof that the named product is available or the quoted
price applies to the exact dates. Do not confuse source membership with
independent claim verification.

## Data boundaries

Account passwords use a salted scrypt derivation. Session and recovery tokens
are stored as digests rather than plaintext. Account registration requires a
configured HTTPS email-verification flow. Recovery is designed to invalidate
existing sessions and require a fresh login. The SQLite store is intended for
a single-process reference deployment, not clustered production use.
