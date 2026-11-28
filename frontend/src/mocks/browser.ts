import { setupWorker } from "msw/browser";
import { handlers, persistMocks, restoreMocks } from "./handlers";
restoreMocks();
export const worker = setupWorker(...handlers);
worker.events.on("response:mocked", persistMocks);
