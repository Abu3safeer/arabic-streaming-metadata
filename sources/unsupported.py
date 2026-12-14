"""Platforms not scraped (yet) and why. Shown in README."""
REASONS = {
    "IT": "iTunes Search API returns no TV seasons for the Saudi store (country=sa); Apple catalog is covered by APTV.",
    "OSN": "Partial: movies only, from the public video sitemap. osnplus.com title pages answer HTTP 406 to every scripted client (curl, any UA, headless Chromium); the series sitemap has only URLs and episode entries have no series link, so series are not included.",
    "WK": "No web service: widekhaliji.com has no DNS record (dig returns nothing) and wide.sa is an unrelated agency; Wide exists only as the Android app 'واجد Wide' (com.ims.widekhaliji).",
}
