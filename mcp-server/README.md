# Rattle Index MCP server

Lets an AI assistant search [Rattle Index](https://safdafang.github.io/rattle-index/), the catalog of
Rattle and AnTT projects, and see which of them the compiler has actually proved. It runs on your
computer, only reads the published index, and needs no account or key.

## Install

It needs [uv](https://docs.astral.sh/uv/) and git.

Claude Code:

```sh
claude mcp add rattle-index -- uvx --from "git+https://github.com/safdafang/rattle-index#subdirectory=mcp-server" rattle-index-mcp
```

Other clients that take a JSON configuration:

```json
{
  "mcpServers": {
    "rattle-index": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/safdafang/rattle-index#subdirectory=mcp-server", "rattle-index-mcp"]
    }
  }
}
```

## Tools

| Tool | What it does |
| --- | --- |
| `search_projects` | Finds projects by words, category, kind, ecosystem, license and proof-check result |
| `get_project` | One project: what was proved, its axioms, the snippet to depend on it, its dependencies |
| `get_check_history` | How a project's proof check changed over time, with commits and Rattle versions |
| `list_categories` | The categories and how many projects each has |

The index is downloaded on first use and refreshed hourly. Set `RATTLE_INDEX_URL` to read another copy: the
address or folder that holds `index.json` and `checks.json`, for example a local `_site`.
