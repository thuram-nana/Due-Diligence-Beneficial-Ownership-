# Contributing to SIGIL Due Diligence

Thank you for your interest in contributing to SIGIL Due Diligence.

SIGIL SARL welcomes responsible contributions that improve
the reliability, usability, documentation and interoperability
of the Community Edition.

## Before Contributing

- Read the README.md.
- Review the MPL-2.0 licence.
- Check existing issues before proposing major changes.
- Do not submit confidential investigation data.
- Use invented or synthetic data in tests and examples.

## Reporting Bugs

When reporting a bug, include:

- A clear description of the problem.
- The affected version.
- Steps to reproduce it.
- Expected and actual behaviour.
- Relevant error messages.

Do not publish security vulnerabilities through public issues.
Follow SECURITY.md instead.

## Development Setup

Requirements:

- Python 3.10 or newer.
- Git.
- pytest.

Clone the repository:

    git clone https://github.com/thuram-nana/Due-Diligence-Beneficial-Ownership-.git

    cd Due-Diligence-Beneficial-Ownership-

Install the test runner:

    python -m pip install pytest

## Running Tests

Run the test suite:

    python -m pytest -q

All tests must pass before a contribution is submitted.

## Pull Requests

1. Create a branch for your change.
2. Make focused changes.
3. Add or update tests where appropriate.
4. Run the test suite.
5. Explain the purpose and impact of your changes.
6. Submit a pull request against the main branch.

## Code and Data Standards

- Preserve the distinction between candidate matches and confirmed identity links.
- Do not turn algorithmic similarity into an unsupported factual conclusion.
- Preserve evidence traceability.
- Avoid introducing unnecessary dependencies.
- Do not include real personal or beneficial ownership data in tests.
- Document changes to supported formats and interfaces.

## Licensing

By submitting a contribution, you agree that your contribution
will be distributed under the Mozilla Public License 2.0 (MPL-2.0).

You retain copyright ownership of your contribution.

Please ensure that you have the right to submit the code and
that it does not contain third-party material whose licence
is incompatible with the project.

## Project Governance

SIGIL SARL maintains the project and makes final decisions
on whether proposed contributions are accepted.
