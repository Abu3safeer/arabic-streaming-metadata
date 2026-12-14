"""Platform registry. Every source module exposes a class with:
    code, name, list_titles() -> iterable of (id, url, lastmod|None), fetch_title(id, url) -> dict (core.new_title schema)
"""
import importlib

PLATFORMS = {
    "AMZN": "Amazon Prime Video", "APTV": "Apple TV", "ARBY": "Alarabyplus", "DP": "Dubai Plus",
    "DSNP": "Disney+", "HP": "Hilal Play", "IT": "iTunes", "MRYA": "Maraya", "NF": "Netflix",
    "NP": "Noor Play", "ORBIT": "Orbit Now", "OSN": "OSN+", "OULA": "Aloula", "SHA": "Shasha",
    "SHAHID": "Shahid", "STARZ": "STARZPLAY", "STC": "STC TV", "TOD": "TOD", "VIU": "Viu",
    "WCHT": "Watch It", "WK": "Wide Khaliji", "YANGO": "Yango Play",
}


def get_source(code):
    from sources import generic
    if code in generic.CONFIGS:
        return generic.GenericSource(code)
    mod = importlib.import_module("sources.%s" % code.lower())
    return mod.Source()
