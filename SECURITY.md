# Security policy

## Reporting a vulnerability

Please report security issues **privately** — do not open a public
issue, pull request, or discussion for a vulnerability.

Preferred channel: GitHub's private vulnerability reporting. Go to
the repository's **Security** tab and choose **Report a
vulnerability**. That opens a private advisory visible only to you
and the maintainers.

If that option is not available to you, open a regular issue titled
"Security: request for private contact" containing **no details** of
the vulnerability, and a maintainer will arrange a private channel.

Please include, in the private report:

- a description of the issue and its impact,
- steps to reproduce or a proof of concept,
- the affected component (e.g. the `mcp/` server, the hosted
  endpoint, the build scripts).

## Scope notes

- The MCP server is read-only: it serves the published coffee matrix
  and runs no user code. Reports about the hosted endpoint's abuse
  controls (rate limiting, request caps) are in scope and welcome.
- The research data in this repo comes from published papers and
  FlavorDB (CC BY-NC-SA 3.0). Data-licensing questions are not
  security issues; please use a regular issue for those.

## Response

This is a personal research project maintained on a best-effort
basis. Reports will be acknowledged as soon as practical; confirmed
issues will be fixed and credited in the advisory unless you prefer
otherwise.
