from pathlib import Path

class FileWriter:

    def __init__(self):

        self.output_dir = Path("data/markdown")

        self.output_dir.mkdir(parents=True, exist_ok=True)

    def save(self, filename: str, content: str):

        filepath = self.output_dir / f"{filename}.md"

        filepath.write_text(content, encoding="utf-8")