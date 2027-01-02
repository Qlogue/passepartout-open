# Passepartout · open core

A reference travel-research application from Qlogue. It demonstrates a small,
bounded search workflow, deterministic source and budget checks, account
verification, and saved options. This edition conducts one discovery request,
then checks the resulting shortlist. It is not the hosted commercial service,
does not reproduce every capability, and is not a booking or payment platform.

**Status: reference software / beta.** A source excerpt can match a price without
establishing the correct itinerary, dates, fees, availability or total cost.
Results require human verification with the original supplier. This repository
does not provide a security certification or assurance opinion.

## Run locally

Python 3.12 is the tested version. From the repository root:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install --no-deps -r requirements.txt
python -m pip check
uvicorn app:app --host 127.0.0.1 --port 8000
```

The home page and health endpoint start without provider credentials. Searching
and account registration fail closed until their respective integrations are
configured. Tests use synthetic data and mocked providers rather than sending
requests to external services.

See [architecture](docs/architecture.md), [assurance and release checks](docs/assurance.md),
[configuration](docs/configuration.md), [contribution guidance](CONTRIBUTING.md)
and [security reporting](SECURITY.md).

## Licence and modification notice

This reference edition was modified on 2 January 2027 to separate its
application layers, tighten validation and add reproducible assurance checks.
The software is supplied without warranty to the extent permitted by law.

The source is offered under GNU Affero General Public License v3.0; see
[LICENSE](LICENSE). The Passepartout name and logo are not included in the
licence grant. Operators must use their own branding and accurate privacy
notice. Review the licence obligations, including its network-use provisions,
and applicable third-party terms before combining or deploying this software.

If hosting a modified AGPL version for remote users, provide a prominent
link to the corresponding source of the exact version served. The local
reference offers `/source` and `/license`; configure the verified public
commit using `PUBLIC_SOURCE_REVISION` before any hosted release.
