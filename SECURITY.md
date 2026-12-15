# Security Policy

## Supported versions

Security fixes go into the `main` branch and the next release. NeneBot is maintained by volunteers, so older versions are not patched.

## Reporting a vulnerability

Please report vulnerabilities privately, not in public issues:

1. Open the repository's **Security** tab and choose **Report a vulnerability** (GitHub private vulnerability reporting).
2. If that option is not available, open an issue titled "Security contact request", without any details, and the maintainer will arrange a private channel.

Include the affected version or commit, your configuration (LLM provider, session backend, whether `API_AUTH_TOKENS` is set), steps to reproduce, and the impact you expect. You should get a first response within a week. Please give us a reasonable time to release a fix before disclosing the issue publicly.

## Scope

In scope: the API server, the web UI, the Telegram adapter, the Docker image and the scripts in this repository. Problems in an LLM provider, Ollama or another dependency should go to that project, although we welcome a heads-up if NeneBot needs a workaround or an upgrade.

## Running NeneBot safely

- The `/v1` API is open when `API_AUTH_TOKENS` is empty. Set it before exposing the server beyond your machine.
- Keep API keys in `.env` or your platform's secret settings, never in the repository or the image.
- Rate limits are counted per process. Behind a reverse proxy, trust forwarded headers only from that proxy.
- Do not expose Ollama or Redis to the internet; the Docker Compose file keeps Redis on the internal network.
- Prompt injection is possible with any LLM application: treat replies as untrusted text.

安全问题请私下报告：在仓库的 Security 页面选择 Report a vulnerability；如果没有这个选项，请先开一个不含细节的 issue（标题 "Security contact request"），维护者会安排私下沟通。
