// A small MCP client for the page's own endpoint. It needs only tools/call: the endpoint is
// stateless and answers in JSON, so there is no session to open and no event stream to read.
const ENDPOINT = '/mcp/studio';
const PROTOCOL = '2025-06-18';
let nextId = 1;

/** Call a tool of the page's endpoint and return its result object. Throws with a readable message. */
export async function call(name, args = {}) {
  let reply;
  try {
    const response = await fetch(ENDPOINT, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', Accept: 'application/json, text/event-stream', 'MCP-Protocol-Version': PROTOCOL},
      body: JSON.stringify({jsonrpc: '2.0', id: nextId++, method: 'tools/call', params: {name, arguments: args}}),
    });
    reply = await response.json().catch(() => ({}));
    if (!response.ok && !reply.error) throw new Error(`The studio answered ${response.status}`);
  } catch (error) {
    throw new Error(error instanceof TypeError ? 'Cannot reach the studio. Is main.py running?' : error.message);
  }
  if (reply.error) throw new Error(reply.error.message);
  const {result} = reply;
  if (result.isError) {
    const text = result.content.map(part => part.text).join(' ');
    throw new Error(text.replace(/^Error executing tool \w+: /, ''));
  }
  return result.structuredContent;
}
