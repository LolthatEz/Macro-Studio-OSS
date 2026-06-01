# Security Policy

## Supported Versions

Security fixes are handled on the default branch unless a maintained release
branch is explicitly announced.

## Reporting a Vulnerability

Please do not open a public issue for a vulnerability.

Report security concerns privately through GitHub Security Advisories after this
repository is published, or contact the maintainer listed on the GitHub repository.
Include:

- A description of the issue
- Steps to reproduce
- Impact and affected versions, if known
- Any relevant proof-of-concept macro or file with secrets removed

## Macro Safety

Macro Studio can control keyboard and mouse input on the local machine. Treat macro
files like executable code:

- Do not run macros from untrusted sources.
- Review imported macro JSON before playback.
- Do not store passwords, tokens, private keys, or sensitive business data in macro
  files.
- Test new macros in a low-risk environment first.
