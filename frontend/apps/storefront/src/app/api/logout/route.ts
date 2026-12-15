import { createLogoutHandler } from "@ecom/auth";

import { APP } from "@/auth";

export const POST = createLogoutHandler(APP);
