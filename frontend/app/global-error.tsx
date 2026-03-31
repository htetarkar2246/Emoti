"use client";

type Props = {
  error: Error & { digest?: string };
  reset: () => void;
};

export default function GlobalError({ error, reset }: Props) {
  return (
    <html lang="en">
      <body
        style={{
          margin: 0,
          minHeight: "100vh",
          display: "grid",
          placeItems: "center",
          background: "linear-gradient(145deg, #0b1323, #16283e)",
          color: "#e7f2ff",
          fontFamily: "-apple-system, BlinkMacSystemFont, \"Inter\", sans-serif",
        }}
      >
        <main
          style={{
            width: "min(560px, calc(100% - 2rem))",
            borderRadius: 14,
            border: "1px solid rgba(126, 195, 232, 0.35)",
            background: "rgba(12, 31, 49, 0.72)",
            padding: "1rem 1.1rem",
          }}
        >
          <h2 style={{ margin: 0 }}>Something went wrong</h2>
          <p style={{ color: "#b5cde1", marginTop: 8 }}>
            A runtime error occurred while rendering this page.
          </p>
          <pre
            style={{
              whiteSpace: "pre-wrap",
              wordBreak: "break-word",
              border: "1px solid rgba(126, 195, 232, 0.25)",
              borderRadius: 8,
              background: "rgba(6, 18, 31, 0.6)",
              padding: "0.6rem 0.7rem",
              color: "#d7e8f8",
              margin: "0.5rem 0 0.8rem",
            }}
          >
            {error.message}
          </pre>
          <button
            type="button"
            onClick={reset}
            style={{
              border: "1px solid rgba(126, 195, 232, 0.45)",
              borderRadius: 999,
              padding: "0.42rem 0.8rem",
              background: "rgba(10, 24, 39, 0.8)",
              color: "#e7f2ff",
              cursor: "pointer",
              fontWeight: 700,
            }}
          >
            Try again
          </button>
        </main>
      </body>
    </html>
  );
}
