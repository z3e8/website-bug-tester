# website-bug-tester

AI agent that opens a website, behaves like a real user, tests key flows, and outputs a bug report.

## Setup

```bash
pip install -r requirements.txt
playwright install chromium
cp .env.example .env   # add your ANTHROPIC_API_KEY
```

## Usage

```bash
python run.py <url> [--test signup|checkout|general]
```

**Examples:**

```bash
python run.py https://example.com
python run.py https://myapp.com --test signup
python run.py https://myshop.com --test checkout
```

## Output

- Live browser window showing the agent in action
- Step-by-step log printed to the terminal
- Screenshots saved to `screenshots/<timestamp>/`
- Markdown bug report saved to `reports/<timestamp>.md`

## Test Types

| Type | What it tests |
|------|---------------|
| `general` | Homepage, nav links, basic UI health |
| `signup` | Find and complete the registration flow |
| `checkout` | Find a product, add to cart, attempt checkout |
