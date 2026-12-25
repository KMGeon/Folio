import { ClaudeMark, GeminiMark, McpMark, OpenAiMark } from "@/components/start/brand-marks";

/** The agents the landing page shows. MCP stands for every other one. */
export const AGENTS = {
  claude: { name: "Claude Code", Mark: ClaudeMark },
  codex: { name: "Codex", Mark: OpenAiMark },
  antigravity: { name: "Antigravity", Mark: GeminiMark },
  mcp: { name: "MCP", Mark: McpMark },
};
export type AgentId = keyof typeof AGENTS;
