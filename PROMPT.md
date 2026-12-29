# The prompt I gave Claude Code

This is the exact prompt from the video. I typed it into Claude Code in a new, empty folder, in two parts.
Claude Code built a working first version in about five minutes. I then polished it with Claude Code into the version in this repo.
If you run the prompt yourself, your version will look a bit different, and that is fine.

Replace `[path to finance.db]` with the path to your Finance MCP server's database.

## Part 1: what I want

> Build me a live dashboard for my expenses. The data is in the SQLite database my Finance MCP server writes to: [path to finance.db]. Show this month's total compared with the same days last month, spending by category, a running total for this month against last month, a year view with every month as a bar, and the latest expenses. When I add an expense through Claude, the dashboard should update by itself, without refreshing.

## Part 2: how to build it

> Use Python with FastAPI, and one HTML page with plain JavaScript. No chart library, draw the charts in SVG. Open the database read-only, so the dashboard can never change my data. Use Server-Sent Events for the live updates. Only listen on 127.0.0.1. Use my channel colours: black background, white text, green #3fcf8e. Write tests.
