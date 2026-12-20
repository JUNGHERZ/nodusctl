"""The website (scripts/build-site.py): the Markdown of the docs, and a whole build into a temporary folder."""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build-site.py")
site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site)


def render(md: str, lang: str = "en") -> str:
    return site.Doc(lang, "app-file", md).html


class Markdown(unittest.TestCase):
    def test_title_lead_and_anchors(self):
        d = site.Doc("en", "dns", "# DNS\n\nFirst paragraph.\n\n## Domains, SSL, redirects\n\n## Domains, SSL, redirects\n")
        self.assertEqual(d.title, "DNS")
        self.assertEqual(d.lead_text, "First paragraph.")
        self.assertIn('<p class="lead">First paragraph.</p>', d.html)
        self.assertIn('id="domains-ssl-redirects"', d.html)
        self.assertIn('id="domains-ssl-redirects-1"', d.html)

    def test_slugs_follow_github(self):
        self.assertEqual(site.slugify("The app file in the repository"), "the-app-file-in-the-repository")
        self.assertEqual(site.slugify("Env und Geheimnisse: `.env`"), "env-und-geheimnisse-env")
        self.assertEqual(site.slugify("Weg von Easypanel – in einem Schritt"), "weg-von-easypanel--in-einem-schritt")

    def test_inline(self):
        html = render("A **bold** `code <x>` and [the `CLI`](cli.md#flags) and [notice](../../NOTICE).")
        self.assertIn("<strong>bold</strong>", html)
        self.assertIn("<code>code &lt;x&gt;</code>", html)
        self.assertIn('<a href="/docs/cli/#flags">the <code>CLI</code></a>', html)
        self.assertIn('href="https://github.com/JUNGHERZ/nodusctl/blob/main/NOTICE"', html)
        self.assertIn('href="/de/docs/"', render("[Einführung](introduction.md)", "de"))

    def test_tight_list_with_code_and_continuation(self):
        html = render("1. Hand it over:\n   ```bash\n   nodusctl web-1 app add shop --stdin < shop.toml\n   ```\n"
                      "   It checks the file.\n2. Start it.\n")
        self.assertTrue(html.startswith("<ol><li>Hand it over:\n<pre"), html)
        self.assertIn("&lt; shop.toml</code></pre>\nIt checks the file.</li><li>Start it.</li></ol>", html)

    def test_loose_and_nested_lists(self):
        html = render("- one\n\n- two\n  - inner `a`\n  - inner b\n")
        self.assertIn("<ul><li><p>one</p></li><li><p>two</p>\n<ul><li>inner <code>a</code></li>", html)
        self.assertIn('<ol start="3">', render("3. three\n4. four\n"))

    def test_table_with_escaped_pipe(self):
        html = render("| Flag | Means |\n|---|---|\n| `a\\|b` | either |\n")
        self.assertIn('<div class="table-wrap"><table><thead><tr><th scope="col">Flag</th>', html)
        self.assertIn("<td><code>a|b</code></td><td>either</td>", html)

    def test_code_comments_and_toml_sections(self):
        html = render('```toml\n[source] # where\nrepo = "a#b"\n```\n')
        self.assertIn('<span class="k">[source] </span><span class="c"># where</span>', html)
        self.assertIn("repo = &quot;a#b&quot;", html)


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "site"
        cls.problems = site.build(cls.out)
        cls.pages = sorted(cls.out.rglob("*.html"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def read(self, path: str) -> str:
        return (self.out / path).read_text(encoding="utf-8")

    def test_links_lead_somewhere(self):
        self.assertEqual(self.problems, [])

    def test_social_image_per_language(self):
        for page, image in (("index.html", "/assets/og-image.png"), ("de/index.html", "/assets/og-image.de.png"),
                            ("docs/cli/index.html", "/assets/og-image.png"),
                            ("de/docs/cli/index.html", "/assets/og-image.de.png")):
            with self.subTest(page=page):
                html = self.read(page)
                self.assertIn(f'<meta property="og:image" content="{site.BASE}{image}">', html)
                self.assertIn(f'<meta name="twitter:image" content="{site.BASE}{image}">', html)

    def test_pages_in_both_languages(self):
        for path in ("index.html", "de/index.html", "imprint/index.html", "de/impressum/index.html",
                     "privacy/index.html", "de/datenschutz/index.html", "license/index.html", "de/lizenz/index.html",
                     "404.html", "llms.txt", "sitemap.xml", "robots.txt", "CNAME", "favicon.ico",
                     "assets/site.css", "assets/site.js", "assets/og-image.png", "assets/og-image.de.png",
                     "assets/fonts/manrope-latin-700.woff2"):
            self.assertTrue((self.out / path).is_file(), path)
        for lang, base in (("en", "docs"), ("de", "de/docs")):
            for slug in site.ORDER:
                page = f"{base}/index.html" if slug == "introduction" else f"{base}/{slug}/index.html"
                self.assertTrue((self.out / page).is_file(), page)
                self.assertEqual(self.read(f"{base}/{slug}.md"), (ROOT / "docs" / lang / f"{slug}.md").read_text())
        self.assertEqual(self.read("CNAME").strip(), "nodusctl.dev")

    def test_every_page_has_the_theme_switch_and_a_strict_policy(self):
        digest = base64.b64encode(hashlib.sha256(site.THEME_SCRIPT.encode()).digest()).decode()
        for p in self.pages:
            text = p.read_text(encoding="utf-8")
            head = text[:text.index("</head>")]
            name = str(p.relative_to(self.out))
            self.assertIn(f"'sha256-{digest}'", head, name)
            self.assertLess(head.index("Content-Security-Policy"), head.index("<script>"), name)
            self.assertIn(f"<script>{site.THEME_SCRIPT}</script>", head, name)
            self.assertIn("data-theme-toggle", text, name)
            self.assertIn('localStorage.getItem("nodus-theme")', head, name)
            self.assertNotRegex(text, r"\sstyle=", name)
            self.assertNotRegex(text, r"\son[a-z]+=", name)
            scripts = re.findall(r"<script(?: ([^>]*))?>", text)
            self.assertTrue(all(a in (None, "", 'type="application/ld+json"') or a.startswith("src=") for a in scripts),
                            (name, scripts))

    def test_languages_point_at_each_other(self):
        for p in self.pages:
            text = p.read_text(encoding="utf-8")
            alts = dict(re.findall(r'<link rel="alternate" hreflang="(en|de)" href="https://nodusctl\.dev([^"]+)">', text))
            if not alts:
                continue
            for lang, path in alts.items():
                target = site.out_file(self.out, path)
                self.assertTrue(target.is_file(), (p, path))
                self.assertIn(f'<html lang="{lang}"', target.read_text(encoding="utf-8"), path)

    def test_search_index(self):
        for base in ("docs", "de/docs"):
            entries = json.loads(self.read(f"{base}/search.json"))
            self.assertGreater(len(entries), len(site.ORDER))
            for e in entries:
                self.assertEqual(set(e), {"t", "h", "u", "x"})
                path, _, anchor = e["u"].partition("#")
                page = site.out_file(self.out, path).read_text(encoding="utf-8")
                if anchor:
                    self.assertIn(f'id="{anchor}"', page, e["u"])

    def test_llms_txt_and_sitemap(self):
        llms = self.read("llms.txt")
        self.assertTrue(llms.startswith("# Nodus\n\n> "))
        for slug in site.ORDER:
            self.assertIn(f"https://nodusctl.dev/docs/{slug}.md", llms)
        sitemap = self.read("sitemap.xml")
        self.assertEqual(sitemap.count("<loc>"), 2 * len(site.ORDER) + 8)
        self.assertNotIn("404", sitemap)


if __name__ == "__main__":
    unittest.main()
