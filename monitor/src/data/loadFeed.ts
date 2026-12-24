export async function loadJson(url: string): Promise<unknown | null> {
  let response: Response;
  try {
    response = await fetch(url, { cache: "no-store" });
  } catch {
    return null;
  }
  if (!response.ok) {
    return null;
  }
  try {
    return (await response.json()) as unknown;
  } catch {
    return null;
  }
}

export function loadLive(): Promise<unknown | null> {
  return loadJson("/data/live.json");
}

export function loadSearch(): Promise<unknown | null> {
  return loadJson("/data/search.json");
}

export function loadResults(): Promise<unknown | null> {
  return loadJson("/data/results.json");
}
