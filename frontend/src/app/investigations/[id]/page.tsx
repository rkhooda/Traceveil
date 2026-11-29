"use client";

import Image from "next/image";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import {
  analyzeInvestigation, AnalysisReport, AIDetectionReport, detectAIImage, formatDate, formatFileSize,
  getAIDetection, getInvestigation, getInvestigationAnalysis, Investigation, investigationImageUrl,
  ManipulationReport, detectManipulation, getManipulationDetection, LocalizationReport,
  detectForgeryLocalization, getForgeryLocalization, forgeryHeatmapUrl, SteganalysisReport,
  runSteganalysis as requestSteganalysis, getSteganalysis, InvestigationSummary, analyzeAll,
  getInvestigationSummary, downloadInvestigationReport,
} from "@/lib/api";
import ThemeToggle from "@/components/ThemeToggle";

type View = "overlay" | "heatmap" | "side-by-side";

function postureText(profile?: string) {
  switch (profile) {
    case "no_elevated_indicators_observed": return { title: "No strong warning signs found", detail: "This does not prove the image is genuine. It means these checks found no strong signs to highlight." };
    case "localized_or_statistical_anomalies_detected": return { title: "Some signs need a closer look", detail: "One check found a signal worth reviewing. Open that check below for details." };
    case "multiple_elevated_indicators": return { title: "Several signs need a closer look", detail: "More than one check found a signal. Review the results and the original image together." };
    default: return { title: "The check is incomplete or unclear", detail: "Some checks have not run, could not run, or did not produce a clear result." };
  }
}

function simpleFinding(module: string, summary: InvestigationSummary | null, basic: AnalysisReport | null, ai: AIDetectionReport | null, manipulation: ManipulationReport | null, localization: LocalizationReport | null, steganalysis: SteganalysisReport | null) {
  const status = summary?.module_statuses[module] || "pending";
  if (status === "pending") return { label: "Not checked", tone: "pending" };
  if (status === "unavailable") return { label: "Unavailable", tone: "unclear" };
  if (status === "failed") return { label: "Check failed", tone: "unclear" };
  if (module === "basic_forensics") return { label: basic?.status === "completed" ? "File details ready" : "Check failed", tone: basic?.status === "completed" ? "done" : "unclear" };
  if (module === "ai_detection") {
    if (!ai || ai.status !== "completed" || ai.predicted_class === "inconclusive") return { label: "Could not tell", tone: "unclear" };
    return ai.predicted_class === "ai_generated" ? { label: "Possible AI signs found", tone: "found" } : { label: "No strong AI signs found", tone: "done" };
  }
  if (module === "manipulation_detection") {
    if (!manipulation || manipulation.assessment === "inconclusive") return { label: "Could not tell", tone: "unclear" };
    return manipulation.assessment === "elevated_manipulation_indicators" ? { label: "Possible editing signs found", tone: "found" } : { label: "No strong editing signs found", tone: "done" };
  }
  if (module === "forgery_localization") return localization?.has_significant_localization ? { label: "Unusual areas found", tone: "found" } : { label: "No clear unusual areas", tone: "done" };
  if (!steganalysis || steganalysis.assessment === "inconclusive") return { label: "Could not tell", tone: "unclear" };
  return steganalysis.assessment === "elevated_stego_indicators" ? { label: "Possible hidden-data signs", tone: "found" } : { label: "No strong hidden-data signs", tone: "done" };
}

