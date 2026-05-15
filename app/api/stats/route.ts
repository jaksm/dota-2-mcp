import { NextResponse } from "next/server";
import { getData } from "@/lib/data";

export const runtime = "nodejs";

export async function GET() {
  const data = getData();

  return NextResponse.json({
    generatedAt: data.generatedAt,
    metadata: data.metadata,
    documents: data.semanticDocuments.length,
    topHeroCapabilities: data.heroCapabilities.slice(0, 10),
    topItemCapabilities: data.itemCapabilities.slice(0, 10)
  });
}
