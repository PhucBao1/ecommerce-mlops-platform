import { createAuthRouteHandlers } from "@ecom/auth";

import { APP } from "@/auth";

export const { GET, POST } = createAuthRouteHandlers(APP);
