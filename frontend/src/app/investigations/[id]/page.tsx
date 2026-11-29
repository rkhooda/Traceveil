"use client";

import Image from "next/image";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense } from "react";
import { useEffect, useState } from "react";
import { formatDate, formatFileSize, getInvestigation, Investigation, investigationImageUrl } from "@/lib/api";

const plannedCapabilities = [
  { number: "01", title: "AI-generated image detection", detail: "Model-based provenance signals", icon: "✳" },
  { number: "02", title: "Image manipulation detection", detail: "Integrity and edit analysis", icon: "◌" },
  { number: "03", title: "Suspicious region localization", detail: "Region-level forensic review", icon: "⌗" },
  { number: "04", title: "Hidden data & steganalysis", detail: "Embedded signal inspection", icon: "◇" },
];

function InvestigationWorkspacePageContent() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [investigation, setInvestigation] = useState<Investigation | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getInvestigation(id)
      .then((record) => { if (active) setInvestigation(record); })
      .catch((loadError: unknown) => {
        if (active) setError(loadError instanceof Error ? loadError.message : "This investigation could not be loaded.");
      });
    return () => { active = false; };
  }, [id]);

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <Link className="brand" href="/"><span className="brand-mark"><span /><span /><span /><span /></span><span>traceveil</span><span className="brand-beta">BETA</span></Link>
        <div className="workspace"><div className="workspace-avatar">R</div><div><strong>Research workspace</strong><small>Personal plan</small></div><span className="workspace-chevron">⌄</span></div>
        <div className="nav-label">WORKSPACE</div><nav className="nav-links" aria-label="Main navigation"><Link className="nav-link" href="/"><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7"><path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z" /></svg>Overview</Link><Link className="nav-link active" href="/investigations/new"><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7"><circle cx="10.5" cy="10.5" r="7" /><path d="m16 16 5 5" /></svg>Investigate</Link><Link className="nav-link" href="/#recent"><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7"><path d="M4 4h16v16H4zM8 8h8M8 12h8M8 16h5" /></svg>Investigations</Link></nav>
        <div className="sidebar-bottom"><div className="sidebar-user"><div className="user-avatar">RK</div><div><strong>Researcher</strong><small>Local workspace</small></div></div></div>
      </aside>

      <section className="main-panel">
        <header className="topbar"><div className="breadcrumb"><Link href="/">Workspace</Link><span>/</span><span>Investigation</span></div><div className="topbar-right"><span className="secure-label"><span>◇</span>Private workspace</span><div className="topbar-avatar">RK</div></div></header>
        <div className="content detail-content">
          <Link href="/" className="detail-back">← Back to overview</Link>
          {error ? <div className="detail-error" role="alert"><span className="eyebrow">INVESTIGATION UNAVAILABLE</span><h1>We couldn’t open this workspace.</h1><p>{error}</p><Link className="primary-action" href="/">Return to overview</Link></div> : !investigation ? <div className="detail-loading" role="status"><span className="button-spinner" />Loading investigation…</div> : <>
            <div className="detail-title-row"><div><div className="eyebrow"><span className="pulse" />INVESTIGATION WORKSPACE</div><h1>{investigation.image.original_filename}</h1><p className="detail-id">ID <code>{investigation.id}</code></p></div><span className="uploaded-status status-large"><i />{investigation.status}</span></div>
            <div className="upload-success-strip"><span>✓</span><p><strong>Image uploaded successfully.</strong> The original is preserved and ready for future analysis.</p></div>
            <div className="detail-timestamp"><span>CREATED</span><strong>{formatDate(investigation.created_at)}</strong><span className="timestamp-divider" /><span>READY FOR FUTURE ANALYSIS</span></div>

            <section className="image-overview-card"><div className="detail-section-heading"><div><span className="eyebrow">SOURCE IMAGE</span><h2>Image overview</h2></div><span className="original-badge">ORIGINAL · UNCHANGED</span></div><div className="image-overview-layout"><div className="detail-image-frame"><Image src={investigationImageUrl(investigation.id)} alt={`Uploaded original ${investigation.image.original_filename}`} fill unoptimized sizes="(max-width: 800px) 100vw, 65vw" /></div><div className="image-metadata"><span className="metadata-heading">FILE INFORMATION</span><div className="metadata-item"><span>Original filename</span><strong title={investigation.image.original_filename}>{investigation.image.original_filename}</strong></div><div className="metadata-item"><span>File size</span><strong>{formatFileSize(investigation.image.file_size)}</strong></div><div className="metadata-item"><span>Dimensions</span><strong>{investigation.image.width.toLocaleString()} × {investigation.image.height.toLocaleString()} px</strong></div><div className="metadata-item"><span>Image format</span><strong>{investigation.image.image_format}</strong></div><div className="metadata-item"><span>MIME type</span><strong>{investigation.image.mime_type}</strong></div><div className="metadata-footnote">Basic file properties only. EXIF metadata is not retained.</div></div></div></section>

            <section className="analysis-section"><div className="analysis-heading"><div><span className="eyebrow">FORENSIC REVIEW</span><h2>Analysis capabilities</h2><p>This image has not been analyzed. Forensic tools are planned for a future phase.</p></div><span className="not-analyzed-badge"><i />NOT ANALYZED</span></div><div className="capability-grid">{plannedCapabilities.map((capability) => <article className="capability-card" key={capability.number}><div className="capability-top"><span>{capability.number}</span><span className="capability-icon">{capability.icon}</span></div><h3>{capability.title}</h3><p>{capability.detail}</p><span className="coming-soon">COMING IN A FUTURE PHASE</span></article>)}</div><div className="analysis-disclaimer"><span>i</span><p>No confidence scores, detection results, or forensic conclusions are available for this investigation.</p></div></section>
          </>}
          <footer className="footer"><span>TRACEVEIL <span className="footer-version">FOUNDATION PREVIEW</span></span><span>Digital evidence deserves a closer look.</span></footer>
        </div>
      </section>
    </main>
  );
}

export default function InvestigationWorkspacePage() {
  return <Suspense fallback={<main className="detail-loading"><span className="button-spinner" />Loading investigation…</main>}><InvestigationWorkspacePageContent /></Suspense>;
}
