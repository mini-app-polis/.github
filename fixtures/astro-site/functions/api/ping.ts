// A Pages Function, so the astro-site profile's build compiles one into the
// site bundle. It imports from src/, as a real site's Functions do, so the
// compiled Worker must carry what it imports.
import { VERSION } from "../../src/version";

export const onRequestGet = (): Response =>
  new Response(JSON.stringify({ pong: true, version: VERSION }), {
    headers: { "content-type": "application/json" },
  });
