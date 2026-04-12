# Demo Site

A fake SaaS landing page with intentional bugs for testing the agent against.

## Run it

```bash
cd demo_site
python -m http.server 8080
```

Then in another terminal:

```bash
python run.py http://localhost:8080 --test signup
python run.py http://localhost:8080 --test general
```

## Bugs planted

| # | Type | Description |
|---|------|-------------|
| 1 | Broken image | Hero dashboard image (`/static/dashboard-preview.png`) doesn't exist |
| 2 | Broken nav links | `/pricing`, `/about`, `/blog` all 404 |
| 3 | Misleading copy | Password hint says "8 characters" but validation requires 12 |
| 4 | Console error | Analytics init crashes on every page load |
| 5 | Form validation bug | Valid passwords ("TestPass123!") are rejected as "too weak" |
| 6 | JS ReferenceError | Form submit calls `submitToServer()` which is never defined |
