/**
 * The platform's name and logo, in one place: the sidebar, the sign-in page, page titles and the
 * browser tab icon all read this file, so renaming the platform is a single edit.
 *
 * The mark is a shop awning over a speech bubble: a shop that answers its customers. It is drawn on
 * a 24 × 24 tile in `color`, which is the --workspace-mark token of globals.css.
 */
export const brand = {
  name: "Dukenly",
  color: "#d9773a",
  mark: [
    "M6.4 4.5h11.2L20 9.9a2.67 2.67 0 0 1-5.33 0 2.67 2.67 0 0 1-5.34 0A2.67 2.67 0 0 1 4 9.9Z",
    "M6 14h12v3a1.8 1.8 0 0 1-1.8 1.8h-4.6L8.4 21.4v-2.6h-.6A1.8 1.8 0 0 1 6 17Z",
  ],
} as const;

/** The logo as a standalone SVG file, for the browser tab icon. */
export function brandIconSvg(): string {
  const paths = brand.mark.map((path) => `<path d="${path}"/>`).join("");
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect width="24" height="24" rx="6" fill="${brand.color}"/><g fill="#fff">${paths}</g></svg>`;
}
