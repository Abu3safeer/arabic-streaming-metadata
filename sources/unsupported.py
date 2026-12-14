"""Platforms not scraped (yet) and why. Shown in README."""
REASONS = {
    "IT": "iTunes Search API returns no TV seasons for the Saudi store (country=sa); Apple catalog is covered by APTV.",
    "OSN": "osnplus.com answers HTTP 406 (bot protection) to scripted requests; needs a real browser session or proxy.",
    "WK": "widekhaliji.com does not respond to scripted requests.",
    "OULA": "aloula.sa did not resolve / respond from the scraper host.",
    "MRYA": "Maraya pages are client-side rendered (no metadata in HTML); catalog is listed in a public sitemap but data needs its private API.",
    "DP": "Dubai Plus pages are client-side rendered (no metadata in HTML); sitemap lists ~700 titles but data needs its app API.",
    "HP": "Hilal Play pages are client-side rendered (no metadata in HTML); data needs its app API.",
}
