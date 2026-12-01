type Context = { params: Promise<{ path: string[] }> };

const reads = /^(?:health|context|datasets\/mics-jhs1|runs(?:\/[a-f0-9-]{32,36}(?:\/artifacts\/[a-zA-Z0-9_-]+)?)?)$/;
const routes = {
  GET: reads,
  POST: /^(?:preview|runs|observed-runs|datasets\/simulated)$/,
  DELETE: /^runs\/simulated$/,
};

async function forward(request: Request, { params }: Context) {
  const path = (await params).path.join("/");
  const isPost = request.method === "POST";
  const allowed = routes[request.method as keyof typeof routes];
  if (!allowed?.test(path)) {
    return Response.json({ detail: "Endpoint not found." }, { status: 404 });
  }

  if (isPost && request.headers.get("content-type")?.split(";", 1)[0].trim().toLowerCase() !== "application/json") {
    return Response.json({ detail: "Send an application/json request." }, { status: 415 });
  }

  try {
    const origin = process.env.HAKI_API_ORIGIN ?? "http://127.0.0.1:8765";
    const url = new URL(`/api/${path}`, origin);
    url.search = new URL(request.url).search;
    const upstream = await fetch(url, {
      method: request.method,
      body: isPost ? await request.text() : undefined,
      headers: isPost ? { "Content-Type": "application/json" } : undefined,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(45_000)]),
    });
    const headers = new Headers({ "Cache-Control": "no-store" });
    for (const name of ["content-type", "content-disposition", "content-length"]) {
      const value = upstream.headers.get(name);
      if (value && (name !== "content-length" || !upstream.headers.has("content-encoding"))) {
        headers.set(name, value);
      }
    }
    return new Response(upstream.body, { status: upstream.status, headers });
  } catch {
    return Response.json(
      { detail: "The Haki Africa backend could not respond. Check that the API is running, then retry." },
      { status: 502 },
    );
  }
}

export const GET = forward;
export const POST = forward;

export const DELETE = forward;
