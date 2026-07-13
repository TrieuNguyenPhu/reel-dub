import type { JobStatus } from "@reel-dub/contracts";
import { isTerminalJobStatus } from "@reel-dub/contracts";

/** Helper used by smoke tests and status messaging. */
export function describeJobProgress(status: JobStatus): string {
  if (isTerminalJobStatus(status)) {
    return `Job finished with status ${status}`;
  }
  return `Job in progress: ${status}`;
}
