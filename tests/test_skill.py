"""The skill nodus and the Claude Code plugin around it: the rules of the Agent Skills format, the plugin and
marketplace files, and the links between the topics. The guide on the nodes and the MCP resources serve the same files."""
from __future__ import annotations

import json
import re
import struct
import unittest

from _helpers import REPO

SKILL = REPO / "skills" / "nodus"


def frontmatter(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return m.group(1) if m else ""


class Skill(unittest.TestCase):
    def test_name_and_description(self):
        """Agent Skills: the name matches the folder; the description has at most 1024 characters and no tags."""
        head = frontmatter(SKILL / "SKILL.md")
        self.assertRegex(head, r"(?m)^name: nodus$")
        self.assertEqual(SKILL.name, "nodus")
        desc = re.search(r"(?m)^description: (.+)$", head).group(1)
        self.assertTrue(0 < len(desc) <= 1024, len(desc))
        self.assertNotRegex(desc, r"[<>]")

    def test_topic_links(self):
        """Every topic the skill points to is there, and every topic is reachable from SKILL.md."""
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        linked = set(re.findall(r"\(([a-z-]+\.md)\)", text)) | set(re.findall(r"`([a-z-]+\.md)`", text))
        topics = {p.name for p in SKILL.glob("*.md")} - {"SKILL.md"}
        self.assertFalse(linked - topics, "links to missing topics")
        self.assertFalse(topics - linked, "topics that SKILL.md never names")


class Plugin(unittest.TestCase):
    def setUp(self):
        self.plugin = json.loads((SKILL / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))

    def test_plugin(self):
        self.assertEqual(self.plugin["name"], "nodus")
        self.assertEqual(self.plugin["mcpServers"], {"nodus": {"command": "nodusctl", "args": ["mcp"]}})
        self.assertFalse((SKILL / ".mcp.json").exists(), "declare the MCP server in one place only")

    def test_marketplace_points_to_the_skill(self):
        entries = {p["name"]: p for p in self.market["plugins"]}
        self.assertEqual(set(entries), {self.plugin["name"]})
        source = entries["nodus"]["source"]
        self.assertTrue(source.startswith("./") and ".." not in source, source)
        self.assertEqual((REPO / source).resolve(), SKILL.resolve())
        self.assertNotIn("version", entries["nodus"], "the version lives in plugin.json")

    def test_icon(self):
        """The directory wants a square PNG of 512 to 2048 pixels."""
        data = (SKILL / ".claude-plugin" / "icon.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual(width, height)
        self.assertTrue(512 <= width <= 2048)


if __name__ == "__main__":
    unittest.main()
