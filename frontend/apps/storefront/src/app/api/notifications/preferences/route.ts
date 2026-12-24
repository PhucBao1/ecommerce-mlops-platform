import { NextResponse } from "next/server";

import type { NotificationPreference } from "@ecom/api-client";
import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { readBody } from "@/lib/agent";
import { notifications } from "@/lib/notifications";

export const PUT = withAuth(APP, async (req, token) => {
  const body = (await readBody<NotificationPreference>(req)) as NotificationPreference;
  const { data, error, response } = await notifications(token).PUT("/v1/notifications/preferences", { body });
  return NextResponse.json(data ?? error, { status: response.status });
});
