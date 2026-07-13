"use client";

import { useCallback, useId, useRef, useState, type KeyboardEvent } from "react";
import { formatBytes } from "@/lib/format";
import { validateVideoFile } from "@/lib/validators";

interface FileDropzoneProps {
  file: File | null;
  onFileChange: (file: File | null) => void;
  error?: string;
  disabled?: boolean;
}

export function FileDropzone({ file, onFileChange, error, disabled = false }: FileDropzoneProps) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragActive, setDragActive] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const applyFile = useCallback(
    (nextFile: File | null) => {
      if (!nextFile) {
        setLocalError(null);
        onFileChange(null);
        return;
      }

      const validationError = validateVideoFile(nextFile);
      if (validationError) {
        setLocalError(validationError);
        onFileChange(null);
        return;
      }

      setLocalError(null);
      onFileChange(nextFile);
    },
    [onFileChange],
  );

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (disabled) {
      return;
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      inputRef.current?.click();
    }
  };

  const displayError = error ?? localError;

  return (
    <div className="space-y-2">
      <label htmlFor={inputId} className="block text-sm font-medium text-slate-200">
        Video file
      </label>
      <div
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-disabled={disabled}
        onKeyDown={handleKeyDown}
        onDragEnter={(event) => {
          event.preventDefault();
          if (!disabled) {
            setDragActive(true);
          }
        }}
        onDragOver={(event) => {
          event.preventDefault();
        }}
        onDragLeave={(event) => {
          event.preventDefault();
          setDragActive(false);
        }}
        onDrop={(event) => {
          event.preventDefault();
          setDragActive(false);
          if (disabled) {
            return;
          }
          const dropped = event.dataTransfer.files[0] ?? null;
          applyFile(dropped);
        }}
        onClick={() => {
          if (!disabled) {
            inputRef.current?.click();
          }
        }}
        className={`flex min-h-36 cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-4 py-6 text-center transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500/50 ${
          dragActive ? "border-sky-500 bg-sky-950/30" : "border-slate-700 bg-slate-900/40"
        } ${disabled ? "cursor-not-allowed opacity-50" : "hover:border-slate-500"}`}
      >
        {file ? (
          <>
            <p className="font-medium text-slate-100">{file.name}</p>
            <p className="text-sm text-slate-400">{formatBytes(file.size)}</p>
          </>
        ) : (
          <>
            <p className="text-sm text-slate-200">Drag and drop a video, or press Enter to browse</p>
            <p className="mt-1 text-xs text-slate-500">MP4, MOV, or WebM</p>
          </>
        )}
      </div>
      <input
        ref={inputRef}
        id={inputId}
        type="file"
        accept="video/mp4,video/quicktime,video/webm"
        className="sr-only"
        disabled={disabled}
        onChange={(event) => {
          const selected = event.target.files?.[0] ?? null;
          applyFile(selected);
        }}
      />
      {displayError ? (
        <p className="text-sm text-red-400" role="alert">
          {displayError}
        </p>
      ) : null}
    </div>
  );
}
