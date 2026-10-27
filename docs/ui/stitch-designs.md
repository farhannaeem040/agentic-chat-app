# Stitch designs

Wireframes are made in Google Stitch, connected to Claude Code through MCP. Record the project and screens here so specs can
link to the screen they implement. Style rules are in [design-system.md](design-system.md).

**Stitch project:** Atleos Agentic Chat Assistant, https://stitch.withgoogle.com/projects/4637293657252257097 (id `4637293657252257097`)

**Connection (MCP):** the `stitch` server (`https://stitch.googleapis.com/mcp`) is set up in `.mcp.json` at the project root. That file holds the API key, so it is listed in `.gitignore` and never committed. Each developer creates their own with `claude mcp add stitch --transport http --header "X-Goog-Api-Key: <your key>" https://stitch.googleapis.com/mcp`.

Mobile is out of scope for v1, so there is no mobile screen. The design system board in Stitch (Agentic Precision) mirrors [design-system.md](design-system.md); the markdown file stays the source of truth for tokens.

| Screen | Stitch screen name | Used by spec |
|--------|--------------------|--------------|
| Login (split panel) | Login — Agentic Chat Assistant | 002 |
| New chat (sidebar, Recents, prompt cards, composer) | New Chat — Agentic Chat Assistant | 001 |
| Conversation with thinking panel, tool chips and table | Conversation — Agentic Chat Assistant | 003 |
| Streaming, stopped and error reply states | Conversation States — Agentic Chat Assistant | 001 |
| Admin users list and create-user dialog (Admin only) | Admin: Users & Create User | 002 |
| Invite link dialog (shown once) | Admin: Invite Link | 002 |
| Accept invite and set password | Accept Invite — Agentic Chat Assistant | 002 |

Not designed yet: Edit user dialog (display name, role, daily token budget; FR-ADM-008), disable and enable action, audit trail view.
