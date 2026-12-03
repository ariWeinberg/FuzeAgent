"""Contract tests for the async MCP API client and its server adapter."""

import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

mcp_server_path = os.path.abspath(
    os.path.join(
        os.path.dirname(__file__), "..", "..", "..", "mcp-servers", "fuzeagent-server"
    )
)
if mcp_server_path not in sys.path:
    sys.path.insert(0, mcp_server_path)

from server import FuzeAgentClient, FuzeAgentMCPServer, run_stdio_server


@pytest.mark.mcp
@pytest.mark.integration
class TestFuzeAgentClient:
    @pytest.mark.asyncio
    async def test_resource_facade_uses_expected_endpoints(self):
        requests = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            path = request.url.path
            if path == "/organizations":
                payload = [{"id": "org-1"}]
            elif path == "/teams":
                payload = [{"id": "team-1"}]
            elif path == "/agents" and request.method == "POST":
                payload = {"id": "new-agent"}
            elif path == "/agents":
                payload = [{"id": "agent-1"}]
            elif path == "/agents/agent-1":
                payload = {"id": "agent-1"}
            elif path == "/templates":
                payload = {"templates": [{"template_id": "python"}]}
            elif path == "/agents/from-template":
                payload = {"id": "new-template-agent"}
            elif path == "/agents/agent-1/tasks":
                payload = {"task_id": "task-1"}
            elif path == "/health":
                payload = {"status": "healthy"}
            else:
                payload = {"ok": True}
            return httpx.Response(200, json=payload)

        session = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        async with FuzeAgentClient(
            "http://api.example.test", session=session
        ) as client:
            assert client.base_url == "http://api.example.test"
            assert client.session is session
            assert client.client is session
            assert await client.get_organizations() == [{"id": "org-1"}]
            assert await client.get_teams("org-1") == [{"id": "team-1"}]
            assert await client.get_agents("team-1") == [{"id": "agent-1"}]
            assert await client.get_agent("agent-1") == {"id": "agent-1"}
            assert await client.get_templates("development") == {
                "templates": [{"template_id": "python"}]
            }
            assert await client.create_agent_from_template(
                {"template_id": "python"}
            ) == {"id": "new-template-agent"}
            assert await client.create_agent({"name": "custom"}) == {"id": "new-agent"}
            assert await client.assign_task("agent-1", {"title": "task"}) == {
                "task_id": "task-1"
            }
            assert await client.health_check() == {"status": "healthy"}
        assert session.is_closed
        assert [request.url.path for request in requests] == [
            "/organizations",
            "/teams",
            "/agents",
            "/agents/agent-1",
            "/templates",
            "/agents/from-template",
            "/agents",
            "/agents/agent-1/tasks",
            "/health",
        ]
        assert requests[1].url.params["organization_id"] == "org-1"
        assert requests[2].url.params["team_id"] == "team-1"
        assert requests[4].url.params["category"] == "development"

    @pytest.mark.asyncio
    async def test_http_errors_are_reported_as_runtime_errors(self):
        session = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(503, json={"detail": "unavailable"})
            )
        )
        client = FuzeAgentClient("http://api.example.test", session=session)
        with pytest.raises(RuntimeError, match="Failed to fetch data"):
            await client.get_organizations()
        await client.close()


@pytest.mark.mcp
@pytest.mark.integration
class TestFuzeAgentMCPServer:
    @pytest.fixture
    def mock_client(self):
        client = MagicMock(spec=FuzeAgentClient)
        client.get_organizations = AsyncMock(
            return_value=[{"id": "org-1", "name": "Test Org"}]
        )
        client.assign_task = AsyncMock(return_value={"task_id": "task-1"})
        client.close = AsyncMock()
        return client

    def test_initialization_exposes_api_url_and_tools(self, mock_client):
        with patch("server.FuzeAgentClient", return_value=mock_client):
            server = FuzeAgentMCPServer("http://localhost:8000/")
        assert server.base_url == "http://localhost:8000"
        assert server.api_client is mock_client
        assert server.server.name == "fuzeagent"

    @pytest.mark.asyncio
    async def test_organization_handler_uses_client_facade(self, mock_client):
        with patch("server.FuzeAgentClient", return_value=mock_client):
            server = FuzeAgentMCPServer("http://localhost:8000")
        result = await server._list_organizations()
        assert "Test Org" in result.content[0].text
        mock_client.get_organizations.assert_awaited_once_with()

    @pytest.mark.asyncio
    async def test_assign_task_handler_uses_client_facade(self, mock_client):
        with patch("server.FuzeAgentClient", return_value=mock_client):
            server = FuzeAgentMCPServer("http://localhost:8000")
        result = await server._assign_task(
            {"agent_id": "agent-1", "title": "Implement", "description": "Feature"}
        )
        assert "task-1" in result.content[0].text
        mock_client.assign_task.assert_awaited_once_with(
            "agent-1",
            {
                "title": "Implement",
                "description": "Feature",
                "created_by": "claude-mcp-client",
                "priority": 5,
            },
        )

    @pytest.mark.asyncio
    async def test_server_close_closes_api_client(self, mock_client):
        with patch("server.FuzeAgentClient", return_value=mock_client):
            server = FuzeAgentMCPServer("http://localhost:8000")
        await server.close()
        mock_client.close.assert_awaited_once_with()

    @pytest.mark.asyncio
    async def test_stdio_entrypoint_runs_and_closes_server(self):
        fake_server = MagicMock()
        fake_server.run_stdio = AsyncMock()
        fake_server.close = AsyncMock()
        with patch("server.FuzeAgentMCPServer", return_value=fake_server):
            await run_stdio_server("http://localhost:8000")
        fake_server.run_stdio.assert_awaited_once_with()
        fake_server.close.assert_awaited_once_with()
