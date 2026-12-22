"""The user's own folders, by the names people say out loud."""

from minerva_agent.domain.phrase import normalize_phrase

KNOWN_FOLDERS = ("downloads", "documents", "desktop", "pictures", "music", "videos")

SPOKEN_FOLDERS = {
    "download": "downloads",
    "downloads": "downloads",
    "baixados": "downloads",
    "documento": "documents",
    "documentos": "documents",
    "meus documentos": "documents",
    "area de trabalho": "desktop",
    "desktop": "desktop",
    "imagem": "pictures",
    "imagens": "pictures",
    "foto": "pictures",
    "fotos": "pictures",
    "musica": "music",
    "musicas": "music",
    "video": "videos",
    "videos": "videos",
}


def known_folder(spoken: str) -> str | None:
    """ "Downloads" for "download", "Área de Trabalho"... or None when it is not one of them."""
    words = normalize_phrase(spoken).split()
    if words and words[0] in ("de", "do", "da", "dos", "das", "minha", "meus", "minhas"):
        words = words[1:]
    return SPOKEN_FOLDERS.get(" ".join(words))
