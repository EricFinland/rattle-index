import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import fetch_meta  # noqa: E402
import validate  # noqa: E402


class TestFetchMeta(unittest.TestCase):
    def test_latest_tag_prefers_highest_semver(self):
        nodes = [
            {"name": "v2.0.0-rc1", "target": {"oid": "aaa"}},
            {"name": "v1.2.9", "target": {"oid": "bbb"}},
            {"name": "v1.10.0", "target": {"oid": "ccc"}},
            {"name": "v1.9.1", "target": {"oid": "ddd"}},
        ]
        self.assertEqual(fetch_meta.latest_tag(nodes)["name"], "v1.10.0")

    def test_non_version_tags_are_ignored(self):
        nodes = [{"name": "build-3237c1496", "target": {"oid": "aaa"}}, {"name": "proof-binaries", "target": {"oid": "b"}}]
        self.assertIsNone(fetch_meta.latest_tag(nodes))
        self.assertIsNone(fetch_meta.latest_tag([]))

    def test_pre_releases_rank_below_their_release(self):
        nodes = [{"name": n, "target": {"oid": n}} for n in ("v0.1.0-preview.3", "v0.1.0-alpha.1", "build-x")]
        self.assertEqual(fetch_meta.latest_tag(nodes)["name"], "v0.1.0-preview.3")
        nodes.append({"name": "v0.1.0", "target": {"oid": "r"}})
        self.assertEqual(fetch_meta.latest_tag(nodes)["name"], "v0.1.0")

    def test_to_meta_tracks_rename_delete_and_hijack(self):
        node = {
            "id": "R_123",
            "url": "https://github.com/owner/new-name",
            "isArchived": False,
            "stargazerCount": 7,
            "createdAt": "2026-12-18T00:00:00Z",
            "description": "Some repo",
            "licenseInfo": {"spdxId": "NOASSERTION"},
            "defaultBranchRef": {"name": "main", "target": {"committedDate": "2026-12-19T00:00:00Z"}},
            "tags": {"totalCount": 1, "nodes": [{"name": "v0.1.0", "target": {"oid": "abc"}}]},
        }
        m = fetch_meta.to_meta("https://github.com/owner/old-name", node, {"repo_id": "R_123"})
        self.assertTrue(m["exists"])
        self.assertEqual(m["canonical_repo"], "https://github.com/owner/new-name")
        self.assertEqual(m["license"], "other")

        gone = fetch_meta.to_meta("https://github.com/owner/old-name", None, {"repo_id": "R_123"})
        self.assertEqual(gone, {"exists": False, "repo_id": "R_123"})

        hijacked = fetch_meta.to_meta("https://github.com/owner/old-name", node, {"repo_id": "R_OTHER"})
        self.assertFalse(hijacked["exists"])
        self.assertEqual(hijacked["replaced_by"], "R_123")


class TestValidate(unittest.TestCase):
    def test_shingles_detects_six_word_overlap(self):
        a = "Verified Solana sBPF interpreter written in Rattle with specs."
        b = "A verified Solana sBPF interpreter written in Rattle today."
        self.assertTrue(validate.shingles(a) & validate.shingles(b))

    def test_shingles_short_text_is_empty(self):
        self.assertEqual(validate.shingles("only five words right here"), set())
        self.assertEqual(validate.shingles(None), set())


if __name__ == "__main__":
    unittest.main()
