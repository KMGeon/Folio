/** Where each program keeps its plugins: its own setting, else its usual folder. */
const HOME = {
  "claude-code": '"${CLAUDE_CONFIG_DIR:-$HOME/.claude}"',
  codex: '"${CODEX_HOME:-$HOME/.codex}"',
} as const;

/**
 * The `folio-memory` command that came with a plugin, called by its whole path. The plugin puts no
 * command on a terminal's PATH, and old versions stay on disk, so the newest is taken.
 */
export function pluginCli(program: keyof typeof HOME): string {
  return `python3 "$(ls -d ${HOME[program]}/plugins/cache/folio-memory/folio-memory/*/bin/folio-memory | sort -V | tail -1)"`;
}
