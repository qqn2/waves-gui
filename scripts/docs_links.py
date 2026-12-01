"""Use the same Markdown sources and relative links on GitHub and in the guide."""

import posixpath
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit

from markdown.extensions import Extension
from markdown.treeprocessors import Treeprocessor
from mkdocs.exceptions import PluginError
from mkdocs.structure.files import File

ROOT = Path(__file__).resolve().parents[1]
GUIDES = ROOT / "docs" / "guides"
REFERENCES = {
    ROOT / "README.md": "project.md",
    ROOT / "docs" / "FORMAT_COMPATIBILITY.md": "format-compatibility.md",
}


class RepositoryLinks(Treeprocessor):
    def run(self, root):
        for tag, attribute in (("a", "href"), ("img", "src")):
            for element in root.iter(tag):
                url = urlsplit(element.get(attribute, ""))
                if url.scheme or url.netloc or not url.path or url.path.startswith("/"):
                    continue
                target = (self.source.parent / unquote(url.path)).resolve()
                if not target.is_relative_to(ROOT) or not target.is_file():
                    raise PluginError(f"Missing link from {self.source.relative_to(ROOT)} to {url.path}")
                if target in REFERENCES:
                    path = REFERENCES[target]
                elif target.is_relative_to(GUIDES):
                    path = target.relative_to(GUIDES).as_posix()
                else:
                    repo_path = quote(target.relative_to(ROOT).as_posix())
                    path = self.repo_url + "/blob/master/" + repo_path
                    element.set(attribute, urlunsplit(("", "", path, url.query, url.fragment)))
                    continue
                path = quote(posixpath.relpath(path, self.page_dir))
                element.set(attribute, urlunsplit(("", "", path, url.query, url.fragment)))


class GuideExtension(Extension):
    def extendMarkdown(self, md):
        # Runs after Markdown parses links and before MkDocs converts them to HTML URLs.
        links = RepositoryLinks(md)
        links.source = self.source
        links.page_dir = self.page_dir
        links.repo_url = self.repo_url
        md.treeprocessors.register(links, "waves_repo_links", 2)


extension = GuideExtension()


def on_config(config):
    extension.repo_url = config.repo_url.rstrip("/")
    if extension not in config.markdown_extensions:
        config.markdown_extensions.append(extension)
    return config


def on_files(files, config):
    for source, name in REFERENCES.items():
        files.append(File.generated(config, name, abs_src_path=str(source)))


def on_page_markdown(markdown, page, **kwargs):
    extension.source = Path(page.file.abs_src_path)
    extension.page_dir = posixpath.dirname(page.file.src_uri) or "."
