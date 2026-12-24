/** Where this browser keeps its choice of screen. Apart from theme-mode.ts because the root layout runs on the server. */
export const THEME_KEY = "folio-theme";

/** Runs in <head> before the first paint, so a browser that chose light never flashes dark. */
export const THEME_SCRIPT = `try{if(localStorage.getItem("${THEME_KEY}")==="light")document.documentElement.dataset.theme="light"}catch{}`;
