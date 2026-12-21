import re
import unicodedata


def normalize_phrase(text: str) -> str:
    """Lower case, no accents, no punctuation, single spaces: "Abre o Chrome!" -> "abre o chrome".

    Dots between letters stay, so a spoken domain such as "youtube.com" survives.
    """
    without_accents = "".join(
        char
        for char in unicodedata.normalize("NFKD", text.lower())
        if not unicodedata.combining(char)
    )
    without_punctuation = re.sub(r"[^\w\s.]|(?<!\w)\.|\.(?!\w)", " ", without_accents)
    return " ".join(without_punctuation.split())
