import { auth } from "../lib/auth";

export interface MeshEndpoint {
  protocols: string[];
  description?: string | null;
}

export interface MeshService {
  uuid: string;
  name: string;
  url: string;
  protocols: string[];
  tags: string[];
  endpoints: Record<string, MeshEndpoint>;
}

/** Lists the services registered on the dxcore mesh, through the dxforge API. */
export async function discover(): Promise<MeshService[]> {
  let response: Response;
  try {
    const key = auth.getKey();
    response = await fetch("/api/v1/mesh/discover", { headers: key ? { Authorization: `Bearer ${key}` } : {} });
  } catch {
    throw new Error("cannot reach the mesh");
  }
  if (response.status === 401) auth.clear();
  if (!response.ok) throw new Error(await detail(response));
  const services = (await response.json()) as Partial<MeshService>[];
  return services
    .map((service) => ({
      uuid: service.uuid ?? "",
      name: service.name ?? "",
      url: service.url ?? "",
      protocols: service.protocols ?? [],
      tags: service.tags ?? [],
      endpoints: service.endpoints ?? {},
    }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

async function detail(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => undefined);
  const message = typeof body === "object" && body !== null && "detail" in body ? (body as { detail: unknown }).detail : undefined;
  return typeof message === "string" ? message : `mesh unavailable (${response.status})`;
}
