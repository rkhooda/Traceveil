"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChangeEvent, DragEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import { createInvestigation, formatFileSize, MAX_UPLOAD_SIZE_BYTES, MAX_UPLOAD_SIZE_LABEL } from "@/lib/api";
const ACCEPTED_TYPES: Record<string, string> = {
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".png": "image/png",
  ".webp": "image/webp",
};

type SelectedImage = { file: File; previewUrl: string; width: number; height: number };

function readDimensions(url: string): Promise<{ width: number; height: number }> {
  return new Promise((resolve, reject) => {
    const image = new window.Image();
    image.onload = () => resolve({ width: image.naturalWidth, height: image.naturalHeight });
    image.onerror = () => reject(new Error("This image could not be previewed by your browser."));
    image.src = url;
  });
}

export default function NewInvestigationPage() {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [selection, setSelection] = useState<SelectedImage | null>(null);
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);

  useEffect(() => () => {
    if (selection) URL.revokeObjectURL(selection.previewUrl);
  }, [selection]);

  async function chooseFile(file?: File) {
    if (!file) return;
    const extension = `.${file.name.split(".").pop()?.toLowerCase() || ""}`;
    if (!(extension in ACCEPTED_TYPES) || file.type !== ACCEPTED_TYPES[extension]) {
      setError("Choose a JPEG, PNG, or WebP image. The file type and MIME type must match.");
      return;
    }
    if (file.size > MAX_UPLOAD_SIZE_BYTES) {
      setError(`This image is larger than ${MAX_UPLOAD_SIZE_LABEL}. Choose a smaller file to continue.`);
      return;
    }
    if (!file.size) {
      setError("This file is empty. Choose a valid image to continue.");
      return;
    }
    const previewUrl = URL.createObjectURL(file);
    try {
      const dimensions = await readDimensions(previewUrl);
      setSelection({ file, previewUrl, ...dimensions });
      setError("");
    } catch (previewError) {
      URL.revokeObjectURL(previewUrl);
      setError(previewError instanceof Error ? previewError.message : "This image could not be previewed.");
    }
  }

  function onInputChange(event: ChangeEvent<HTMLInputElement>) {
    void chooseFile(event.target.files?.[0]);
    event.target.value = "";
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    void chooseFile(event.dataTransfer.files[0]);
  }

  function onZoneKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      inputRef.current?.click();
    }
  }

  async function submit() {
    if (!selection || uploading) return;
    setUploading(true);
    setError("");
    try {
      const investigation = await createInvestigation(selection.file);
      router.push(`/investigations/${investigation.id}`);
    } catch (uploadError) {
      setError(uploadError instanceof Error ? uploadError.message : "The upload failed. Please try again.");
      setUploading(false);
    }
  }

  function removeSelection() {
    setSelection(null);
    setError("");
  }

  return (
    <main className="flow-shell">
      <header className="flow-topbar">
        <Link className="brand" href="/"><span className="brand-mark"><i /><i /><i /><i /></span><span>traceveil</span><span className="brand-beta">BETA</span></Link>
        <Link href="/" className="flow-back-link">← <span>Back to workspace</span></Link>
      </header>
      <div className="flow-content">
        <div className="flow-breadcrumb">WORKSPACE <span>/</span> NEW INVESTIGATION</div>
        <div className="flow-heading"><div><div className="eyebrow"><span className="pulse" />NEW INVESTIGATION</div><h1>Bring an image into focus.</h1><p>Upload an original image to create a private investigation workspace.</p></div><span className="step-pill"><span>01</span> IMAGE SOURCE</span></div>

        <div className="upload-layout">
          <section className="upload-main-card">
            <div className="card-section-heading"><div className="section-symbol">↥</div><div><h2>Image source</h2><p>Choose one image to begin. Your original file will be preserved.</p></div></div>
            <div
              className={`dropzone${dragging ? " is-dragging" : ""}${selection ? " has-file" : ""}`}
              role="group"
              aria-label="Image file selection"
              tabIndex={0}
              onKeyDown={onZoneKeyDown}
              onDragEnter={(event) => { event.preventDefault(); setDragging(true); }}
              onDragOver={(event) => event.preventDefault()}
              onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node)) setDragging(false); }}
              onDrop={onDrop}
              onClick={(event) => { if (!(event.target as HTMLElement).closest("button,input")) inputRef.current?.click(); }}
            >
              <input ref={inputRef} className="visually-hidden-input" type="file" tabIndex={-1} accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" onChange={onInputChange} aria-label="Choose an image file" />
              {selection ? (
                <div className="selected-file">
                  <div className="selected-preview"><Image src={selection.previewUrl} alt={`Preview of ${selection.file.name}`} fill unoptimized sizes="(max-width: 700px) 80vw, 360px" /></div>
                  <div className="selected-file-details"><span className="selected-eyebrow"><i /> IMAGE READY</span><strong title={selection.file.name}>{selection.file.name}</strong><span>{selection.width.toLocaleString()} × {selection.height.toLocaleString()} px <b>·</b> {formatFileSize(selection.file.size)}</span><span className="mime-label">{selection.file.type}</span></div>
                  <div className="selection-actions"><button className="quiet-button" type="button" onClick={(event) => { event.stopPropagation(); inputRef.current?.click(); }}>Replace</button><button className="quiet-button remove-button" type="button" onClick={(event) => { event.stopPropagation(); removeSelection(); }}>Remove</button></div>
                </div>
              ) : (
                <div className="dropzone-empty"><span className="dropzone-icon">↥</span><strong>Drop your image here</strong><span className="dropzone-copy">or <span className="browse-link">browse files</span> from your device</span><span className="format-chips"><i>JPG</i><i>PNG</i><i>WEBP</i><i>MAX {MAX_UPLOAD_SIZE_LABEL}</i></span></div>
              )}
            </div>
            <div className="upload-privacy"><span>◉</span><p>Original image stored unchanged in your local Traceveil workspace.<br /><small>Images are not analyzed in this phase.</small></p><span className="privacy-lock">PRIVATE</span></div>
            {error && <div className="form-error" role="alert"><span>!</span><p>{error}</p><button type="button" aria-label="Dismiss error" onClick={() => setError("")}>×</button></div>}
            <div className="upload-actions"><Link className="secondary-action" href="/">Cancel</Link><button className="primary-action" type="button" disabled={!selection || uploading} onClick={() => void submit()}>{uploading ? <><span className="button-spinner" />Uploading original…</> : <>Create investigation <span>→</span></>}</button></div>
          </section>

          <aside className="upload-side-card"><div className="side-card-heading"><span>BEFORE YOU BEGIN</span><span className="side-shield">◇</span></div><h3>A clear starting point.</h3><p>Traceveil records the source image and its basic file properties. Forensic analysis is a separate future phase.</p><div className="side-rule" /><div className="requirement-row"><span className="requirement-check">✓</span><div><strong>Supported formats</strong><small>JPEG, PNG, WebP</small></div></div><div className="requirement-row"><span className="requirement-check">✓</span><div><strong>Maximum file size</strong><small>{MAX_UPLOAD_SIZE_LABEL} per image</small></div></div><div className="requirement-row"><span className="requirement-check">✓</span><div><strong>Original preserved</strong><small>No recompression or edits</small></div></div><div className="side-note"><span>i</span><p>Only image format and dimensions are read. EXIF metadata is not saved in the investigation record.</p></div></aside>
        </div>
        <footer className="flow-footer"><span>TRACEVEIL <i>FOUNDATION PREVIEW</i></span><span>Digital evidence deserves a closer look.</span></footer>
      </div>
    </main>
  );
}
