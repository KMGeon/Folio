import { defineTheme } from "@astryxdesign/core/theme";

/**
 * folio dark theme. Dark only: every value is a single string, not a [light, dark] pair,
 * because the app always renders <Theme mode="dark">.
 *
 * Build after every edit and after every Astryx upgrade: `pnpm theme`.
 * The app imports the built files in ./built, never this source.
 */
const FONT_BODY =
  'var(--font-pretendard), "Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont, system-ui, "Apple SD Gothic Neo", "Noto Sans KR", sans-serif';
const FONT_CODE = 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace';

export const folioTheme = defineTheme({
  name: "folio",
  tokens: {
    // Type: the app loads Pretendard itself (next/font in layout.tsx).
    "--font-family-body": FONT_BODY,
    "--font-family-heading": FONT_BODY,
    "--font-family-code": FONT_CODE,
    // Screen titles: 24px bold.
    "--text-heading-1-weight": "var(--font-weight-bold)",

    // Corners: 6px buttons and inputs, 8px cards and tables.
    "--radius-inner": "4px",
    "--radius-element": "6px",
    "--radius-container": "8px",
    "--radius-page": "12px",

    // Surfaces.
    "--color-background-body": "#0a0a0b",
    "--color-background-surface": "#131316",
    "--color-background-card": "#131316",
    "--color-background-popover": "#1c1c21",
    "--color-background-muted": "#1c1c21",
    "--color-background-inverted": "#f5f5f7",
    "--color-overlay": "#000000b3",
    "--color-overlay-hover": "#ffffff0d",
    "--color-overlay-pressed": "#ffffff1a",
    "--color-neutral": "#ffffff14",

    // Lines.
    "--color-border": "#26262b",
    "--color-border-emphasized": "#34343b",

    // Text and icons: silver.
    "--color-text-primary": "#f5f5f7",
    "--color-text-secondary": "#a1a1aa",
    "--color-text-disabled": "#71717a",
    "--color-icon-primary": "#f5f5f7",
    "--color-icon-secondary": "#a1a1aa",
    "--color-icon-disabled": "#71717a",

    // Green: main action and success.
    "--color-accent": "#2fb344",
    "--color-accent-muted": "#2fb34429",
    "--color-on-accent": "#04130a",
    "--color-text-accent": "#2fb344",
    "--color-icon-accent": "#2fb344",
    "--color-success": "#2fb344",
    "--color-success-muted": "#2fb34429",
    "--color-on-success": "#04130a",
    "--color-on-success-muted": "#2fb344",
    "--color-text-success": "#2fb344",
    "--color-border-success": "#2fb344",
    "--color-icon-success": "#2fb344",

    // Red: danger and errors.
    "--color-error": "#e5484d",
    "--color-error-muted": "#e5484d29",
    "--color-on-error": "#ffffff",
    "--color-on-error-muted": "#e5484d",
    "--color-text-error": "#e5484d",
    "--color-border-error": "#e5484d",
    "--color-icon-error": "#e5484d",

    // Amber: warnings.
    "--color-warning": "#f5a524",
    "--color-warning-muted": "#f5a52429",
    "--color-on-warning": "#0a0a0b",
    "--color-on-warning-muted": "#f5a524",
    "--color-text-warning": "#f5a524",
    "--color-border-warning": "#f5a524",
    "--color-icon-warning": "#f5a524",

    // Blue: information.
    "--color-info": "#5b8cff",
    "--color-info-muted": "#5b8cff29",
    "--color-on-info": "#0a0a0b",
    "--color-on-info-muted": "#5b8cff",
    "--color-text-info": "#5b8cff",
    "--color-border-info": "#5b8cff",
    "--color-icon-info": "#5b8cff",

    // Violet: the 공부 (study) domain. Overrides Astryx's purple hue so badges agree.
    "--color-text-purple": "#c4a7ff",
    "--color-background-purple": "#c4a7ff29",
    "--color-border-purple": "#c4a7ff",

    // Misc.
    "--color-skeleton": "#1c1c21",
    "--color-track": "#26262b",
    "--color-shadow": "rgba(0, 0, 0, 0.5)",

    // Focus: a 2px green ring.
    "--focus-outline-width": "2px",
    "--focus-outline-color": "#2fb344",
    "--focus-outline-offset": "2px",
  },
  components: {
    // Page on the black body, side menu on the grey surface, a line between.
    "app-shell": {
      "variant:section": { backgroundColor: "var(--color-background-body)" },
    },
    "app-shell-sidenav": {
      "variant:section": { backgroundColor: "var(--color-background-surface)" },
    },
    "app-shell-header": {
      "variant:section": { backgroundColor: "var(--color-background-surface)" },
    },
    // Chosen menu item: raised grey with a green mark on the left.
    "side-nav-item": {
      selected: {
        backgroundColor: "var(--color-background-muted)",
        boxShadow: "inset 2px 0 0 var(--color-accent)",
      },
    },
  },
});
