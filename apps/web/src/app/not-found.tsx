import Link from "next/link";

// Shown only for URLs outside /en and /he that the proxy didn't redirect
// (for example a missing file). Localized 404s live in app/[locale]/not-found.tsx.
export default function GlobalNotFound() {
  return (
    <html lang="en" dir="ltr">
      <body style={{ background: "#0b0b0f", color: "#f2efe9", fontFamily: "system-ui" }}>
        <main style={{ display: "grid", placeContent: "center", minHeight: "100dvh" }}>
          <h1>Not found</h1>
          <Link href="/" style={{ color: "#e9c46a" }}>
            WhereToWatch
          </Link>
        </main>
      </body>
    </html>
  );
}
