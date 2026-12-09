import { NextResponse } from "next/server";
import { requireSessionForRoute } from "@/lib/ucp/server";
import { fetchContextsWithToken } from "@/lib/ucp/contexts";
import { UcpError } from "@/lib/ucp/client";
import { storeConfig } from "@/lib/ucp/env";
import { isStoreKey } from "@/lib/stores";

export const dynamic = "force-dynamic";

// GET /[store]/api/contexts — list the buyer's delivery contexts (B2C addresses
// / B2B channels). Used by the header context popup; refreshes the token if needed.
export async function GET(
  _req: Request,
  { params }: { params: Promise<{ store: string }> },
) {
  const { store: key } = await params;
  if (!isStoreKey(key)) return NextResponse.json({ contexts: [] }, { status: 404 });
  const store = storeConfig(key);
  try {
    const session = await requireSessionForRoute(store);
    const data = await fetchContextsWithToken(store, session.access_token);
    return NextResponse.json(data);
  } catch (e) {
    const status = e instanceof UcpError ? e.status : 500;
    return NextResponse.json({ contexts: [] }, { status: status === 401 ? 401 : 200 });
  }
}
