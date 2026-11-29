"use client";

import Image from "next/image";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense } from "react";
import { useEffect, useState } from "react";
import { analyzeInvestigation, AnalysisReport, AIDetectionReport, detectAIImage, formatDate, formatFileSize, getAIDetection, getInvestigation, getInvestigationAnalysis, Investigation, investigationImageUrl, ManipulationReport, detectManipulation, getManipulationDetection, LocalizationReport, detectForgeryLocalization, getForgeryLocalization, forgeryHeatmapUrl, SteganalysisReport, runSteganalysis as requestSteganalysis, getSteganalysis, InvestigationSummary, analyzeAll, getInvestigationSummary, downloadInvestigationReport } from "@/lib/api";

const plannedCapabilities = [
  { number: "01", title: "Unified investigation reporting", detail: "Cross-module evidence summary", icon: "▤" },
];

function InvestigationWorkspacePageContent({ id }: { id: string }) {
  const [investigation, setInvestigation] = useState<Investigation | null>(null);
  const [error, setError] = useState("");
  const [analysis, setAnalysis] = useState<AnalysisReport | null>(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisLookupLoading, setAnalysisLookupLoading] = useState(true);
  const [analysisError, setAnalysisError] = useState("");
  const [analysisLookupError, setAnalysisLookupError] = useState("");
  const [hashCopied, setHashCopied] = useState(false);
  const [aiDetection, setAiDetection] = useState<AIDetectionReport | null>(null);
  const [aiDetectionLoading, setAiDetectionLoading] = useState(false);
  const [aiDetectionLookupLoading, setAiDetectionLookupLoading] = useState(true);
  const [aiDetectionError, setAiDetectionError] = useState("");
  const [manipulation, setManipulation] = useState<ManipulationReport | null>(null);
  const [manipulationLoading, setManipulationLoading] = useState(false);
  const [manipulationLookupLoading, setManipulationLookupLoading] = useState(true);
  const [manipulationError, setManipulationError] = useState("");
  const [localization, setLocalization] = useState<LocalizationReport | null>(null);
  const [localizationLoading, setLocalizationLoading] = useState(false);
  const [localizationLookupLoading, setLocalizationLookupLoading] = useState(true);
  const [localizationError, setLocalizationError] = useState("");
  const [localizationView, setLocalizationView] = useState<"overlay" | "side-by-side" | "heatmap">("overlay");
  const [heatmapOpacity, setHeatmapOpacity] = useState(65);
  const [steganalysis, setSteganalysis] = useState<SteganalysisReport | null>(null);
  const [steganalysisLoading, setSteganalysisLoading] = useState(false);
  const [steganalysisLookupLoading, setSteganalysisLookupLoading] = useState(true);
  const [steganalysisError, setSteganalysisError] = useState("");
  const [summary, setSummary] = useState<InvestigationSummary | null>(null);
  const [fullRunLoading, setFullRunLoading] = useState(false);
  const [summaryLoading, setSummaryLoading] = useState(true);
  const [fullRunError, setFullRunError] = useState("");
  const [executionStatuses, setExecutionStatuses] = useState<Record<string, { status: string; message: string | null }>>({});

  useEffect(() => {
    let active = true;
    getInvestigation(id)
      .then((record) => { if (active) setInvestigation(record); })
      .catch((loadError: unknown) => {
        if (active) setError(loadError instanceof Error ? loadError.message : "This investigation could not be loaded.");
      });
    getInvestigationAnalysis(id)
      .then((report) => { if (active) setAnalysis(report); })
      .catch((loadError: unknown) => {
        if (active) setAnalysisLookupError(loadError instanceof Error ? loadError.message : "Saved analysis could not be loaded.");
      })
      .finally(() => { if (active) setAnalysisLookupLoading(false); });
    getAIDetection(id)
      .then((report) => { if (active) setAiDetection(report); })
      .catch((loadError: unknown) => {
        if (active) setAiDetectionError(loadError instanceof Error ? loadError.message : "Saved AI detection could not be loaded.");
      })
      .finally(() => { if (active) setAiDetectionLookupLoading(false); });
    getManipulationDetection(id).then((report) => { if (active) setManipulation(report); })
      .catch((e: unknown) => { if (active) setManipulationError(e instanceof Error ? e.message : "Saved manipulation report could not be loaded."); })
      .finally(() => { if (active) setManipulationLookupLoading(false); });
    getForgeryLocalization(id).then((report) => { if (active) setLocalization(report); })
      .catch((e: unknown) => { if (active) setLocalizationError(e instanceof Error ? e.message : "Saved localization could not be loaded."); })
      .finally(() => { if (active) setLocalizationLookupLoading(false); });
    getSteganalysis(id).then((report) => { if (active) setSteganalysis(report); })
      .catch((e: unknown) => { if (active) setSteganalysisError(e instanceof Error ? e.message : "Saved steganalysis report could not be loaded."); })
      .finally(() => { if (active) setSteganalysisLookupLoading(false); });
    getInvestigationSummary(id).then((report) => { if (active) setSummary(report); })
      .catch((e: unknown) => { if (active) setFullRunError(e instanceof Error ? e.message : "The consolidated summary could not be loaded."); })
      .finally(() => { if (active) setSummaryLoading(false); });
    return () => { active = false; };
  }, [id]);

  async function runAnalysis() {
    if (analysisLoading) return;
    setAnalysisLoading(true);
    setAnalysisError("");
    try {
      setAnalysis(await analyzeInvestigation(id));
      setAnalysisLookupError("");
    } catch (analysisFailure) {
      setAnalysisError(analysisFailure instanceof Error ? analysisFailure.message : "Analysis failed. Please try again.");
      setAnalysisLookupError("");
      try {
        const latest = await getInvestigationAnalysis(id);
        if (latest) setAnalysis(latest);
      } catch {
        // The upload remains available; the original request error is shown above.
      }
    } finally {
      setAnalysisLoading(false);
    }
  }

  async function runAIDetection() {
    if (aiDetectionLoading) return;
    setAiDetectionLoading(true);
    setAiDetectionError("");
    try {
      setAiDetection(await detectAIImage(id));
    } catch (detectionFailure) {
      setAiDetectionError(detectionFailure instanceof Error ? detectionFailure.message : "AI detection failed. Please try again.");
      try {
        const latest = await getAIDetection(id);
        if (latest) setAiDetection(latest);
      } catch {
        // Keep the original request error visible and allow the user to retry.
      }
    } finally {
      setAiDetectionLoading(false);
    }
  }

  async function runManipulationDetection() {
    if (manipulationLoading) return;
    setManipulationLoading(true); setManipulationError("");
    try { setManipulation(await detectManipulation(id)); }
    catch (e) {
      setManipulationError(e instanceof Error ? e.message : "Manipulation analysis failed. Please retry.");
      try { setManipulation(await getManipulationDetection(id)); } catch { /* Keep the request error visible. */ }
    } finally { setManipulationLoading(false); }
  }

  async function runLocalization() {
    if (localizationLoading) return;
    setLocalizationLoading(true); setLocalizationError("");
    try { setLocalization(await detectForgeryLocalization(id)); }
    catch (e) {
      setLocalizationError(e instanceof Error ? e.message : "Forgery localization failed. Please retry.");
      try { setLocalization(await getForgeryLocalization(id)); } catch { /* Preserve visible request error. */ }
    } finally { setLocalizationLoading(false); }
  }

  async function runSteganalysis() {
    if (steganalysisLoading) return;
    setSteganalysisLoading(true); setSteganalysisError("");
    try { setSteganalysis(await requestSteganalysis(id)); }
    catch (e) {
      setSteganalysisError(e instanceof Error ? e.message : "Steganalysis failed. Please retry.");
      try { setSteganalysis(await getSteganalysis(id)); } catch { /* Keep request error visible. */ }
    } finally { setSteganalysisLoading(false); }
  }

  async function runFullInvestigation() {
    if (fullRunLoading) return;
    setFullRunLoading(true); setFullRunError("");
    try {
      const result=await analyzeAll(id);
      setSummary(result.summary); setExecutionStatuses(result.module_execution_statuses);
      const refreshed=await getInvestigationSummary(id); setSummary(refreshed);
    } catch (e) {
      setFullRunError(e instanceof Error ? e.message : "The full investigation could not be completed.");
      try { setSummary(await getInvestigationSummary(id)); } catch { /* Keep the execution error visible. */ }
    } finally { setFullRunLoading(false); }
  }

  async function copyHash() {
    if (!analysis?.sha256) return;
    try {
      await navigator.clipboard.writeText(analysis.sha256);
      setHashCopied(true);
      window.setTimeout(() => setHashCopied(false), 1800);
    } catch {
      setAnalysisError("Clipboard access is unavailable in this browser. Select and copy the hash manually.");
    }
  }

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
            <div className="detail-timestamp"><span>CREATED</span><strong>{formatDate(investigation.created_at)}</strong><span className="timestamp-divider" /><span>READY FOR FORENSIC REVIEW</span></div>

            <section className="analysis-section consolidated-summary" aria-labelledby="consolidated-summary-title">
              <div className="analysis-heading"><div><span className="eyebrow">ALL FORENSIC MODULES</span><h2 id="consolidated-summary-title">Consolidated forensic report summary</h2><p>Independent findings are grouped for review; this summary does not issue an authenticity verdict.</p></div><button className="primary-action analysis-action full-investigation-button" type="button" disabled={fullRunLoading || summaryLoading} onClick={() => void runFullInvestigation()}><span>{fullRunLoading ? <span className="button-spinner" /> : "◎"}</span>{fullRunLoading ? "Running forensic modules…" : "Run Full Investigation"}</button></div>
              {summaryLoading && <div className="analysis-state" role="status"><span className="button-spinner" />Loading saved module results…</div>}
              {fullRunError && <div className="analysis-error" role="alert"><strong>Full investigation issue.</strong> {fullRunError}</div>}
              {fullRunLoading && <div className="analysis-progress" role="status"><span className="button-spinner" />Modules run independently. An unavailable AI model will not prevent the other forensic checks from completing.</div>}
              {summary && <>
                <div className="module-status-pills">{[["basic_forensics","Metadata"],["ai_detection","AI Detection"],["manipulation_detection","Manipulation"],["forgery_localization","Localization"],["steganalysis","Steganalysis"]].map(([key,label]) => <span className={`module-status-pill ${summary.module_statuses[key] || "pending"}`} key={key}><i />{label}: {(executionStatuses[key]?.status || summary.module_statuses[key] || "pending").replaceAll("_"," ")}</span>)}</div>
                <div className="summary-posture"><span className="eyebrow">INDICATOR POSTURE</span><strong>{summary.overall_risk_profile.replaceAll("_"," ")}</strong><small>Generated {formatDate(summary.generated_at)}</small></div>
                {summary.key_findings.length ? <div className="summary-findings"><h3>Key findings</h3>{summary.key_findings.map((finding,index) => <article className="summary-finding" key={`${finding.source_module}-${index}`}><span>{finding.source_module.replaceAll("_"," ")}</span><strong>{finding.title}</strong><p>{finding.detail}</p></article>)}</div> : <div className="no-metadata-state">No module reports have been saved yet. Run the full investigation or an individual analysis.</div>}
                {summary.cross_module_notes.length > 0 && <div className="ai-limitations"><strong>Cross-module observations</strong><ul>{summary.cross_module_notes.map((note) => <li key={note}>{note}</li>)}</ul></div>}
                <div className="ai-limitations"><strong>Interpretation limits</strong><ul>{summary.limitations_summary.map((note) => <li key={note}>{note}</li>)}</ul></div>
                {Object.entries(executionStatuses).some(([,status]) => status.message) && <div className="analysis-failed" role="status"><span>!</span><div><strong>Some module runs need attention.</strong><ul>{Object.entries(executionStatuses).filter(([,status]) => status.message).map(([module,status]) => <li key={module}>{module.replaceAll("_"," ")}: {status.message}</li>)}</ul></div></div>}
                <div className="summary-export-actions"><button type="button" className="copy-hash-button" onClick={() => downloadInvestigationReport(id)}>Export JSON Report</button><button type="button" className="copy-hash-button print-action" onClick={() => window.print()}>Print / Save PDF Report</button></div>
              </>}
            </section>

            <section className="image-overview-card"><div className="detail-section-heading"><div><span className="eyebrow">SOURCE IMAGE</span><h2>Image overview</h2></div><span className="original-badge">ORIGINAL · UNCHANGED</span></div><div className="image-overview-layout"><div className="detail-image-frame"><Image src={investigationImageUrl(investigation.id)} alt={`Uploaded original ${investigation.image.original_filename}`} fill unoptimized sizes="(max-width: 800px) 100vw, 65vw" /></div><div className="image-metadata"><span className="metadata-heading">FILE INFORMATION</span><div className="metadata-item"><span>Original filename</span><strong title={investigation.image.original_filename}>{investigation.image.original_filename}</strong></div><div className="metadata-item"><span>File size</span><strong>{formatFileSize(investigation.image.file_size)}</strong></div><div className="metadata-item"><span>Dimensions</span><strong>{investigation.image.width.toLocaleString()} × {investigation.image.height.toLocaleString()} px</strong></div><div className="metadata-item"><span>Image format</span><strong>{investigation.image.image_format}</strong></div><div className="metadata-item"><span>MIME type</span><strong>{investigation.image.mime_type}</strong></div><div className="metadata-footnote">Original bytes are preserved. Metadata is extracted only when analysis is run.</div></div></div></section>

            <section className="analysis-section" aria-labelledby="analysis-title">
              <div className="analysis-heading"><div><span className="eyebrow">LOCAL FORENSIC REVIEW</span><h2 id="analysis-title">Basic metadata analysis</h2><p>Inspects the stored original locally. Metadata alone cannot establish image authenticity.</p></div><button className="primary-action analysis-action" type="button" onClick={() => void runAnalysis()} disabled={analysisLoading || analysisLookupLoading}><span>{analysisLoading ? <span className="button-spinner" /> : "⌕"}</span>{analysisLoading ? "Analyzing original…" : analysis ? "Run analysis again" : "Run Basic Analysis"}</button></div>
              {analysisLookupLoading && <div className="analysis-state" role="status"><span className="button-spinner" />Checking for a saved report…</div>}
              {analysisLookupError && <div className="analysis-error" role="alert"><strong>Saved report unavailable.</strong> {analysisLookupError}</div>}
              {analysisError && <div className="analysis-error" role="alert"><strong>Analysis request failed.</strong> {analysisError}</div>}
              {!analysisLookupLoading && !analysis && !analysisError && !analysisLookupError && <div className="analysis-empty"><span className="empty-analysis-icon">⌁</span><div><strong>Analysis has not been run</strong><p>Run a basic inspection to calculate the file hash and review image properties and available metadata.</p></div></div>}
              {analysisLoading && <div className="analysis-progress" role="status"><span className="button-spinner" />Reading the original file and extracting metadata locally…</div>}
              {analysis?.status === "failed" && <div className="analysis-failed" role="alert"><span>!</span><div><strong>The last analysis did not complete.</strong><p>{analysis.error || "The stored original could not be analyzed."}</p><small>The original upload remains unchanged. You can retry the analysis.</small></div></div>}
              {analysis?.status === "completed" && analysis.metadata && analysis.signature && <div className="analysis-report">
                <div className="report-status-line"><span className="completed-status"><i />ANALYSIS COMPLETE</span><span>Run {formatDate(analysis.analyzed_at)}</span><code>{analysis.analysis_type}</code></div>

                <section className="report-card integrity-card"><div className="report-card-heading"><div><span className="eyebrow">FILE INTEGRITY</span><h3>Exact file fingerprint</h3></div><span className="integrity-mark">SHA-256</span></div><p className="hash-explanation">This hash was calculated from the exact stored original bytes. Matching hashes identify byte-identical files; a hash does not prove image authenticity.</p><div className="hash-row"><code>{analysis.sha256}</code><button type="button" className="copy-hash-button" onClick={() => void copyHash()} aria-label="Copy SHA-256 hash">{hashCopied ? "Copied" : "Copy hash"}</button></div><div className="signature-grid"><div className="signature-cell"><span>Detected signature</span><strong>{analysis.signature.detected_signature || "Unrecognized"}</strong><small>{analysis.signature.signature_hex || "No signature bytes"}</small></div><div className="signature-cell"><span>Decoded format</span><strong>{analysis.signature.decoded_format}</strong><small>Image decoder result</small></div><div className="signature-cell"><span>File extension</span><strong>{analysis.signature.file_extension}</strong><small className={analysis.signature.extension_matches_format ? "match-label" : "mismatch-label"}>{analysis.signature.extension_matches_format ? "Matches decoded format" : "Does not match decoded format"}</small></div><div className="signature-cell"><span>Declared MIME type</span><strong>{analysis.signature.declared_mime_type}</strong><small className={analysis.signature.mime_matches_format ? "match-label" : "mismatch-label"}>{analysis.signature.mime_matches_format ? "Matches decoded format" : "Does not match decoded format"}</small></div></div></section>

                <div className="report-section-title"><div><span className="eyebrow">EXTRACTED DATA</span><h3>Image metadata</h3></div><span>Values are read from the uploaded original</span></div>
                {!analysis.metadata.exif.present && !analysis.metadata.other.software && !analysis.metadata.other.description && !analysis.metadata.other.comment && !analysis.metadata.other.xmp_present && !analysis.metadata.image.icc_profile_present && Object.keys(analysis.metadata.other.png_text).length === 0 && <div className="no-metadata-state">No optional metadata was available. Basic decoded image properties are still listed below; metadata absence is common and is not, by itself, suspicious.</div>}
                <div className="metadata-disclosures">
                  <details className="metadata-disclosure" open><summary><span>Image properties</span><small>{analysis.metadata.image.width} × {analysis.metadata.image.height} · {analysis.metadata.image.color_mode}</small></summary><div className="metadata-grid"><div className="report-meta-item"><span>Decoded format</span><strong>{analysis.metadata.image.decoded_format}</strong></div><div className="report-meta-item"><span>Dimensions</span><strong>{analysis.metadata.image.width.toLocaleString()} × {analysis.metadata.image.height.toLocaleString()} px</strong></div><div className="report-meta-item"><span>Aspect ratio</span><strong>{analysis.metadata.image.aspect_ratio.toFixed(4).replace(/0+$/, "").replace(/\.$/, "")}:1</strong></div><div className="report-meta-item"><span>Color mode / channels</span><strong>{analysis.metadata.image.color_mode} / {analysis.metadata.image.channels}</strong></div><div className="report-meta-item"><span>Alpha or transparency</span><strong>{analysis.metadata.image.has_alpha_channel ? "Present" : "Not present"}</strong></div><div className="report-meta-item"><span>Frames</span><strong>{analysis.metadata.image.frame_count}{analysis.metadata.image.has_multiple_frames ? " (multiple)" : ""}</strong></div><div className="report-meta-item"><span>File size</span><strong>{formatFileSize(analysis.metadata.image.file_size)}</strong></div><div className="report-meta-item"><span>ICC color profile</span><strong>{analysis.metadata.image.icc_profile_present ? "Present" : "Not present"}</strong></div></div></details>
                  <details className="metadata-disclosure"><summary><span>Camera & capture</span><small>{analysis.metadata.exif.present ? "EXIF available" : "No EXIF found"}</small></summary><div className="metadata-grid">{[["Camera make", analysis.metadata.exif.camera_make], ["Camera model", analysis.metadata.exif.camera_model], ["Lens", analysis.metadata.exif.lens_model], ["Captured at", analysis.metadata.exif.captured_at], ["Exposure time", analysis.metadata.exif.exposure_time], ["Aperture", analysis.metadata.exif.aperture], ["ISO", analysis.metadata.exif.iso], ["Focal length", analysis.metadata.exif.focal_length], ["Orientation", analysis.metadata.exif.orientation]].map(([label, value]) => <div className="report-meta-item" key={label}><span>{label}</span><strong>{value || "Not present"}</strong></div>)}</div>{analysis.metadata.exif.additional_fields && Object.keys(analysis.metadata.exif.additional_fields).length > 0 && <details className="additional-metadata"><summary>Other readable EXIF fields ({Object.keys(analysis.metadata.exif.additional_fields).length})</summary><div className="metadata-grid">{Object.entries(analysis.metadata.exif.additional_fields).map(([label, value]) => <div className="report-meta-item" key={label}><span>{label}</span><strong>{value}</strong></div>)}</div></details>}{analysis.metadata.exif.gps_present && <details className="gps-disclosure"><summary>Location metadata detected · inspect sensitive details</summary><p>GPS values can reveal where an image was captured. They are hidden until you open this section and are not shown elsewhere in the report.</p>{analysis.metadata.exif.gps_details?.latitude != null && analysis.metadata.exif.gps_details?.longitude != null ? <div className="gps-coordinates"><span>Latitude</span><strong>{analysis.metadata.exif.gps_details.latitude.toFixed(6)}</strong><span>Longitude</span><strong>{analysis.metadata.exif.gps_details.longitude.toFixed(6)}</strong>{analysis.metadata.exif.gps_details.altitude_meters != null && <><span>Altitude</span><strong>{analysis.metadata.exif.gps_details.altitude_meters.toFixed(1)} m</strong></>}</div> : <small>Location fields are present, but readable coordinates were not available.</small>}</details>}</details>
                  <details className="metadata-disclosure"><summary><span>Software & embedded text</span><small>{analysis.metadata.other.software || (analysis.metadata.other.xmp_present ? "XMP present" : "Metadata fields")}</small></summary><div className="metadata-grid">{[["Software", analysis.metadata.other.software], ["Description", analysis.metadata.other.description], ["Comment", analysis.metadata.other.comment], ["XMP packet", analysis.metadata.other.xmp_present ? "Present" : "Not present"]].map(([label, value]) => <div className="report-meta-item" key={label}><span>{label}</span><strong>{value || "Not present"}</strong></div>)}</div>{Object.keys(analysis.metadata.other.png_text).length > 0 && <details className="additional-metadata"><summary>PNG text chunks ({Object.keys(analysis.metadata.other.png_text).length})</summary><div className="metadata-grid">{Object.entries(analysis.metadata.other.png_text).map(([label, value]) => <div className="report-meta-item" key={label}><span>{label}</span><strong>{value}</strong></div>)}</div></details>}{Object.keys(analysis.metadata.other.xmp_fields).length > 0 && <details className="additional-metadata"><summary>Readable XMP fields ({Object.keys(analysis.metadata.other.xmp_fields).length})</summary><div className="metadata-grid">{Object.entries(analysis.metadata.other.xmp_fields).map(([label, value]) => <div className="report-meta-item" key={label}><span>{label}</span><strong>{value}</strong></div>)}</div></details>}</details>
                </div>

                <div className="observations-heading"><div><span className="eyebrow">BASIC CHECKS</span><h3>Forensic observations</h3></div><span>{analysis.observations.length} observations</span></div>
                {analysis.observations.length ? <ul className="observation-list">{analysis.observations.map((observation, index) => <li className="observation-card" key={`${observation.title}-${index}`}><span className={`observation-symbol ${observation.category}`}>{observation.category === "format_inconsistency" ? "!" : observation.category === "requires_review" ? "◇" : "i"}</span><div><strong>{observation.title}</strong><p>{observation.explanation}</p></div><span className={`observation-category ${observation.category}`}>{observation.category.replaceAll("_", " ")}</span></li>)}</ul> : <div className="no-metadata-state">No metadata or observations were available for this image.</div>}
                <p className="report-limitation">These checks describe file properties and metadata only. They do not determine whether an image is authentic or manipulated.</p>
              </div>}
            </section>

            <section className="analysis-section ai-detection-section" aria-labelledby="ai-detection-title">
              <div className="analysis-heading"><div><span className="eyebrow">LOCAL MODEL INFERENCE</span><h2 id="ai-detection-title">AI-generated image detection</h2><p>Smaug analyzes the preserved original locally. Its score is a model output, not proof of image origin.</p></div><button className="primary-action analysis-action" type="button" onClick={() => void runAIDetection()} disabled={aiDetectionLoading || aiDetectionLookupLoading}><span>{aiDetectionLoading ? <span className="button-spinner" /> : "✳"}</span>{aiDetectionLoading ? "Running local model…" : aiDetection ? "Run detection again" : "Run AI Image Detection"}</button></div>
              {aiDetectionLookupLoading && <div className="analysis-state" role="status"><span className="button-spinner" />Checking for a saved model result…</div>}
              {aiDetectionError && <div className="analysis-error" role="alert"><strong>AI detection request failed.</strong> {aiDetectionError}</div>}
              {!aiDetectionLookupLoading && !aiDetection && !aiDetectionError && <div className="analysis-empty"><span className="empty-analysis-icon">✳</span><div><strong>AI detection has not been run</strong><p>Run the local pretrained model to receive a prediction and model score for this image.</p></div></div>}
              {aiDetectionLoading && <div className="analysis-progress" role="status"><span className="button-spinner" />Loading the detector if needed, then analyzing the unchanged original locally…</div>}
              {aiDetection && <div className="ai-detection-report">
                <div className="report-status-line"><span className={aiDetection.status === "completed" ? "completed-status" : "detection-unavailable-status"}><i />{aiDetection.status === "completed" ? "MODEL ANALYSIS COMPLETE" : aiDetection.status === "unavailable" ? "MODEL UNAVAILABLE" : "ANALYSIS FAILED"}</span><span>{formatDate(aiDetection.analyzed_at)}</span><code>{aiDetection.analysis_type}</code></div>
                {aiDetection.status === "completed" ? <>
                  <div className={`ai-prediction-card ${aiDetection.predicted_class || "inconclusive"}`}>
                    <div><span className="eyebrow">MODEL PREDICTION</span><h3>{aiDetection.predicted_class === "ai_generated" ? "Likely AI-generated" : aiDetection.predicted_class === "photographic" ? "Likely photographic" : "Inconclusive"}</h3><p>This is a prediction from one detector and should be reviewed alongside other evidence.</p></div>
                    <div className="ai-score-pair">{aiDetection.ai_generated_score !== null && <div><span>AI-generated model score</span><strong>{(aiDetection.ai_generated_score * 100).toFixed(1)}%</strong></div>}{aiDetection.photographic_score !== null && <div><span>Photographic model score</span><strong>{(aiDetection.photographic_score * 100).toFixed(1)}%</strong></div>}</div>
                  </div>
                  <div className="ai-model-details"><div><span>Model</span><strong>{aiDetection.model_id}</strong></div><div><span>Revision</span><strong title={aiDetection.model_revision || undefined}>{aiDetection.model_revision?.slice(0, 12) || "Not reported"}</strong></div><div><span>Decision threshold</span><strong>{(aiDetection.decision_threshold * 100).toFixed(0)}% model score</strong></div><div><span>Inference duration</span><strong>{aiDetection.inference_duration_ms === null ? "Not reported" : `${(aiDetection.inference_duration_ms / 1000).toFixed(1)} s`}</strong></div></div>
                  <p className="ai-score-note">Scores represent the model’s output and are not calibrated probabilities that establish an image’s origin. Scores within ±{(aiDetection.inconclusive_margin * 100).toFixed(0)} points of the decision threshold are shown as inconclusive.</p>
                </> : <div className="analysis-failed" role="status"><span>!</span><div><strong>{aiDetection.status === "unavailable" ? "The local AI detector is not ready." : "The last model analysis did not complete."}</strong><p>{aiDetection.error || "The detector reported no additional detail."}</p><small>The original remains unchanged. Install and cache the optional local model weights, then retry.</small></div></div>}
                <div className="ai-limitations"><strong>Model limitations</strong><p>AI detectors can produce false positives and false negatives. New generators, image editing, compression, and distribution shifts can affect results. This score is evidence for review, not a verification of authenticity.</p></div>
              </div>}
            </section>

            <section className="analysis-section" aria-labelledby="manipulation-title">
              <div className="analysis-heading"><div><span className="eyebrow">CLASSICAL FORENSIC INDICATORS</span><h2 id="manipulation-title">Image manipulation detection</h2><p>Image-level indicators from recompression residuals, local noise consistency, and repeated blocks. These are not probabilities.</p></div><button className="primary-action analysis-action" type="button" disabled={manipulationLoading || manipulationLookupLoading} onClick={() => void runManipulationDetection()}><span>{manipulationLoading ? <span className="button-spinner" /> : "◌"}</span>{manipulationLoading ? "Analyzing original…" : manipulation ? "Run detection again" : "Run Manipulation Detection"}</button></div>
              {manipulationLookupLoading && <div className="analysis-state" role="status"><span className="button-spinner" />Checking for a saved report…</div>}
              {manipulationError && <div className="analysis-error" role="alert"><strong>Manipulation detection issue.</strong> {manipulationError}</div>}
              {!manipulationLookupLoading && !manipulation && !manipulationError && <div className="analysis-empty"><span className="empty-analysis-icon">◌</span><div><strong>Detection has not been run</strong><p>Run quantitative image-level checks on the preserved original.</p></div></div>}
              {manipulation && <div className="ai-detection-report"><div className="report-status-line"><span className="completed-status"><i />ANALYSIS COMPLETE</span><span>{formatDate(manipulation.analyzed_at)} · {manipulation.inference_duration_ms.toFixed(1)} ms</span><code>{manipulation.method_version}</code></div>
                <div className={`ai-prediction-card ${manipulation.assessment}`}><div><span className="eyebrow">FORENSIC INDICATOR</span><h3>{manipulation.assessment.replaceAll("_", " ")}</h3><p>Composite indicator score: {manipulation.composite_indicator_score.toFixed(3)} · {manipulation.score_kind}</p></div></div>
                <div className="ai-model-details">{[["ELA recompression", manipulation.ela_metrics], ["Local noise consistency", manipulation.noise_consistency_metrics], ["Copy-move block check", manipulation.copy_move_metrics]].map(([title, metrics]) => <div key={String(title)}><span>{String(title)}</span>{Object.entries(metrics as Record<string, string | number>).map(([key, value]) => <strong key={key}>{key.replaceAll("_", " ")}: {String(value)}</strong>)}</div>)}</div>
                {[["Measured findings", manipulation.findings], ["Format caveats", manipulation.format_caveats], ["Limitations", manipulation.limitations]].map(([title, items]) => <div className="ai-limitations" key={String(title)}><strong>{String(title)}</strong><ul>{(items as string[]).map((item) => <li key={item}>{item}</li>)}</ul></div>)}
              </div>}
            </section>

            <section className="analysis-section" aria-labelledby="localization-title">
              <div className="analysis-heading"><div><span className="eyebrow">SPATIAL FORENSIC REVIEW</span><h2 id="localization-title">Forgery localization &amp; heatmap viewer</h2><p>Maps measured recompression and local noise residuals onto image coordinates; highlighted signal is a review cue, not proof of editing.</p></div><button className="primary-action analysis-action" type="button" disabled={localizationLoading || localizationLookupLoading} onClick={() => void runLocalization()}><span>{localizationLoading ? <span className="button-spinner" /> : "⌗"}</span>{localizationLoading ? "Mapping residuals…" : localization ? "Run localization again" : "Run Forgery Localization"}</button></div>
              {localizationLookupLoading && <div className="analysis-state" role="status"><span className="button-spinner" />Checking for a saved heatmap…</div>}
              {localizationError && <div className="analysis-error" role="alert"><strong>Localization request failed.</strong> {localizationError}</div>}
              {!localizationLookupLoading && !localization && !localizationError && <div className="analysis-empty"><span className="empty-analysis-icon">⌗</span><div><strong>Localization has not been run</strong><p>Generate a data-driven spatial residual map from the unchanged original.</p></div></div>}
              {localizationLoading && <div className="analysis-progress" role="status"><span className="button-spinner" />Computing local residual statistics and saving a derived heatmap…</div>}
              {localization && <div className="ai-detection-report">
                <div className="report-status-line"><span className={localization.has_significant_localization ? "detection-unavailable-status" : "completed-status"}><i />{localization.has_significant_localization ? "CONCENTRATED SIGNAL FOUND" : "LOW / DIFFUSE SIGNAL"}</span><span>{formatDate(localization.analysis_timestamp)} · {localization.duration_ms.toFixed(1)} ms</span><code>{localization.analysis_type}</code></div>
                <div className="localization-controls" role="group" aria-label="Heatmap display mode">{([["overlay", "Overlay"], ["heatmap", "Heatmap"], ["side-by-side", "Side-by-side"]] as const).map(([value,label]) => <button type="button" key={value} className="copy-hash-button" aria-pressed={localizationView === value} onClick={() => setLocalizationView(value)}>{label}</button>)}</div>
                {localizationView === "side-by-side" ? <div className="image-overview-layout"><div><strong>Original</strong><div className="detail-image-frame"><Image src={investigationImageUrl(investigation.id)} alt="Preserved original image" fill unoptimized sizes="(max-width: 800px) 100vw, 45vw" /></div></div><div><strong>Residual heatmap</strong><div className="detail-image-frame"><Image src={forgeryHeatmapUrl(investigation.id)} alt="Spatial forensic residual heatmap" fill unoptimized sizes="(max-width: 800px) 100vw, 45vw" /></div></div></div> : <div className="detail-image-frame localization-viewer">{localizationView === "heatmap" ? <Image src={forgeryHeatmapUrl(investigation.id)} alt="Spatial forensic residual heatmap" fill unoptimized sizes="(max-width: 800px) 100vw, 80vw" /> : <><Image src={investigationImageUrl(investigation.id)} alt="Preserved original with forensic heatmap overlay" fill unoptimized sizes="(max-width: 800px) 100vw, 80vw" /><Image src={forgeryHeatmapUrl(investigation.id)} alt="Heatmap overlay of spatial residual intensity" fill unoptimized sizes="(max-width: 800px) 100vw, 80vw" style={{ opacity: heatmapOpacity / 100 }} /></>}</div>}
                {localizationView === "overlay" && <label className="localization-opacity">Heatmap opacity <input type="range" min="10" max="100" value={heatmapOpacity} onChange={(event) => setHeatmapOpacity(Number(event.target.value))} />{heatmapOpacity}%</label>}
                <div className="localization-legend"><span>Low anomaly</span><i aria-hidden="true" /><span>Elevated anomaly</span></div>
                <p className="ai-score-note">Green → yellow → red represents normalized robust deviations in Q90 JPEG residual means and local high-pass residual variance on a 32px grid. Low-signal cells are transparent. {localization.source_format !== "JPEG" ? `The source is ${localization.source_format}; ELA reflects a controlled JPEG conversion, not past compression.` : "JPEG history and quality affect ELA values."}</p>
                {!localization.has_significant_localization && <div className="no-metadata-state">No concentrated, high-signal regions stood out under this method. A uniform or diffuse map is inconclusive, not evidence that the image is authentic.</div>}
                {localization.detected_regions.length > 0 && <div className="observations-heading"><div><span className="eyebrow">TOP ANOMALY REGIONS</span><h3>Measured signal clusters</h3></div><span>{localization.detected_regions.length} regions</span></div>}
                {localization.detected_regions.map((region, index) => <div className="signature-cell" key={`${region.x}-${region.y}-${index}`}><strong>Region {index + 1} · {region.signal_type}</strong><small>x {region.x}, y {region.y} · {region.width} × {region.height}px · relative intensity {(region.relative_intensity * 100).toFixed(0)}%</small></div>)}
                <div className="ai-limitations"><strong>Findings</strong><ul>{localization.findings.map((finding) => <li key={finding}>{finding}</li>)}</ul></div>
                <div className="ai-limitations"><strong>Limitations &amp; edge-artifact warnings</strong><ul>{localization.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul></div>
              </div>}
            </section>

            <section className="analysis-section" aria-labelledby="steganalysis-title">
              <div className="analysis-heading"><div><span className="eyebrow">STRUCTURAL &amp; STATISTICAL REVIEW</span><h2 id="steganalysis-title">Steganalysis &amp; hidden data investigation</h2><p>Checks container boundaries and statistical indicators in decoded spatial LSBs. It does not decode or claim to find hidden messages.</p></div><button className="primary-action analysis-action" type="button" disabled={steganalysisLoading || steganalysisLookupLoading} onClick={() => void runSteganalysis()}><span>{steganalysisLoading ? <span className="button-spinner" /> : "◇"}</span>{steganalysisLoading ? "Inspecting image…" : steganalysis ? "Run steganalysis again" : "Run Steganalysis"}</button></div>
              {steganalysisLookupLoading && <div className="analysis-state" role="status"><span className="button-spinner" />Checking for a saved steganalysis report…</div>}
              {steganalysisError && <div className="analysis-error" role="alert"><strong>Steganalysis request failed.</strong> {steganalysisError}</div>}
              {!steganalysisLookupLoading && !steganalysis && !steganalysisError && <div className="analysis-empty"><span className="empty-analysis-icon">◇</span><div><strong>Steganalysis has not been run</strong><p>Inspect the original file structure and lossless spatial bit statistics locally.</p></div></div>}
              {steganalysisLoading && <div className="analysis-progress" role="status"><span className="button-spinner" />Reading container boundaries and calculating statistical indicators from the unchanged original…</div>}
              {steganalysis && <div className="ai-detection-report">
                <div className="report-status-line"><span className={steganalysis.assessment === "elevated_stego_indicators" ? "detection-unavailable-status" : "completed-status"}><i />{steganalysis.assessment.replaceAll("_", " ")}</span><span>{formatDate(steganalysis.analysis_timestamp)} · {steganalysis.duration_ms.toFixed(1)} ms</span><code>{steganalysis.method_version}</code></div>
                <div className={`ai-prediction-card ${steganalysis.assessment}`}><div><span className="eyebrow">STATISTICAL INDICATOR</span><h3>{steganalysis.assessment === "elevated_stego_indicators" ? "Elevated indicators for review" : steganalysis.assessment === "inconclusive" ? "Inconclusive" : "No strong indicators observed"}</h3><p>{steganalysis.score_kind} · {(steganalysis.composite_indicator_score * 100).toFixed(1)} / 100 indicator points</p></div></div>
                {Boolean(steganalysis.format_context.lossy_compression) && <div className="analysis-error" role="note"><strong>Lossy format caveat.</strong> Spatial LSB statistics are limited by JPEG/lossy WebP compression and were excluded from the assessment score. Structural checks remain available.</div>}
                <div className="ai-model-details"><div><span>File structure &amp; trailing data</span><strong>End marker: {String(steganalysis.structural_metrics.eof_marker || "container boundary")}</strong><strong>Marker found: {String(steganalysis.structural_metrics.eof_marker_found)}</strong><strong>Trailing bytes: {String(steganalysis.structural_metrics.trailing_bytes ?? 0)}</strong><strong>Trailing entropy: {String(steganalysis.structural_metrics.trailing_entropy_bits_per_byte ?? "not present")}</strong><strong>Structural flags: {Array.isArray(steganalysis.structural_metrics.structural_flags) && steganalysis.structural_metrics.structural_flags.length ? (steganalysis.structural_metrics.structural_flags as string[]).join(", ") : "None reported"}</strong><strong>Unknown chunks: {Array.isArray(steganalysis.structural_metrics.unknown_chunks) && steganalysis.structural_metrics.unknown_chunks.length ? (steganalysis.structural_metrics.unknown_chunks as string[]).join(", ") : "None reported"}</strong></div>
                  <div><span>LSB statistical indicators</span><strong>Pair-of-values χ²: {String(steganalysis.lsb_statistics.pair_of_values_chi_square)}</strong><strong>PoV p-value: {String(steganalysis.lsb_statistics.pair_of_values_p_value)}</strong><strong>LSB entropy: {String(steganalysis.lsb_statistics.lsb_plane_shannon_entropy_bits)} bits</strong><strong>LSB one ratio: {String(steganalysis.lsb_statistics.lsb_one_ratio)}</strong><strong>LSB spatial transitions: {String(steganalysis.lsb_statistics.lsb_spatial_transition_rate)}</strong><strong>LSB neighbor correlation: {String(steganalysis.lsb_statistics.lsb_neighbor_correlation)}</strong><strong>Upper-plane transitions: {String(steganalysis.lsb_statistics.upper_bit_plane_transition_rate)}</strong><strong>Upper-plane neighbor correlation: {String(steganalysis.lsb_statistics.upper_bit_neighbor_correlation)}</strong></div>
                </div>
                <div className="ai-limitations"><strong>Measured findings</strong><ul>{steganalysis.findings.map((finding) => <li key={finding}>{finding}</li>)}</ul></div>
                <div className="ai-limitations"><strong>Forensic limitations</strong><ul>{steganalysis.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul></div>
              </div>}
            </section>

            <section className="analysis-section future-analysis"><div className="analysis-heading"><div><span className="eyebrow">PLANNED CAPABILITIES</span><h2>Future forensic analysis</h2><p>These capabilities are not part of the current basic report.</p></div><span className="not-analyzed-badge"><i />NOT AVAILABLE</span></div><div className="capability-grid">{plannedCapabilities.map((capability) => <article className="capability-card" key={capability.number}><div className="capability-top"><span>{capability.number}</span><span className="capability-icon">{capability.icon}</span></div><h3>{capability.title}</h3><p>{capability.detail}</p><span className="coming-soon">COMING IN A FUTURE PHASE</span></article>)}</div></section>
          </>}
          <footer className="footer"><span>TRACEVEIL <span className="footer-version">FOUNDATION PREVIEW</span></span><span>Digital evidence deserves a closer look.</span></footer>
        </div>
      </section>
    </main>
  );
}

function InvestigationRoute() {
  const params = useParams<{ id: string }>();
  return <InvestigationWorkspacePageContent key={params.id} id={params.id} />;
}

export default function InvestigationWorkspacePage() {
  return <Suspense fallback={<main className="detail-loading"><span className="button-spinner" />Loading investigation…</main>}><InvestigationRoute /></Suspense>;
}
