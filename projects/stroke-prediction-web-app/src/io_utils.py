import pandas as pd

_ENCODINGS = ("utf-8", "latin-1", "ISO-8859-1", "cp1252")


def read_csv_safe(path, **kwargs):
    for enc in _ENCODINGS:
        try:
            return pd.read_csv(path, encoding=enc, on_bad_lines="skip", low_memory=False, **kwargs)
        except (UnicodeDecodeError, pd.errors.ParserError):
            continue
    return pd.read_csv(path, engine="python", on_bad_lines="skip", **kwargs)
