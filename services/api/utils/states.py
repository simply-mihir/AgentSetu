"""Indian states and union territories with their GST codes."""

STATES = {
    "Andaman and Nicobar Islands": "35", "Andhra Pradesh": "37", "Arunachal Pradesh": "12", "Assam": "18", "Bihar": "10",
    "Chandigarh": "04", "Chhattisgarh": "22", "Dadra and Nagar Haveli and Daman and Diu": "26", "Delhi": "07", "Goa": "30",
    "Gujarat": "24", "Haryana": "06", "Himachal Pradesh": "02", "Jammu and Kashmir": "01", "Jharkhand": "20", "Karnataka": "29",
    "Kerala": "32", "Ladakh": "38", "Lakshadweep": "31", "Madhya Pradesh": "23", "Maharashtra": "27", "Manipur": "14",
    "Meghalaya": "17", "Mizoram": "15", "Nagaland": "13", "Odisha": "21", "Puducherry": "34", "Punjab": "03", "Rajasthan": "08",
    "Sikkim": "11", "Tamil Nadu": "33", "Telangana": "36", "Tripura": "16", "Uttar Pradesh": "09", "Uttarakhand": "05",
    "West Bengal": "19",
}
NAMES = {code: name for name, code in STATES.items()}
# These have no state GST of their own; the second half of the tax is called UTGST there.
UNION_TERRITORIES = {"04", "26", "31", "35", "38"}

_OTHER_NAMES = {
    "orissa": "Odisha", "pondicherry": "Puducherry", "uttaranchal": "Uttarakhand", "new delhi": "Delhi", "nct of delhi": "Delhi",
    "delhi ncr": "Delhi", "chattisgarh": "Chhattisgarh", "tamilnadu": "Tamil Nadu", "andaman and nicobar": "Andaman and Nicobar Islands",
    "dadra and nagar haveli": "Dadra and Nagar Haveli and Daman and Diu", "daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
    "an": "Andaman and Nicobar Islands", "ap": "Andhra Pradesh", "ar": "Arunachal Pradesh", "as": "Assam", "br": "Bihar",
    "ch": "Chandigarh", "cg": "Chhattisgarh", "dl": "Delhi", "ga": "Goa", "gj": "Gujarat", "hr": "Haryana", "hp": "Himachal Pradesh",
    "jk": "Jammu and Kashmir", "jh": "Jharkhand", "ka": "Karnataka", "kl": "Kerala", "la": "Ladakh", "ld": "Lakshadweep",
    "mp": "Madhya Pradesh", "mh": "Maharashtra", "mn": "Manipur", "ml": "Meghalaya", "mz": "Mizoram", "nl": "Nagaland",
    "od": "Odisha", "or": "Odisha", "py": "Puducherry", "pb": "Punjab", "rj": "Rajasthan", "sk": "Sikkim", "tn": "Tamil Nadu",
    "ts": "Telangana", "tg": "Telangana", "tr": "Tripura", "up": "Uttar Pradesh", "uk": "Uttarakhand", "wb": "West Bengal",
}
_KNOWN = {name.lower(): name for name in STATES} | _OTHER_NAMES


def state_name(text: str) -> str | None:
    """The official name for whatever was typed, or None."""
    return _KNOWN.get(" ".join(text.lower().replace("&", " and ").replace(".", "").split()))
