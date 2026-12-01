# RackInsight AI

**Intelligent Diagnostics. Faster Troubleshooting.**

RackInsight AI is a troubleshooting assistant for AI server rack validation. A technician describes a failed test in a chat window, and the agent asks follow-up questions, narrows down the likely cause, and recommends checks, fixes, and which tests to rerun.

The agent only recommends. The technician approves and performs every action.

Term project for Computer & Network Security I, UMass Lowell.

---

## How it works

```
Browser chat page  →  Flask server (HTTPS)  →  knowledge base lookup  →  Google Gemini  →  reply
```

1. The technician types a failure, for example `CT validation failed`.
2. The server matches the message against the knowledge base of 10 documented failures.
3. The matching entry and the conversation are sent to Google Gemini with the agent's rules.
4. Gemini replies like a senior engineer would: it asks for missing evidence, then recommends a fix.

If a failure isn't in the knowledge base, the agent says so and recommends escalating to an engineer instead of guessing.

---

## What's in the repository

| Path | What it is |
|---|---|
| `app.py` | Web server. Serves the chat page over HTTPS and applies the security limits. |
| `chat.py` | Terminal version of the agent, useful for quick testing. |
| `src/rackinsight/agent.py` | One technician's conversation with the agent. |
| `src/rackinsight/knowledge_base.py` | Finds the knowledge base entries that match a message. |
| `src/rackinsight/llm.py` | Connects to Google Gemini. |
| `src/rackinsight/prompts.py` | The agent's rules (system prompt). |
| `data/knowledge_base/failures.json` | The 10 documented failures: causes, questions, checks, fixes, tests to rerun. |
| `templates/index.html`, `static/chat.js` | The chat page. |
| `tests/` | Automated tests (pytest). |
| `requirements.txt` | Python libraries the project needs. |
| `.env.example` | Template for your own `.env` settings file. |

**Not in the repository on purpose:** `.env` (API key and secrets), `certs/` (HTTPS private key), and `.venv/` (installed libraries). Each person creates these on their own machine.

---

## Requirements

- **Python 3.10 or newer**
- **Git**
- **A Google Gemini API key** (free) from [aistudio.google.com/apikey](https://aistudio.google.com/apikey)
- **mkcert**, to create a local HTTPS certificate
  - Mac: `brew install mkcert`
  - Windows: `winget install FiloSottile.mkcert`

Python libraries (installed in step 2 below): `google-genai`, `flask`, `python-dotenv`, `pydantic`, `pytest`.

---

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/Het4380/rackinsight-ai.git
cd rackinsight-ai
```

### 2. Create a virtual environment and install the libraries

Mac / Linux:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows:
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Your terminal prompt should now start with `(.venv)`.

### 3. Create your `.env` file

Copy the template:

```bash
cp .env.example .env
```

On Windows, use `copy .env.example .env`.

Then open `.env` and fill in:

- `GEMINI_API_KEY`: your own key from AI Studio
- `FLASK_SECRET_KEY`: a random value. Generate one with:
  ```bash
  python -c "import secrets; print(secrets.token_hex(32))"
  ```

Never commit `.env` or share your API key.

### 4. Create the HTTPS certificate

```bash
mkcert -install
mkdir certs
mkcert -cert-file certs/cert.pem -key-file certs/key.pem localhost 127.0.0.1
```

`mkcert -install` asks for your computer password once. It makes your browser trust certificates created on your machine.

---

## Running the agent

### Web interface

```bash
python app.py
```

Open **https://localhost:5001** in your browser. Press **Ctrl+C** in the terminal to stop the server.

### Terminal version

```bash
python chat.py
```

Type `exit` to quit.

### Things to try

- `CT validation failed`, then answer its questions
- `got XID 79 on GPU 3 of CT06`
- `ECC error detected during memory check on CT04`
- `the fan on CT01 is making a loud noise` (not in the knowledge base, so it should recommend escalating)

---

## Running the tests

```bash
pytest -v
```

All 40 tests should pass. They don't call Gemini, so they're free and take about a second.

---

## Security

- **Secrets** stay in `.env`, which is excluded from Git. The API key is never sent to the browser or the model.
- **HTTPS** with a secure, HttpOnly, SameSite session cookie.
- **Prompt injection:** user messages are marked as untrusted, and the agent has no tools that can change anything.
- **Script injection (XSS):** messages are displayed as plain text, and the page only runs scripts from its own server.
- **Abuse limits:** 20 messages per minute, 2,000 characters per message, 40 messages per conversation.
- **Errors:** users see a generic message; details only go to the server log.

---

## Known limitations

- The troubleshooting steps for the 10 failures were written from general knowledge and still need to be checked against Dell's real procedures.
- Only 10 failures are covered; anything else is escalated.
- There is no login, so anyone who can reach the server can use it.
- The agent can't read log files yet; technicians type the failure.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError` | Make sure the prompt shows `(.venv)`. If not, activate it (step 2). |
| `KeyError: 'GEMINI_API_KEY'` or `'FLASK_SECRET_KEY'` | Your `.env` file is missing or a value is empty (step 3). |
| `FileNotFoundError` for `certs/cert.pem` | Create the certificate (step 4). |
| Browser says the connection isn't private | Run `mkcert -install`, then restart the browser. |
| "The agent ran into a problem" | Check the terminal running `app.py` for the error. Often it's Gemini's free-tier limit; wait a minute and try again. |

---

## Team

- **Clauvis Ngong**, Team Leader and Domain Expert
- **Het Patel**, Lead Developer

---

## Phase 3: Deployment and Security Enhancements

### Application configuration

- Python 3.12
- Flask web framework
- Gunicorn application server
- Google Gemini 3.5 Flash-Lite
- JSON-based troubleshooting knowledge base

### Security enhancements

- HTTP Basic Authentication over HTTPS.
- Protection against unauthorized API access.
- Authentication configuration validation.
- Rate limiting of failed authentication attempts.
- Maximum of 10 failed authentication attempts per minute.
- Bounded rate-limit storage with a maximum of 4096 keys.
- Expired rate-limit record cleanup.
- Secure session cookies and HTTP security headers.

### Automated testing

The Phase 3 test suite contains 40 automated tests:

- 14 knowledge base tests.
- 9 original web functionality and security tests.
- 12 authentication tests.
- 3 authentication abuse protection tests.
- 2 rate-limit storage protection tests.

Run the tests using:

    RACKINSIGHT_REQUIRE_AUTH=0 python -m pytest -v

### Render deployment

Build command:

    pip install -r requirements.txt

Start command:

    bash deployment/render/start.sh

HTTPS is managed by Render.

Authentication must be enabled in shared environments.
All credentials must be configured through protected
environment variables.

### Deployment limitations

- Conversations and rate-limit records are stored in memory.
- Server restarts reset conversations and rate limits.
- A single synchronous Gunicorn worker is used.
- Shared classroom credentials do not provide individual
  user accountability.
- Reverse proxies may affect client IP identification.
- Gemini API availability and quotas affect agent availability.
- Troubleshooting recommendations require human verification.
- Only synthetic or authorized non-confidential data may be used.
