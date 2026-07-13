import { UploadCancelledError } from "./errors";

export interface UploadProgress {
  loaded: number;
  total: number;
  percent: number;
}

export interface UploadHandle {
  abort: () => void;
  promise: Promise<void>;
}

export function uploadToPresignedUrl(
  file: File,
  uploadUrl: string,
  uploadHeaders: Record<string, string>,
  onProgress?: (progress: UploadProgress) => void,
): UploadHandle {
  const xhr = new XMLHttpRequest();

  const promise = new Promise<void>((resolve, reject) => {
    xhr.upload.addEventListener("progress", (event) => {
      if (!event.lengthComputable || !onProgress) {
        return;
      }
      onProgress({
        loaded: event.loaded,
        total: event.total,
        percent: Math.round((event.loaded / event.total) * 100),
      });
    });

    xhr.addEventListener("load", () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve();
        return;
      }
      reject(new Error(`Upload failed with status ${xhr.status}`));
    });

    xhr.addEventListener("error", () => {
      reject(new Error("Upload failed due to a network error"));
    });

    xhr.addEventListener("abort", () => {
      reject(new UploadCancelledError());
    });

    xhr.open("PUT", uploadUrl);
    for (const [key, value] of Object.entries(uploadHeaders)) {
      // Browsers forbid setting Content-Length on XHR; length comes from the body.
      if (key.toLowerCase() === "content-length") {
        continue;
      }
      xhr.setRequestHeader(key, value);
    }
    xhr.send(file);
  });

  return {
    abort: () => xhr.abort(),
    promise,
  };
}
