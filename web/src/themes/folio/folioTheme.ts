import { defineTheme } from "@astryxdesign/core/theme";

/**
 * folio theme, dark first with a light twin (docs/design-system.md): a black canvas, charcoal
 * cards with 1px lines and soft corners, and olive green as the one brand colour. Olive #82dc28 reads
 * well on black; on white it is a fill only (1.7:1), so light green text is the deep olive #356b08.
 * Type is Pretendard. A pair is [light, dark]: `data-theme` on <html> picks one (src/lib/theme-mode.ts).
 *
 * Build after every edit and after every Astryx upgrade: `pnpm theme`.
 * The app imports the built files in ./built, never this source.
 */
const FONT_BODY =
  'var(--font-pretendard), "Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont, system-ui, "Apple SD Gothic Neo", "Noto Sans KR", sans-serif';
const FONT_CODE = 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace';

type Pair = [light: string, dark: string];

const INK = "#131518";
const OLIVE = "#82dc28";
const CANVAS: Pair = ["#ffffff", "#000000"];
const CARD: Pair = ["#ffffff", "#101112"];
const RAISED: Pair = ["#f6f6f6", "#1b1d1e"];
const TEXT: Pair = [INK, "#f3f5f4"];
const BODY: Pair = ["#666666", "#a3a9a7"];
// The quietest text still passes 4.5:1 on its card and on the raised row.
const MUTED: Pair = ["#707070", "#8b918f"];
const LINE: Pair = ["#e6e6e6", "#242728"];
const LINE_STRONG: Pair = ["#d6d6d6", "#383c3d"];
const ACTION: Pair = ["#2f3030", OLIVE];
const ON_ACTION: Pair = ["#ffffff", INK];
const OLIVE_TEXT: Pair = ["#356b08", "#9be651"];
const OLIVE_SOFT: Pair = ["#82dc2833", "#82dc2829"];
const RED: Pair = ["#d01c1c", "#ff8080"];
const AMBER: Pair = ["#a85800", "#f0a94a"];
const BLUE: Pair = ["#2563d9", "#7db0ff"];
const VIOLET: Pair = ["#7a3fd1", "#bfa2fa"];
/** Text on a solid status fill: white on the deep light ones, ink on the pale dark ones. */
const ON_STATUS: Pair = ["#ffffff", INK];

