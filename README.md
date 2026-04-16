# website-bug-tester

AI agent that opens a website, behaves like a real user, tests key flows, and outputs a bug report.

The agent navigates a real browser, interacts with forms, and identifies failures — then produces a color-coded HTML report with screenshots and a bug list.

## Setup

```bash
pip install -r requirements.txt
playwright install chromium
cp .env.example .env   # add your ANTHROPIC_API_KEY
```

## Usage

```bash
# Run a preset test flow
python run.py <url> [--test signup|checkout|general]

# Or describe the task in plain English
python run.py <url> --task "test if a user can reset their password"

# Record a video of the browser session
python run.py <url> --test signup --video
```

**Examples:**

```bash
python run.py https://myapp.com --test signup
python run.py https://myshop.com --test checkout --video
python run.py https://example.com --task "find the contact form and submit it"
```

## Output

| Artifact | Location |
|----------|----------|
| HTML report (with embedded screenshots) | `reports/<timestamp>_<type>.html` |
| Markdown report | `reports/<timestamp>_<type>.md` |
| Screenshots | `screenshots/<timestamp>/step_NN.png` |
| Video (if `--video`) | `videos/<timestamp>/*.webm` |

## Test types

| Flag | What it tests |
|------|---------------|
| `general` | Homepage load, nav links, primary UI flow |
| `signup` | Find and complete the registration form |
| `checkout` | Find a product, add to cart, attempt checkout |
| `--task "..."` | Any flow described in natural language |

## Demo site

A purposely broken local SaaS site for reliable demos:

```bash
cd demo_site && python -m http.server 8080
# in another terminal:
python run.py http://localhost:8080 --test signup
```

See [`demo_site/README.md`](demo_site/README.md) for the full list of planted bugs.

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | required | Your Anthropic API key |
| `MODEL` | `claude-opus-4-6` | LLM model to use |
| `HEADLESS` | `false` | Hide the browser window |
# website-bug-tester
