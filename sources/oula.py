"""Aloula: shared Faulio platform (see _faulio.py)."""
from sources._faulio import FaulioSource


class Source(FaulioSource):
    code, name = "OULA", "Aloula"
    API, SITE, SITEMAP = "https://aloula.faulio.com/api/v1", "https://aloula.sba.sa", "https://aloula.sba.sa/sitemap.xml"
