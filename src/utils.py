import re

def slugify(title: str) -> str:
    """
    Convert article title to filename.
    """

    title = title.lower()

    title = re.sub(r'[^a-z0-9]+', '-', title)

    title = title.strip("-")

    return title