function InvestigationWorkspace({ id }: { id: string }) {
  const [investigation, setInvestigation] = useState<Investigation | null>(null);
  const [summary, setSummary] = useState<InvestigationSummary | null>(null);
  const [basic, setBasic] = useState<AnalysisReport | null>(null);
  const [ai, setAi] = useState<AIDetectionReport | null>(null);
  const [manipulation, setManipulation] = useState<ManipulationReport | null>(null);
  const [localization, setLocalization] = useState<LocalizationReport | null>(null);
  const [steganalysis, setSteganalysis] = useState<SteganalysisReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeRun, setActiveRun] = useState("");
  const [error, setError] = useState("");
  const [view, setView] = useState<View>("overlay");
  const [opacity, setOpacity] = useState(60);

  const refreshReports = useCallback(async () => {
    const [savedSummary, savedBasic, savedAi, savedManipulation, savedLocalization, savedSteganalysis] = await Promise.all([
      getInvestigationSummary(id), getInvestigationAnalysis(id), getAIDetection(id), getManipulationDetection(id), getForgeryLocalization(id), getSteganalysis(id),
    ]);
    setSummary(savedSummary); setBasic(savedBasic); setAi(savedAi); setManipulation(savedManipulation); setLocalization(savedLocalization); setSteganalysis(savedSteganalysis);
  }, [id]);

  useEffect(() => {
    let active = true;
    getInvestigation(id).then((value) => { if (active) setInvestigation(value); })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "This investigation could not be opened."); })
      .finally(() => { if (active) setLoading(false); });
    refreshReports().catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Saved results could not be loaded."); });
    return () => { active = false; };
  }, [id, refreshReports]);

  async function runFull() {
    if (activeRun) return;
    setActiveRun("all"); setError("");
    try { await analyzeAll(id); await refreshReports(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "The image could not be checked. Try again."); }
    finally { setActiveRun(""); }
  }

  async function runOne(key: string) {
    if (activeRun) return;
    setActiveRun(key); setError("");
    try {
      if (key === "basic_forensics") setBasic(await analyzeInvestigation(id));
      else if (key === "ai_detection") setAi(await detectAIImage(id));
      else if (key === "manipulation_detection") setManipulation(await detectManipulation(id));
      else if (key === "forgery_localization") setLocalization(await detectForgeryLocalization(id));
      else setSteganalysis(await requestSteganalysis(id));
      await refreshReports();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "This check could not be completed. Try again.");
      try { await refreshReports(); } catch { /* Keep the request error visible. */ }
    } finally { setActiveRun(""); }
  }

  if (loading) return <main className="simple-loading" role="status">Opening investigation…</main>;
  if (!investigation) return <main className="simple-loading"><p>{error || "Investigation not found."}</p><Link className="secondary-action" href="/">Back to your images</Link></main>;

  const posture = postureText(summary?.overall_risk_profile);
  const modules = [
    { key: "basic_forensics", title: "File details", intro: "Checks the file type, image size, and saved image information.", run: "Check file details" },
    { key: "ai_detection", title: "AI-created image", intro: "Looks for patterns often found in AI-created images.", run: "Check for AI signs" },
    { key: "manipulation_detection", title: "Editing signs", intro: "Looks for unusual changes in image quality or repeated areas.", run: "Check for editing signs" },
    { key: "forgery_localization", title: "Unusual areas", intro: "Shows areas with image patterns that stand out from the rest.", run: "Check unusual areas" },
    { key: "steganalysis", title: "Hidden data", intro: "Checks for unusual file data and image bit patterns.", run: "Check for hidden data" },
  ];

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <Link className="brand" href="/"><span className="brand-mark"><span /><span /><span /><span /></span><span>traceveil</span></Link>
        <nav className="nav-links main-navigation" aria-label="Main navigation"><Link className="nav-link" href="/">Overview</Link><Link className="nav-link active" href="/#recent">Investigations</Link></nav>
        <div className="sidebar-bottom"><Link className="primary-action sidebar-action" href="/investigations/new">＋ New investigation</Link><p className="sidebar-note">Private image checks. Your originals stay on this device.</p></div>
      </aside>
      <section className="main-panel">
        <header className="topbar"><div className="breadcrumb"><Link href="/">Your images</Link><span>/</span><span>Investigation</span></div><div className="topbar-right"><span className="local-label"><i />Local workspace</span><ThemeToggle /></div></header>
        <div className="content investigation-content">
          <Link href="/" className="back-link">← Your images</Link>
          <div className="investigation-heading"><div><div className="eyebrow">IMAGE INVESTIGATION</div><h1 title={investigation.image.original_filename}>{investigation.image.original_filename}</h1><p>{investigation.image.image_format} · {formatFileSize(investigation.image.file_size)} · {investigation.image.width.toLocaleString()} × {investigation.image.height.toLocaleString()} pixels</p></div><button className="primary-action full-run-button" type="button" disabled={Boolean(activeRun)} onClick={() => void runFull()}>{activeRun === "all" ? <><span className="button-spinner" /> Checking image…</> : "Check everything"}</button></div>

          <section className={`simple-summary ${summary?.overall_risk_profile || "incomplete_or_inconclusive"}`} aria-live="polite">
            <div className="summary-icon" aria-hidden="true">{summary?.overall_risk_profile === "no_elevated_indicators_observed" ? "✓" : summary?.overall_risk_profile === "incomplete_or_inconclusive" ? "…" : "!"}</div>
            <div className="summary-copy"><span className="eyebrow">IMAGE CHECK SUMMARY</span><h2>{posture.title}</h2><p>{posture.detail}</p></div>
            <div className="summary-actions"><button className="secondary-action" type="button" onClick={() => downloadInvestigationReport(id)}>Download report</button><button className="quiet-button print-action" type="button" onClick={() => window.print()}>Print</button></div>
          </section>

          {error && <div className="simple-error" role="alert">{error}</div>}
          {activeRun === "all" && <p className="run-note" role="status">Checking each part of the image. One unavailable check will not stop the others.</p>}

          <section className="module-status-strip" aria-label="Check progress">{modules.map((module) => {
            const result = simpleFinding(module.key, summary, basic, ai, manipulation, localization, steganalysis);
            return <span className={`status-chip ${result.tone}`} key={module.key}><i />{module.title}: {result.label}</span>;
          })}</section>

          <section className="simple-checks" aria-labelledby="checks-title"><div className="section-heading"><div><div className="eyebrow">FIVE INDEPENDENT CHECKS</div><h2 id="checks-title">What we checked</h2></div><small>Results can be run again at any time.</small></div>
            {modules.map((module) => {
              const result = simpleFinding(module.key, summary, basic, ai, manipulation, localization, steganalysis);
              const isRunning = activeRun === module.key;
              return <article className="check-card" key={module.key}>
                <div className="check-card-main"><div className="check-copy"><h3>{module.title}</h3><p>{module.intro}</p><span className={`check-result ${result.tone}`}><i />{result.label}</span></div><button className="secondary-action check-button" type="button" disabled={Boolean(activeRun)} onClick={() => void runOne(module.key)}>{isRunning ? <><span className="button-spinner" /> Checking…</> : result.tone === "pending" ? module.run : "Check again"}</button></div>
                {module.key === "basic_forensics" && basic?.status === "completed" && <details className="plain-details"><summary>See file details</summary><p>File fingerprint (SHA-256): <code>{basic.sha256 || "Not available"}</code></p><p>File type check: {basic.signature?.signature_matches_format ? "File extension and image content match." : "The file extension and image content do not fully match."}</p>{basic.metadata?.other.software && <p>Saved software information: {basic.metadata.other.software}</p>}</details>}
                {module.key === "ai_detection" && ai?.status === "completed" && <details className="plain-details"><summary>How this check decided</summary><p>AI pattern score: {ai.ai_generated_score === null ? "Not available" : `${(ai.ai_generated_score * 100).toFixed(1)}%`}. This is one model's score, not proof that an image was made by AI.</p></details>}
                {module.key === "manipulation_detection" && manipulation && <details className="plain-details"><summary>What stood out</summary><ul>{manipulation.findings.map((finding) => <li key={finding}>{finding}</li>)}</ul><p>{manipulation.limitations[0]}</p></details>}
                {module.key === "forgery_localization" && localization && <details className="plain-details map-details"><summary>View image areas</summary>
                  <div className="localization-controls" role="group" aria-label="Heatmap view">{([["overlay","Image + color"],["heatmap","Colors only"],["side-by-side","Compare"]] as const).map(([value,label]) => <button type="button" key={value} aria-pressed={view===value} onClick={() => setView(value)}>{label}</button>)}</div>
                  {view === "side-by-side" ? <div className="image-overview-layout"><div><strong>Original image</strong><div className="detail-image-frame"><Image src={investigationImageUrl(id)} alt="Original image" fill unoptimized sizes="40vw" /></div></div><div><strong>Unusual image patterns</strong><div className="detail-image-frame"><Image src={forgeryHeatmapUrl(id)} alt="Image pattern map" fill unoptimized sizes="40vw" /></div></div></div> : <div className="detail-image-frame localization-viewer">{view === "heatmap" ? <Image src={forgeryHeatmapUrl(id)} alt="Image pattern map" fill unoptimized sizes="80vw" /> : <><Image src={investigationImageUrl(id)} alt="Original with color pattern overlay" fill unoptimized sizes="80vw" /><Image src={forgeryHeatmapUrl(id)} alt="Colors showing areas with unusual image patterns" fill unoptimized sizes="80vw" style={{ opacity: opacity / 100 }} /></>}</div>}
                  {view === "overlay" && <label className="localization-opacity">Color strength <input type="range" min="15" max="100" value={opacity} onChange={(event) => setOpacity(Number(event.target.value))} /></label>}
                  <div className="localization-legend"><span>Less unusual</span><i /><span>More unusual</span></div>
                  {localization.detected_regions.length > 0 && <p>{localization.detected_regions.length} area(s) stood out. These may also be caused by edges, text, image detail, or compression.</p>}
                </details>}
                {module.key === "steganalysis" && steganalysis && <details className="plain-details"><summary>Technical details</summary><p>Extra bytes after the image: {String(steganalysis.structural_metrics.trailing_bytes ?? 0)}.</p><p>LSB bit pattern score: {String(steganalysis.lsb_statistics.lsb_plane_shannon_entropy_bits)}. {Boolean(steganalysis.format_context.lossy_compression) && "This image format changes these bit patterns, so this part of the check is unclear."}</p><p>No message was read or decoded.</p></details>}
              </article>;
            })}
          </section>
          <p className="final-limitation">These checks can miss edits or raise false alarms. Use them as clues and review the source image before drawing conclusions.</p>
        </div>
      </section>
    </main>
  );
}

function InvestigationRoute() {
  const params = useParams<{ id: string }>();
  return <InvestigationWorkspace key={params.id} id={params.id} />;
}

export default function InvestigationWorkspacePage() {
  return <Suspense fallback={<main className="simple-loading">Opening investigation…</main>}><InvestigationRoute /></Suspense>;
}
