import type { Messages } from "next-intl";

/**
 * Message namespaces that components in the browser use. Only these travel with each page;
 * the rest stay on the server. tests/i18n.test.ts fails if a client component needs another.
 */
export const CLIENT_NAMESPACES = [
  "Header",
  "Home",
  "Search",
  "Country",
  "Offers",
  "MyServices",
  "Errors",
] as const satisfies readonly (keyof Messages)[];

export function clientMessages(messages: Messages): Partial<Messages> {
  return Object.fromEntries(CLIENT_NAMESPACES.map((name) => [name, messages[name]]));
}
