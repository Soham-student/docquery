# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=2.4,<3", "httpx>=0.28"]
# ///
"""Starts the MCP server against a stand-in DocQuery and calls it the way an AI app would."""

import asyncio
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

REPLIES = {
    "/api/collections": [{"id": "c1", "name": "Manuals"}],
    "/api/collections/c1/documents": [
        {"filename": "kettle.pdf", "status": "ready"},
        {"filename": "broken.pdf", "status": "failed"},
    ],
    "/api/collections/c1/search?q=warranty+%26+repairs": [
        {
            "filename": "kettle.pdf",
            "page": 2,
            "text": "Two years.",
            "document_id": "d",
            "number": 1,
        }
    ],
}


class StandIn(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps(
            REPLIES.get(self.path.replace("%20", "+"), {"detail": self.path})
        ).encode()
        self.send_response(200 if self.path.replace("%20", "+") in REPLIES else 404)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


async def main() -> None:
    web = HTTPServer(("127.0.0.1", 0), StandIn)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    server = StdioServerParameters(
        command="uv",
        args=["run", "--script", str(Path(__file__).with_name("server.py"))],
        env={**os.environ, "DOCQUERY_URL": f"http://127.0.0.1:{web.server_port}"},
    )
    async with stdio_client(server) as streams, ClientSession(*streams) as session:
        await session.initialize()
        tools = {tool.name for tool in (await session.list_tools()).tools}
        assert tools == {"list_collections", "search_files"}, tools

        listed = str(await session.call_tool("list_collections", {}))
        assert "kettle.pdf" in listed and "broken.pdf" not in listed, listed

        arguments = {"collection_id": "c1", "question": "warranty & repairs"}
        found = str(await session.call_tool("search_files", arguments))
        assert "Two years." in found and "document_id" not in found, found

        arguments["collection_id"] = "../../documents"
        refused = str(await session.call_tool("search_files", arguments))
        assert "Unknown collection_id" in refused, refused
    print("MCP server ok")


asyncio.run(main())
