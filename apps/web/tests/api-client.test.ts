import { describe, expect, it } from "vitest";

import { createApiClient } from "@/lib/api/client";

function recordingFetch(body: unknown, status = 200) {
  const requests: Request[] = [];
  const fetchFn = async (input: RequestInfo | URL, init?: RequestInit) => {
    requests.push(new Request(input, init));
    return new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  };
  return { requests, fetch: fetchFn as typeof fetch };
}

describe("api client", () => {
  it("builds typed requests against the configured base URL", async () => {
    const mock = recordingFetch({ detected: "IL", country: "IL", is_supported: true });
    const client = createApiClient({ baseUrl: "http://api.test", fetch: mock.fetch });

    const { data } = await client.GET("/v1/geo", { params: { query: { lang: "he" } } });

    expect(mock.requests[0]?.url).toBe("http://api.test/v1/geo?lang=he");
    expect(data?.country).toBe("IL");
  });

  it("fills path parameters", async () => {
    const mock = recordingFetch({});
    const client = createApiClient({ baseUrl: "http://api.test", fetch: mock.fetch });

    await client.GET("/v1/titles/{media_type}/{tmdb_id}", {
      params: { path: { media_type: "movie", tmdb_id: 27205 }, query: { country: "IL" } },
    });

    expect(mock.requests[0]?.url).toBe("http://api.test/v1/titles/movie/27205?country=IL");
  });

  it("returns the error body on failure", async () => {
    const mock = recordingFetch(
      { error: { code: "title_not_found", message: "No such movie or TV show." } },
      404,
    );
    const client = createApiClient({ baseUrl: "http://api.test", fetch: mock.fetch });

    const { data, error, response } = await client.GET("/v1/titles/{media_type}/{tmdb_id}", {
      params: { path: { media_type: "movie", tmdb_id: 1 }, query: { country: "US" } },
    });

    expect(response.status).toBe(404);
    expect(data).toBeUndefined();
    expect(error).toMatchObject({ error: { code: "title_not_found" } });
  });
});
