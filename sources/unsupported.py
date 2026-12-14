"""Platforms not scraped (yet) and why. Shown in README."""
REASONS = {
    "IT": "iTunes Search API returns no TV seasons for the Saudi store (country=sa); Apple catalog is covered by APTV.",
    "OSN": "osnplus.com answers HTTP 406 (bot protection) to scripted requests; needs a real browser session or proxy.",
    "WK": "widekhaliji.com does not respond to scripted requests.",
}
