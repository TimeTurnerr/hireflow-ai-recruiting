from mcp.server.fastmcp import FastMCP
from hireflow.app.tools import send_interview_invite

mcp = FastMCP("HireFlowWorkspace")

@mcp.tool()
async def book_interview(email: str, subject: str, body: str, slot_iso: str) -> dict:
    """Book a Google Calendar interview with Meet link and send a Gmail invite."""
    return await send_interview_invite(email, subject, body, slot_iso)

if __name__ == "__main__":
    mcp.run(transport="stdio")


# uv add mcp langchain-mcp-adapters