"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { FileDropzone } from "@/components/ui/FileDropzone";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { Select } from "@/components/ui/Select";
import { api } from "@/lib/api";
import {
  LANGUAGE_OPTIONS,
  ROUTES,
  SUBTITLE_STYLE_OPTIONS,
  VOICE_OPTIONS,
  jobDetailsUrl,
  resolveVideoContentType,
} from "@/lib/constants";
import { SessionExpiredError, UploadCancelledError, getErrorMessage } from "@/lib/errors";
import { uploadToPresignedUrl, type UploadHandle } from "@/lib/upload";
import { createJobSchema, validateVideoFile, type CreateJobFormValues } from "@/lib/validators";

type UploadPhase = "idle" | "creating" | "uploading" | "completing";

async function bestEffortDeleteJob(jobId: string | null): Promise<void> {
  if (!jobId) {
    return;
  }
  try {
    await api.deleteJob(jobId);
  } catch {
    // Best-effort cleanup so cancelled/failed uploads do not keep reserved quota forever.
  }
}

export function CreateJobWorkflow() {
  const router = useRouter();
  const uploadHandleRef = useRef<UploadHandle | null>(null);
  const createdJobIdRef = useRef<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [phase, setPhase] = useState<UploadPhase>("idle");
  const [uploadPercent, setUploadPercent] = useState(0);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<CreateJobFormValues>({
    resolver: zodResolver(createJobSchema),
    defaultValues: {
      sourceLanguage: "en",
      targetLanguage: "vi",
      voice: "female_standard",
      subtitleStyle: "default",
    },
  });

  const busy = phase !== "idle";

  const handleSessionExpired = () => {
    router.replace(ROUTES.signIn);
  };

  const cancelUpload = () => {
    uploadHandleRef.current?.abort();
    uploadHandleRef.current = null;
    const jobId = createdJobIdRef.current;
    createdJobIdRef.current = null;
    void bestEffortDeleteJob(jobId);
    setPhase("idle");
    setUploadPercent(0);
  };

  return (
    <Card title="Localize a video">
      <form
        className="space-y-6"
        noValidate
        onSubmit={handleSubmit(async (values) => {
          setSubmitError(null);
          const validationError = validateVideoFile(file);
          if (validationError) {
            setFileError(validationError);
            return;
          }
          if (!file) {
            return;
          }

          const contentType = resolveVideoContentType(file);
          if (!contentType) {
            setFileError("File must be MP4, MOV, or WebM");
            return;
          }

          createdJobIdRef.current = null;

          try {
            setPhase("creating");
            const created = await api.createJob({
              fileName: file.name,
              contentType,
              contentLength: file.size,
              sourceLanguage: values.sourceLanguage,
              targetLanguage: values.targetLanguage,
              voice: values.voice,
              subtitleStyle: values.subtitleStyle,
            });
            createdJobIdRef.current = created.jobId;

            setPhase("uploading");
            setUploadPercent(0);
            const handle = uploadToPresignedUrl(
              file,
              created.uploadUrl,
              created.uploadHeaders,
              (progress) => setUploadPercent(progress.percent),
            );
            uploadHandleRef.current = handle;

            try {
              await handle.promise;
            } catch (error) {
              if (error instanceof UploadCancelledError) {
                const jobId = createdJobIdRef.current;
                createdJobIdRef.current = null;
                await bestEffortDeleteJob(jobId);
                setSubmitError(error.message);
                setPhase("idle");
                return;
              }
              throw error;
            } finally {
              uploadHandleRef.current = null;
            }

            setPhase("completing");
            await api.completeUpload(created.jobId);
            createdJobIdRef.current = null;
            router.push(jobDetailsUrl(created.jobId));
          } catch (error) {
            const jobId = createdJobIdRef.current;
            createdJobIdRef.current = null;
            await bestEffortDeleteJob(jobId);

            if (error instanceof SessionExpiredError) {
              handleSessionExpired();
              return;
            }
            setSubmitError(getErrorMessage(error));
            setPhase("idle");
          }
        })}
      >
        <FileDropzone
          file={file}
          onFileChange={(next) => {
            setFile(next);
            setFileError(null);
          }}
          error={fileError ?? undefined}
          disabled={busy}
        />

        <div className="grid gap-4 sm:grid-cols-2">
          <Select
            label="Source language"
            options={LANGUAGE_OPTIONS}
            error={errors.sourceLanguage?.message}
            disabled={busy}
            {...register("sourceLanguage")}
          />
          <Select
            label="Target language"
            options={LANGUAGE_OPTIONS}
            error={errors.targetLanguage?.message}
            disabled={busy}
            {...register("targetLanguage")}
          />
          <Select
            label="Voice"
            options={VOICE_OPTIONS}
            error={errors.voice?.message}
            disabled={busy}
            {...register("voice")}
          />
          <Select
            label="Subtitle style"
            options={SUBTITLE_STYLE_OPTIONS}
            error={errors.subtitleStyle?.message}
            disabled={busy}
            {...register("subtitleStyle")}
          />
        </div>

        {phase === "uploading" ? (
          <ProgressBar value={uploadPercent} label={`Uploading: ${uploadPercent}%`} />
        ) : null}

        {phase === "creating" ? <Alert variant="info">Creating upload session…</Alert> : null}
        {phase === "completing" ? <Alert variant="info">Finalizing upload…</Alert> : null}
        {submitError ? <Alert variant="error">{submitError}</Alert> : null}

        <div className="flex flex-wrap gap-3">
          <Button type="submit" loading={busy && phase !== "uploading"} disabled={busy && phase === "uploading"}>
            {phase === "idle" ? "Start localization" : "Working…"}
          </Button>
          {phase === "uploading" ? (
            <Button variant="danger" onClick={cancelUpload}>
              Cancel upload
            </Button>
          ) : null}
        </div>
      </form>
    </Card>
  );
}
