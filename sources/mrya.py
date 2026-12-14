"""Maraya: shared Faulio platform (see _faulio.py)."""
from sources._faulio import FaulioSource


class Source(FaulioSource):
    code, name = "MRYA", "Maraya"
    API, SITE, SITEMAP = "https://maraya.faulio.com/api/v1", "https://maraya.sba.net.ae", "https://maraya.sba.net.ae/sitemap.xml"
