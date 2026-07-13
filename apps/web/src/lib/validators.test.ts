import { describe, expect, it } from "vitest";
import {
  confirmSignUpSchema,
  createJobSchema,
  signInSchema,
  signUpSchema,
  validateVideoFile,
} from "./validators";

describe("signInSchema", () => {
  it("requires email and password", () => {
    const result = signInSchema.safeParse({ email: "", password: "" });
    expect(result.success).toBe(false);
    if (!result.success) {
      const fields = result.error.flatten().fieldErrors;
      expect(fields.email).toBeDefined();
      expect(fields.password).toBeDefined();
    }
  });

  it("accepts valid credentials", () => {
    const result = signInSchema.safeParse({
      email: "user@example.com",
      password: "secret",
    });
    expect(result.success).toBe(true);
  });
});

describe("signUpSchema", () => {
  it("rejects mismatched passwords", () => {
    const result = signUpSchema.safeParse({
      email: "user@example.com",
      password: "password1",
      confirmPassword: "password2",
    });
    expect(result.success).toBe(false);
    if (!result.success) {
      expect(result.error.flatten().fieldErrors.confirmPassword).toBeDefined();
    }
  });
});

describe("confirmSignUpSchema", () => {
  it("requires a confirmation code", () => {
    const result = confirmSignUpSchema.safeParse({ code: "" });
    expect(result.success).toBe(false);
  });
});

describe("createJobSchema", () => {
  it("rejects identical source and target languages", () => {
    const result = createJobSchema.safeParse({
      sourceLanguage: "en",
      targetLanguage: "en",
      voice: "female_standard",
      subtitleStyle: "default",
    });
    expect(result.success).toBe(false);
    if (!result.success) {
      expect(result.error.flatten().fieldErrors.targetLanguage).toBeDefined();
    }
  });

  it("accepts valid job options", () => {
    const result = createJobSchema.safeParse({
      sourceLanguage: "en",
      targetLanguage: "vi",
      voice: "male_standard",
      subtitleStyle: "large",
    });
    expect(result.success).toBe(true);
  });
});

describe("validateVideoFile", () => {
  it("rejects missing file", () => {
    expect(validateVideoFile(null)).toBe("Select a video file to upload");
  });

  it("rejects unsupported content types", () => {
    const file = new File(["data"], "clip.avi", { type: "video/x-msvideo" });
    expect(validateVideoFile(file)).toBe("File must be MP4, MOV, or WebM");
  });

  it("rejects files over the upload limit", () => {
    const file = new File([new Uint8Array(501 * 1024 * 1024)], "big.mp4", {
      type: "video/mp4",
    });
    expect(validateVideoFile(file)).toContain("smaller than");
  });

  it("accepts allowed video types within size limit", () => {
    const file = new File(["data"], "clip.mp4", { type: "video/mp4" });
    expect(validateVideoFile(file)).toBeNull();
  });

  it("accepts mp4 files with an empty MIME type via extension fallback", () => {
    const file = new File(["data"], "clip.mp4", { type: "" });
    expect(validateVideoFile(file)).toBeNull();
  });
});
