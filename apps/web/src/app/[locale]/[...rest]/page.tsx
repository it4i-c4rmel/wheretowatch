import { notFound } from "next/navigation";

// Unknown paths under /en or /he render the localized not-found page.
export default function CatchAll() {
  notFound();
}
