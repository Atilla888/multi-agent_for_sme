import { NextRequest } from "next/server";
import { bffJson } from "@/services/auth/server";
import { codeError } from "@/services/api/bffErrors";
import { channelFromPath, forwardChannelErrors, readChannelBody } from "@/services/api/bffChannels";

export const runtime = "nodejs";

type Context = { readonly params: Promise<{ readonly channel: string }> };

/** Connects a messenger with the owner's keys; answers with the channel's new state (never the keys). */
export async function POST(request: NextRequest, context: Context) {
  return bffJson(async (api) => {
    const channel = channelFromPath((await context.params).channel);
    if (!channel) return codeError("NOT_FOUND", 404);
    const body = await readChannelBody(channel, request);
    if (!("channel" in body)) return body;
    return forwardChannelErrors(() => api.connectChannel(body));
  });
}

export async function DELETE(_request: NextRequest, context: Context) {
  return bffJson(async (api) => {
    const channel = channelFromPath((await context.params).channel);
    if (!channel) return codeError("NOT_FOUND", 404);
    return forwardChannelErrors(() => api.disconnectChannel(channel));
  });
}
