# Security Policy & Architecture

## Security Philosophy

X-Growth Studio is designed with an **offline-first and zero-leakage** security architecture. We recognize that automated browser tools interact with authenticated user sessions, and protecting account credentials is our highest priority.

---

## Architecture & Data Flow Guarantees

1. **Strictly Local CDP Automation**:
   - Browser control operates entirely over Chrome DevTools Protocol (CDP) connected to `127.0.0.1`.
   - The application does **not** export, store, or transmit your 𝕏 cookies, session keys, or login credentials.
   - All browser operations are performed directly within your local AdsPower environment.

2. **Isolated LLM Context**:
   - Only public post text and necessary commentary context are sent to configured LLM inference endpoints (e.g., DeepSeek, OpenAI, Qwen).
   - Zero account metadata, user handles, passwords, or session tokens are included in AI reasoning prompts.

3. **Multi-Provider Vault Encryption**:
   - All third-party API keys are encrypted at rest in local SQLite using AES-256-GCM with PBKDF2-HMAC-SHA256 key derivation.
   - Master password protection guards the vault; leaving the default password active triggers an explicit security alert.

---

## Safe Usage Guidelines

- **Use Secondary Accounts for Testing**: When first running automation workflows, test behaviors on a secondary account to understand pacing, cadence, and interaction styles.
- **Change Master Password**: Never run in production with the default password. Define `MASTER_PASSWORD` in `.env` with a high-entropy passphrase.
- **Audit From Source**: For complete peace of mind, we encourage all security-conscious developers to clone and inspect the source code directly rather than executing pre-compiled binaries:
  ```bash
  git clone https://github.com/alqnOffical/x-growth-studio.git
  cd x-growth-studio
  pip install -r requirements.txt
  python app.py
  ```

---

## Transparent Release Builds

All binary distributions attached to GitHub Releases are generated transparently by GitHub Actions CI/CD runners directly from tagged git commits. Every build is accompanied by SHA-256 integrity checksums to prevent any unauthorized tampering.

---

## Reporting Vulnerabilities

If you discover a security vulnerability, please report it privately via GitHub Security Advisories or open an issue labeled `security`.
