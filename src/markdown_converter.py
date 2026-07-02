from bs4 import BeautifulSoup
from markdownify import markdownify
import re

class MarkdownConverter:
    
    def convert(self, html: str) -> str:
        """
        Convert HTML article body to clean Markdown.
        """
        soup = BeautifulSoup(html, "html.parser")

        # Remove scripts & styles if any
        for tag in soup(["script", "style"]):
            tag.decompose()

        clean_html = str(soup)

        markdown = markdownify(
            clean_html,
            heading_style="ATX"   # # ## ###
        )

        markdown = self.clean_markdown(markdown)

        return markdown
    

    def clean_markdown(self, markdown: str) -> str:
        """
        Remove navigation, footer, and clean up markdown.
        """

        lines = markdown.splitlines()
        cleaned = []

        skip_toc = True

        for line in lines:
            stripped = line.strip()

            # Skip table of contents at beginning
            if skip_toc:
                if stripped.startswith("#"):
                    skip_toc = False
                else:
                    continue

            cleaned.append(line)

        markdown = "\n".join(cleaned)

        # Delete Footer begin with That's all
        markdown = re.sub(
            r"\n#{1,6}\s+\*{0,2}That's all!?[\s\S]*$",
            "",
            markdown,
            flags=re.IGNORECASE,
        )

        # Remove excessive blank lines
        markdown = re.sub(r"\n{3,}", "\n\n", markdown)

        return markdown.strip()