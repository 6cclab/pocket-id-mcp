# pocket-id-mcp

[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/X1pheR/pocket-id-mcp/badge)](https://scorecard.dev/viewer/?uri=github.com/X1pheR/pocket-id-mcp)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/14176/badge)](https://www.bestpractices.dev/projects/14176)
[![M8ven Live Monitored](https://m8ven.ai/badge/mcp/x1pher-pocket-id-mcp-bvdk2j)](https://m8ven.ai/mcp/x1pher-pocket-id-mcp-bvdk2j)

A typed Model Context Protocol server for bounded administration of [Pocket ID](https://github.com/pocket-id/pocket-id) through its supported API.

This is a community-maintained integration and is not affiliated with, endorsed by, or officially maintained by the Pocket ID project.

The current public release is immutable `v0.1.1`, published through GitHub Releases with wheel/source artifacts, `SHA256SUMS`, and signed GitHub/Sigstore build provenance. The package is not published to PyPI.

## Design

`pocket-id-mcp` maps a deliberately bounded set of Pocket ID administration workflows to explicit MCP tools instead of exposing a generic HTTP request primitive. This keeps tool inputs discoverable, lets MCP clients distinguish read-only and destructive operations, and keeps API keys and generated OIDC client secrets outside model-visible arguments and output.

The server focuses on OIDC client administration and read-only identity inventory. It deliberately does not mirror the complete Pocket ID API.

## Requirements

- Python 3.12 or newer
- Pocket ID v2.14.0 as the tested compatibility baseline
- a Pocket ID API key that can perform the Pocket ID operations exposed by the tools you intend to use
- an MCP client or gateway that supports STDIO servers
- `uv` for the documented source workflow

Newer Pocket ID versions are unverified unless explicitly documented as supported.

## Configuration

| Variable | Required | Default | Meaning |
|---|---:|---|---|
| `POCKET_ID_BASE_URL` | yes | - | Pocket ID HTTP(S) origin without a path, for example `https://id.example.com`. |
| `POCKET_ID_API_KEY_FILE` | yes | - | Private regular file containing one Pocket ID API key. Group/other permissions are rejected. |
| `POCKET_ID_SECRET_OUTPUT_DIR` | yes | - | Existing private directory where generated confidential OIDC client secrets may be written. Group/other permissions are rejected. |
| `POCKET_ID_REQUEST_TIMEOUT_SECONDS` | no | `10` | Per-request timeout in seconds, greater than zero and at most 120. |
| `POCKET_ID_LOGO_INPUT_DIR` | no | - | Optional bounded local directory for OIDC-client logo uploads. The directory must not be group/other writable; tool inputs accept safe basenames only. |

Example MCP registration from a source checkout:

```json
{
  "mcpServers": {
    "pocket-id": {
      "command": "uv",
      "args": [
        "run",
        "--frozen",
        "--directory",
        "/path/to/pocket-id-mcp",
        "pocket-id-mcp"
      ],
      "env": {
        "POCKET_ID_BASE_URL": "https://id.example.com",
        "POCKET_ID_API_KEY_FILE": "/run/secrets/pocket-id-api-key",
        "POCKET_ID_SECRET_OUTPUT_DIR": "/run/secrets/pocket-id-mcp",
        "POCKET_ID_LOGO_INPUT_DIR": "/run/pocket-id-logos"
      }
    }
  }
}
```

The API-key file and secret-output directory must already exist with private permissions before the server starts. If configured, the logo-input directory must already exist, must not be group/other writable, and logo files are limited to PNG, JPG/JPEG or SVG up to 2 MiB.

### HTTP mode

`pocket-id-mcp --http [HOST]:PORT` serves MCP streamable HTTP at `/mcp` instead of stdio, for running behind an MCP gateway on a private network. The container image (`Dockerfile`) starts this way on port 8090.

| Variable | Required | Meaning |
|---|---:|---|
| `MCP_AUTH_TOKEN` | yes | Caller token, at least 32 bytes, no whitespace. Every `/mcp` request must carry exactly one `Authorization: Bearer <token>` header. |
| `MCP_ALLOWED_HOST` | yes | The exact `host:port` callers use. Requests with any other `Host` header get 421. |

Both checks run before the request body is read, and the token comparison runs in constant time. `/healthz` returns `ok` without either check and serves nothing else. The server is stateless, never logs request headers, and the `POCKET_ID_*` settings above apply unchanged: the API-key file, secret-output directory and logo directory live on the server's filesystem.

## MCP surface

The current source exposes 16 curated tools:

| Area | Tools | Access |
|---|---:|---|
| Service and OIDC discovery | 2 | Read-only |
| OIDC client inventory | 2 | Read-only |
| User-group and user inventory | 4 | Read-only |
| OIDC client administration | 8 | One read-only secret-inventory tool plus bounded state-changing lifecycle tools; destructive semantics are explicitly annotated |

See the [Tool reference](docs/tools.md) for the complete tool table, inputs, side effects, annotations and security-relevant postconditions.

## Feedback and contributions

Use [GitHub Issues](https://github.com/X1pheR/pocket-id-mcp/issues) for bug reports and feature requests and pull requests for proposed changes. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow, test requirements, and change expectations. Security issues must follow the private process in [SECURITY.md](SECURITY.md).

User-visible release changes are summarized in [CHANGELOG.md](CHANGELOG.md).

## Running from source

The repository includes `uv.lock` for a reproducible source environment.

```bash
uv sync --frozen
POCKET_ID_BASE_URL=https://id.example.com \
POCKET_ID_API_KEY_FILE=/run/secrets/pocket-id-api-key \
POCKET_ID_SECRET_OUTPUT_DIR=/run/secrets/pocket-id-mcp \
uv run --frozen pocket-id-mcp
```

## Security model

- The Pocket ID API key is read from a private local file and is never accepted as an MCP tool argument.
- Generated confidential OIDC client secrets are written directly to a new exclusive mode-`0600` file and are never returned in MCP output. Pocket ID 2.14+ multi-secret rotation keeps existing secrets valid until explicit guarded deletion.
- API calls are restricted to the configured Pocket ID origin; there is no raw request tool.
- HTTP error bodies are reduced to bounded safe messages rather than returned verbatim.
- Restricted-client creation attaches the exact requested groups and verifies security-relevant postconditions. A failed verification triggers best-effort cleanup of the newly created client.
- Allowed-group replacement refuses to operate on an OIDC client that is not already group restricted.
- OIDC client logo management is bounded to safe basenames in an explicitly configured local asset directory; arbitrary filesystem paths and remote image fetching are not exposed.
- OIDC client deletion requires both the current client name and an explicit confirmation flag.
- All tools publish MCP annotations with `openWorldHint=false`; read and destructive semantics are documented in the [Tool reference](docs/tools.md).
- Pocket ID remains the authorization boundary. This MCP does not add a second RBAC or authorization model.

See [SECURITY.md](SECURITY.md) for vulnerability reporting and the maintained security boundary.
See [Secure Development](docs/SECURE-DEVELOPMENT.md) for the project-specific secure-design model and common vulnerability mitigations.

## Deliberate exclusions

The server does not expose:

- arbitrary or raw Pocket ID HTTP requests;
- Pocket ID API-key administration;
- application-wide Pocket ID configuration;
- signup-token administration;
- SCIM administration;
- user mutation;
- arbitrary remote image fetching or unrestricted filesystem image access;
- plaintext API keys or generated OIDC client secrets as MCP inputs or output.

These are product and security boundaries, not missing generic escape hatches.

## Compatibility

Pocket ID v2.14.0 is the tested compatibility baseline for the current `0.1.1` source. Support for other Pocket ID versions is unverified unless it is explicitly documented and covered by validation.

## Development

```bash
./scripts/verify.sh
```

The repository-owned verifier uses the version-pinned `uv` tool container and runs the frozen dependency sync, full test suite, package build and Git diff check. GitHub CI invokes this same verifier rather than maintaining a second acceptance path. Dependency updates are proposed by Dependabot and remain subject to compatibility review. OpenSSF Scorecard runs on `main` and weekly and publishes its public result for independent repository-security review.

Normal development does not publish a release. An accepted strict SemVer tag (`vMAJOR.MINOR.PATCH`) triggers the release workflow, which verifies the exact tag/source/package version, reruns frozen tests, proves two independent wheel/source builds are byte-identical, generates signed GitHub/Sigstore build provenance for the release artifacts, creates a draft release, attaches artifacts plus `SHA256SUMS` and the provenance bundle, and only then publishes the release.

## License

`pocket-id-mcp` is licensed under the MIT License. See [LICENSE](LICENSE).

Pocket ID is a separate upstream project with its own license and project governance.