export const folioTheme = defineTheme({
  name: "folio",
  tokens: {
    // Type: Pretendard for everything (next/font in layout.tsx): Hangul and Latin in one
    // clear, even weight. One step smaller than Astryx's defaults: 13px body, 20px titles.
    "--font-family-body": FONT_BODY,
    "--font-family-heading": FONT_BODY,
    "--font-family-code": FONT_CODE,
    "--text-body-size": "13px",
    "--text-body-leading": "1.3846",
    "--text-label-size": "13px",
    "--text-label-leading": "1.3846",
    "--text-code-size": "12px",
    "--text-code-leading": "1.5",
    "--text-supporting-size": "11px",
    "--text-supporting-leading": "1.4545",
    "--text-large-size": "15px",
    "--text-large-leading": "1.4667",
    "--text-heading-1-size": "20px",
    "--text-heading-1-leading": "1.4",
    "--text-heading-2-size": "17px",
    "--text-heading-2-leading": "1.4118",
    "--text-heading-3-size": "15px",
    "--text-heading-3-leading": "1.4667",
    "--text-heading-4-size": "13px",
    "--text-heading-4-leading": "1.3846",
    "--text-heading-1-weight": "var(--font-weight-bold)",
    "--text-heading-2-weight": "var(--font-weight-bold)",
    "--text-heading-3-weight": "var(--font-weight-bold)",

    // Corners: 10px cards and panels, 6px controls, 4px inside.
    "--radius-inner": "4px",
    "--radius-element": "6px",
    "--radius-container": "10px",
    "--radius-page": "12px",

    // Surfaces: canvas, cards on it, one step up for raised and hover rows.
    "--color-background-body": CANVAS,
    "--color-background-surface": CARD,
    "--color-background-card": CARD,
    "--color-background-popover": ["#ffffff", "#17191a"],
    "--color-background-muted": RAISED,
    "--color-background-inverted": ACTION,
    "--color-overlay": ["#00000080", "#000000a6"],
    "--color-overlay-hover": ["#0000000a", "#ffffff14"],
    "--color-overlay-pressed": ["#00000014", "#ffffff1f"],
    "--color-neutral": ["#0000000f", "#ffffff17"],

    // Lines: 1px, a stronger one for outline controls.
    "--color-border": LINE,
    "--color-border-emphasized": LINE_STRONG,

    // Text and icons: ink, body grey, muted grey.
    "--color-text-primary": TEXT,
    "--color-text-secondary": BODY,
    "--color-text-disabled": MUTED,
    "--color-icon-primary": TEXT,
    "--color-icon-secondary": BODY,
    "--color-icon-disabled": MUTED,

    // Current choice (focus, switches, chosen pill): near-black on light, olive on dark.
    "--color-accent": ACTION,
    "--color-accent-muted": OLIVE_SOFT,
    "--color-on-accent": ON_ACTION,
    "--color-text-accent": OLIVE_TEXT,
    "--color-icon-accent": OLIVE_TEXT,

    // Olive: success.
    "--color-success": OLIVE,
    "--color-success-muted": OLIVE_SOFT,
    "--color-on-success": INK,
    "--color-on-success-muted": OLIVE_TEXT,
    "--color-text-success": OLIVE_TEXT,
    "--color-border-success": OLIVE,
    "--color-icon-success": OLIVE_TEXT,

    // Red: danger and errors .
    "--color-error": RED,
    "--color-error-muted": ["#d01c1c14", "#ff808024"],
    "--color-on-error": ON_STATUS,
    "--color-on-error-muted": RED,
    "--color-text-error": RED,
    "--color-border-error": RED,
    "--color-icon-error": RED,

    // Amber: warnings.
    "--color-warning": AMBER,
    "--color-warning-muted": ["#a858001a", "#f0a94a24"],
    "--color-on-warning": ON_STATUS,
    "--color-on-warning-muted": AMBER,
    "--color-text-warning": AMBER,
    "--color-border-warning": AMBER,
    "--color-icon-warning": AMBER,

    // Blue: information.
    "--color-info": BLUE,
    "--color-info-muted": ["#2563d91a", "#7db0ff24"],
    "--color-on-info": ON_STATUS,
    "--color-on-info-muted": BLUE,
    "--color-text-info": BLUE,
    "--color-border-info": BLUE,
    "--color-icon-info": BLUE,

    // Violet: the 공부 (study) domain. Overrides Astryx's purple hue so badges agree.
    "--color-text-purple": VIOLET,
    "--color-background-purple": ["#7a3fd11a", "#bfa2fa24"],
    "--color-border-purple": VIOLET,

    // Misc. No shadows on controls; popovers get the one soft shadow.
    "--color-skeleton": ["#f2f2f2", "#1f2223"],
    "--color-track": LINE,
    "--color-shadow": ["rgba(0, 0, 0, 0.1)", "rgba(0, 0, 0, 0.6)"],

    // Focus: a 2px ring.
    "--focus-outline-width": "2px",
    "--focus-outline-color": ACTION,
    "--focus-outline-offset": "2px",
  },
  components: {
    // Canvas behind everything, 1px lines between the parts of the frame.
    "app-shell": {
      "variant:section": { backgroundColor: "var(--color-background-body)" },
    },
    "app-shell-sidenav": {
      "variant:section": { backgroundColor: "var(--color-background-surface)" },
    },
    "app-shell-header": {
      "variant:section": { backgroundColor: "var(--color-background-surface)" },
    },
    // Buttons: flat. The main one is olive with ink text in both modes; the secondary one is an outline.
    button: {
      base: { boxShadow: "none", fontWeight: "600" },
      "variant:primary": { backgroundColor: OLIVE, color: INK },
      "variant:secondary": {
        backgroundColor: "transparent",
        borderWidth: "1px",
        borderStyle: "solid",
        borderColor: "var(--color-border-emphasized)",
      },
    },
    // Segmented control: the chosen item is olive text on a soft olive fill.
    "segmented-control-item": {
      base: { boxShadow: "none" },
      selected: {
        boxShadow: "none",
        backgroundColor: "var(--color-accent-muted)",
        color: "var(--color-text-accent)",
      },
    },
    card: {
      base: { boxShadow: "none" },
    },
    "side-nav-item": {
      selected: { backgroundColor: "var(--color-background-muted)" },
    },
  },
});
