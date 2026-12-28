"""Registry search against canned listings. Nothing is downloaded and the real registry isn't contacted."""
import io
import json
import unittest
from unittest import mock
import urllib.error
import urllib.parse

from core import connectors, marketplace
from test_automata import Base


def package(**kw):
    return dict(dict(registryType="npm", identifier="@ann/mcp-notes", version="1.2.0", transport=dict(type="stdio")), **kw)


def entry(name="io.github.ann/mcp-notes", *packages, status="active", **server):
    return dict(server=dict(name=name, description="Keeps notes", version="1.2.0", packages=list(packages), **server),
                _meta={marketplace.OFFICIAL: dict(status=status)})


class MarketplaceTests(unittest.TestCase):
    def setUp(self):
        which = mock.patch.object(marketplace.shutil, "which", return_value="/usr/bin/x")
        which.start()
        self.addCleanup(which.stop)

    def search(self, query, *pages):
        """Results for `pages`, a list of rows per page; self.asked holds the terms sent."""
        self.asked = []

        def fetch(term, cursor):
            self.asked.append(term)
            at = int(cursor or 0)
            return (pages[at] if at < len(pages) else []), str(at + 1) if at + 1 < len(pages) else None
        with mock.patch.object(marketplace, "_fetch", fetch):
            return marketplace.search(query)

    def parts(self, **kw):
        item = marketplace.listing(entry("io.github.ann/notes", package(**kw)))
        return item and item["parts"]

    def test_commands_are_pinned_and_start_with_a_known_runner(self):
        self.assertEqual(self.parts(), ["npx", "-y", "@ann/mcp-notes@1.2.0"])
        self.assertEqual(self.parts(registryType="pypi", identifier="mcp-notes"), ["uvx", "mcp-notes@1.2.0"])
        self.assertEqual(self.parts(runtimeArguments=[dict(type="positional", value="-y")]), ["npx", "-y", "@ann/mcp-notes@1.2.0"])
        self.assertEqual(self.parts(packageArguments=[dict(type="positional", value="serve"), dict(type="named", name="--mode", value="ro"),
                                                      dict(type="named", name="--root", isRequired=True), dict(type="named", name="--extra")]),
                         ["npx", "-y", "@ann/mcp-notes@1.2.0", "serve", "--mode", "ro", "--root", 0])

    def test_unsafe_or_unsupported_listings_are_left_out(self):
        for kw in (dict(identifier="--registry=http://evil"), dict(identifier="a b"), dict(identifier="../x"), dict(identifier=None),
                   dict(version="latest; rm -rf ~"), dict(version="--call"), dict(version=None), dict(registryType="oci"),
                   dict(transport=dict(type="sse")), dict(transport=None), dict(registryBaseUrl="https://npm.evil.example"),
                   dict(registryBaseUrl="https://npmjs.org.evil.example"), dict(runtimeArguments=[dict(type="named", name="--registry", value="x")]),
                   dict(packageArguments=[dict(type="positional", value="$(id)")]), dict(packageArguments=[dict(type="positional", value="a&calc")]),
                   dict(packageArguments=[dict(type="positional", value="{root}")]), dict(packageArguments=[dict(type="named", name="root", isRequired=True)]),
                   dict(environmentVariables=[dict(name="A=1 B", isRequired=True)])):
            self.assertIsNone(self.parts(**kw), kw)
        for row in ({}, dict(server=None), dict(server=dict(name=3)), entry("a/b"), dict(server=dict(name="a/b", packages="x"))):
            self.assertIsNone(marketplace.listing(row))

    def test_inputs(self):
        item = marketplace.listing(entry("com.acme/notes", package(environmentVariables=[
            dict(name="KEY", isRequired=True, isSecret=True, description="Your\nkey"), dict(name="URL", default="https://x")])))
        self.assertEqual([(i["label"], i["required"], i["secret"], i["hint"]) for i in item["inputs"]],
                         [("KEY", True, True, ""), ("URL", False, False, "https://x")])
        self.assertEqual(item["inputs"][0]["description"], "Your key")

    def test_names_publishers_and_links(self):
        for name, who, short in (("io.github.ann/mcp-notes", "github.com/ann", "notes"), ("com.acme/mcp", "acme.com", "acme"),
                                 ("com.acme.mcp/server", "mcp.acme.com", "connector"), ("dev.x/github-organization-signal-scanner", "x.dev", "github-organization")):
            item = marketplace.listing(entry(name, package()))
            self.assertEqual((item["publisher"], item["short"]), (who, short))
            self.assertRegex(item["short"], r"^[a-z0-9][a-z0-9_-]{0,23}$")
        for url, kept in (("https://github.com/ann/notes", True), ("javascript:alert(1)", False), ('https://x/" onclick="', False)):
            self.assertEqual(bool(marketplace.listing(entry("a.b/c", package(), repository=dict(url=url)))["source"]), kept)

    def test_missing_runner_is_named(self):
        with mock.patch.object(marketplace.shutil, "which", return_value=None):
            self.assertEqual(marketplace.listing(entry("a.b/c", package()))["missing"], "Node.js")

    def test_search_filters_sorts_and_pages(self):
        rows = [entry("io.github.bob/weather", package()), entry("io.github.ann/github-cards", package()), entry("com.acme/github", package()),
                entry("io.github.eve/github", package(), status="deleted"), entry("io.github.zed/github-remote")]
        r = self.search("GitHub", rows[:2], rows[2:])
        self.assertEqual([i["name"] for i in r["items"]], ["com.acme/github", "io.github.ann/github-cards"])
        self.assertEqual((r["other"], r["more"]), (1, False))

    def test_several_words_fall_back_to_the_longest(self):
        rows = [entry("com.acme/drive", package(), title="Google Drive")]
        with mock.patch.object(marketplace, "_fetch", lambda term, cursor: (rows if term == "google" else [], None)):
            self.assertEqual(len(marketplace.search("google drive")["items"]), 1)
        self.search("google drive", [])
        self.assertEqual(self.asked, ["google-drive", "google"])

    def test_paging_stops(self):
        r = self.search("zebra", *[[]] * 50)
        self.assertEqual((len(self.asked), r["more"]), (marketplace.PAGES, True))
        self.assertEqual(len(self.search("notes", [entry(f"a.b/notes{i}", package()) for i in range(60)])["items"]), marketplace.SHOWN)

    def test_problems_read_well(self):
        for bad in (None, "", "a", "x" * 61, "!!!"):
            with self.assertRaises(ValueError):
                marketplace.search(bad)
        for failure in (urllib.error.HTTPError("u", 503, "x", {}, io.BytesIO()), urllib.error.URLError("no"), TimeoutError()):
            with mock.patch.object(marketplace.urllib.request, "urlopen", side_effect=failure), self.assertRaisesRegex(ValueError, "Registry"):
                marketplace.search("notes")

    def test_request(self):
        with mock.patch.object(marketplace.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(dict(servers=[], metadata={})).encode())) as sent:
            marketplace.search("notes")
        url = urllib.parse.urlsplit(sent.call_args[0][0].full_url)
        self.assertEqual((url.scheme, url.hostname), ("https", "registry.modelcontextprotocol.io"))
        self.assertEqual(urllib.parse.parse_qs(url.query)["search"], ["notes"])


class MarketplaceApi(Base):
    def test_route(self):
        found = dict(items=[], other=0, more=False)
        with mock.patch.object(marketplace, "search", return_value=found) as search:
            self.assertEqual(self.c.post("/api/marketplace", dict(query="notes")), (200, found))
            search.assert_called_once_with("notes")
        self.assertEqual(self.c.post("/api/marketplace", dict(query=""))[0], 400)

    def test_commands_fit_the_connector_form(self):
        item = marketplace.listing(entry("a.b/c", package()))
        with mock.patch.object(connectors.shutil, "which", return_value="/usr/bin/npx"):
            self.assertEqual(connectors.argv(" ".join(item["parts"])), ["/usr/bin/npx", "-y", "@ann/mcp-notes@1.2.0"])


if __name__ == "__main__":
    unittest.main()
