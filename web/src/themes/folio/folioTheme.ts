import { defineTheme } from "@astryxdesign/core/theme";

/**
 * folio light theme, after the Olive Young design system
 * (https://oh-my-design.kr/ko/design-systems/oliveyoung): a white canvas, a black-to-grey
 * text hierarchy, 1px grey lines, no shadows, square cards and 4px controls.
 * Olive green #82dc28 is the brand fill (marks, bars, dots); it is too light for text on
 * white (1.7:1), so green text uses the deep olive #3f7d0c (5.1:1). Type is Pretendard
 * (the storefront's Montserrat read wide and faint next to Hangul).
 * Light only: every value is a single string, because the app always renders <Theme mode="light">.
 *
 * Build after every edit and after every Astryx upgrade: `pnpm theme`.
 * The app imports the built files in ./built, never this source.
 */
const FONT_BODY =
  'var(--font-pretendard), "Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont, system-ui, "Apple SD Gothic Neo", "Noto Sans KR", sans-serif';
const FONT_CODE = 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace';

const INK = "#131518";
const BODY = "#666666";
// Muted text: the storefront muted grey is #888888 (3.5:1 on white, below AA 4.5:1),
// so the nearest grey that passes is used.
const MUTED = "#767676";
const LINE = "#ebebeb";
const LINE_STRONG = "#dddddd";
const CURRENT = "#2f3030";
const OLIVE = "#82dc28";
const OLIVE_TEXT = "#3f7d0c";
const RED = "#e02020";
const AMBER = "#b45f00";
const BLUE = "#2563d9";
const VIOLET = "#7a3fd1";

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

    // Corners: square cards and panels (0px), 4px buttons, 2px inside.
    "--radius-inner": "2px",
    "--radius-element": "4px",
    "--radius-container": "0px",
    "--radius-page": "0px",

    // Surfaces: white canvas, one light grey for raised and hover rows.
    "--color-background-body": "#ffffff",
    "--color-background-surface": "#ffffff",
    "--color-background-card": "#ffffff",
    "--color-background-popover": "#ffffff",
    "--color-background-muted": "#f6f6f6",
    "--color-background-inverted": CURRENT,
    "--color-overlay": "#00000080",
    "--color-overlay-hover": "#0000000a",
    "--color-overlay-pressed": "#00000014",
    "--color-neutral": "#0000000f",

    // Lines: 1px #ebebeb, #dddddd for outline controls.
    "--color-border": LINE,
    "--color-border-emphasized": LINE_STRONG,

    // Text and icons: ink, body grey, muted grey.
    "--color-text-primary": INK,
    "--color-text-secondary": BODY,
    "--color-text-disabled": MUTED,
    "--color-icon-primary": INK,
    "--color-icon-secondary": BODY,
    "--color-icon-disabled": MUTED,

    // Main action: the near-black "current" fill with white text.
    "--color-accent": CURRENT,
    "--color-accent-muted": "#82dc2833",
    "--color-on-accent": "#ffffff",
    "--color-text-accent": OLIVE_TEXT,
    "--color-icon-accent": OLIVE_TEXT,

    // Olive: success.
    "--color-success": OLIVE,
    "--color-success-muted": "#82dc2833",
    "--color-on-success": INK,
    "--color-on-success-muted": OLIVE_TEXT,
    "--color-text-success": OLIVE_TEXT,
    "--color-border-success": OLIVE,
    "--color-icon-success": OLIVE_TEXT,

    // Red: danger and errors (the storefront's hover red).
    "--color-error": RED,
    "--color-error-muted": "#e020201a",
    "--color-on-error": "#ffffff",
    "--color-on-error-muted": RED,
    "--color-text-error": RED,
    "--color-border-error": RED,
    "--color-icon-error": RED,

    // Amber: warnings.
    "--color-warning": AMBER,
    "--color-warning-muted": "#b45f001a",
    "--color-on-warning": "#ffffff",
    "--color-on-warning-muted": AMBER,
    "--color-text-warning": AMBER,
    "--color-border-warning": AMBER,
    "--color-icon-warning": AMBER,

    // Blue: information.
    "--color-info": BLUE,
    "--color-info-muted": "#2563d91a",
    "--color-on-info": "#ffffff",
    "--color-on-info-muted": BLUE,
    "--color-text-info": BLUE,
    "--color-border-info": BLUE,
    "--color-icon-info": BLUE,

    // Violet: the 공부 (study) domain. Overrides Astryx's purple hue so badges agree.
    "--color-text-purple": VIOLET,
    "--color-background-purple": "#7a3fd11a",
    "--color-border-purple": VIOLET,

    // Misc. No shadows on controls; popovers get the one soft shadow.
    "--color-skeleton": "#f2f2f2",
    "--color-track": LINE,
    "--color-shadow": "rgba(0, 0, 0, 0.1)",

    // Focus: a 2px near-black ring.
    "--focus-outline-width": "2px",
    "--focus-outline-color": CURRENT,
    "--focus-outline-offset": "2px",
  },
  components: {
    // White page, white side menu, 1px lines between.
    "app-shell": {
      "variant:section": { backgroundColor: "var(--color-background-body)" },
    },
    "app-shell-sidenav": {
      "variant:section": { backgroundColor: "var(--color-background-surface)" },
    },
    "app-shell-header": {
      "variant:section": { backgroundColor: "var(--color-background-surface)" },
    },
    // Buttons: flat, 4px. The secondary one is the storefront's outline control:
    // transparent with a 1px #dddddd line and bold text.
    button: {
      base: { boxShadow: "none", fontWeight: "700" },
      "variant:secondary": {
        backgroundColor: "transparent",
        borderWidth: "1px",
        borderStyle: "solid",
        borderColor: LINE_STRONG,
      },
    },
    // Text fields: the storefront search field's 5px corner.
    "text-input": {
      base: { borderRadius: "5px" },
    },
    // Segmented control: flat. The chosen item is the storefront's "current" fill
    // (#2f3030, white text), like the chosen carousel number; no shadow.
    "segmented-control-item": {
      base: { boxShadow: "none" },
      selected: { boxShadow: "none", backgroundColor: CURRENT, color: "#ffffff" },
    },
    // Cards: square, flat, 1px line.
    card: {
      base: { borderRadius: "0px", boxShadow: "none" },
    },
    // Chosen menu item: light grey with an olive mark on the left.
    "side-nav-item": {
      selected: {
        backgroundColor: "var(--color-background-muted)",
        boxShadow: `inset 3px 0 0 ${OLIVE}`,
      },
    },
  },
});
