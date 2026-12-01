export async function loadSample(): Promise<unknown | null> {
  const mod = await import("../../fixtures/results.sample.json");
  if (!mod.default || typeof mod.default !== "object") {
    return null;
  }
  return mod.default;
}
