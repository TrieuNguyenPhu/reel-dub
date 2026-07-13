import { describe, expect, it } from "vitest";
import { JobStatus, isValidJobStatus } from "@reel-dub/contracts";

describe("web toolchain", () => {
  it("imports shared job status contracts", () => {
    expect(isValidJobStatus(JobStatus.PENDING)).toBe(true);
  });
});
