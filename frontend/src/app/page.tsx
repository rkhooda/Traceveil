"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { formatDate, formatFileSize, Investigation, listInvestigations } from "@/lib/api";

const demoInvestigations = [
  { name: "campaign_visual_final.jpg", detail: "Demo record · JPEG · 2.4 MB", date: "Today, 10:42 AM", status: "Demo only", tone: "amber" },
  { name: "product_launch_03.png", detail: "Demo record · PNG · 4.8 MB", date: "Yesterday, 4:18 PM", status: "Demo only", tone: "blue" },
  { name: "press_photo_original.webp", detail: "Demo record · WEBP · 1.1 MB", date: "Nov 24, 2025", status: "Demo only", tone: "violet" },
];

function Mark() {
  return <div className="brand-mark"><span /><span /><span /><span /></div>;
}

function Icon({ name }: { name: string }) {
  const paths: Record<string, string> = {
    grid: "M3 3h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7zM3 14h7v7H3z",
    search: "m20 20-4.2-4.2M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0Z",
    archive: "M3 4h18v4H3zM5 8v12h14V8m-9 4h4",
    book: "M4 19.5A2.5 2.5 0 0 1 6.5 17H20M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2Z",
    settings: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm0-5v2m0 14v2m9-9h-2M5 12H3m15.36-6.36-1.42 1.42M7.06 16.94l-1.42 1.42m12.72 0-1.42-1.42M7.06 7.06 5.64 5.64",
    upload: "M12 16V4m0 0L7 9m5-5 5 5M4 16v4h16v-4",
    chevron: "m9 18 6-6-6-6",
    more: "M12 5h.01M12 12h.01M12 19h.01",
    shield: "M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11Z",
  };
  return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]} /></svg>;
}

export default function Home() {
  const [investigations, setInvestigations] = useState<Investigation[]>([]);
  const [investigationsLoading, setInvestigationsLoading] = useState(true);
  const [investigationsError, setInvestigationsError] = useState(false);

  useEffect(() => {
    let active = true;
    listInvestigations()
      .then((records) => { if (active) setInvestigations(records); })
      .catch(() => { if (active) setInvestigationsError(true); })
      .finally(() => { if (active) setInvestigationsLoading(false); });
    return () => { active = false; };
  }, []);

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#home"><Mark /><span>traceveil</span><span className="brand-beta">BETA</span></a>
        <div className="workspace"><div className="workspace-avatar">R</div><div><strong>Research workspace</strong><small>Personal plan</small></div><span className="workspace-chevron">⌄</span></div>
        <div className="nav-label">WORKSPACE</div>
        <nav className="nav-links" aria-label="Main navigation">
          <Link className="nav-link active" href="/"><Icon name="grid" />Overview</Link>
          <Link className="nav-link" href="/investigations/new"><Icon name="search" />Investigate<span className="nav-plus">+</span></Link>
          <a className="nav-link" href="#recent"><Icon name="archive" />Investigations<span className="nav-count">{investigations.length.toString().padStart(2, "0")}</span></a>
        </nav>
        <div className="nav-label secondary-label">RESOURCES</div>
        <nav className="nav-links" aria-label="Resources"><a className="nav-link" href="#methodology"><Icon name="book" />Methodology</a></nav>
        <div className="sidebar-bottom"><a className="nav-link" href="#settings"><Icon name="settings" />Settings</a><div className="sidebar-user"><div className="user-avatar">RK</div><div><strong>Researcher</strong><small>Local workspace</small></div><button aria-label="More account options" className="icon-button"><Icon name="more" /></button></div></div>
      </aside>

      <section className="main-panel" id="home">
        <header className="topbar"><div className="breadcrumb">Workspace <Icon name="chevron" /><span>Overview</span></div><div className="topbar-right"><span className="secure-label"><Icon name="shield" />Private workspace</span><div className="topbar-avatar">RK</div></div></header>
        <div className="content">
          <div className="welcome-row"><div><div className="eyebrow"><span className="pulse" />INVESTIGATION WORKSPACE</div><h1>Good morning, Researcher</h1><p className="subheading">A clear view of your digital image investigations.</p></div><div className="date-chip">Saturday, November 29</div></div>

          <section className="hero-card" id="new-investigation">
            <div className="hero-copy"><div className="hero-kicker"><span className="sparkle">✳</span> IMAGE FORENSICS, MADE CLEAR</div><h2>Look closer.<br /><span>Know what you’re seeing.</span></h2><p>Start an investigation to examine an image’s provenance, integrity, and embedded signals.</p><Link className="upload-button" href="/investigations/new"><Icon name="upload" />Start an investigation <span>↗</span></Link><div className="hero-note"><span className="lock-dot">◉</span> Your files stay private to this workspace</div></div>
            <div className="hero-visual" aria-hidden="true"><div className="visual-orbit orbit-one" /><div className="visual-orbit orbit-two" /><div className="visual-grid" /><div className="visual-crosshair">+</div><div className="scan-line" /><div className="scan-corner top-left" /><div className="scan-corner top-right" /><div className="scan-corner bottom-left" /><div className="scan-corner bottom-right" /><div className="scan-label">SIGNAL VIEW <span>DEMO</span></div><div className="signal-readout"><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /></div><div className="visual-coordinates">37°46′49.8″N<br />122°25′09.8″W</div></div>
          </section>

          <section className="metrics" aria-label="Workspace summary"><article className="metric-card"><div className="metric-top"><span>INVESTIGATIONS</span><span className="metric-icon">⌁</span></div><div className="metric-value">03<span className="metric-tag">DEMO</span></div><div className="metric-foot">Records in this demo workspace</div></article><article className="metric-card"><div className="metric-top"><span>FILES EXAMINED</span><span className="metric-icon">◈</span></div><div className="metric-value">—</div><div className="metric-foot">No files analyzed yet</div></article><article className="metric-card"><div className="metric-top"><span>WORKSPACE STATUS</span><span className="metric-icon green">●</span></div><div className="metric-value status-value">Ready<span className="status-dot" /></div><div className="metric-foot">Local demo environment</div></article></section>

          <section className="recent-section" id="recent"><div className="section-heading"><div><div className="eyebrow">YOUR WORKSPACE</div><h2>Recent investigations</h2></div><Link href="/investigations/new" className="view-all">+ New investigation</Link></div>
            <div className="table-card"><div className="table-header"><span>FILE</span><span>ADDED</span><span>STATUS</span><span /></div>
              {investigationsLoading && <div className="investigation-empty">Checking this workspace for investigations…</div>}
              {!investigationsLoading && !investigationsError && investigations.length === 0 && <div className="investigation-empty"><strong>No investigations yet</strong><span>Upload an image to create your first investigation.</span><Link href="/investigations/new">Start an investigation →</Link></div>}
              {investigationsError && <div className="workspace-api-note" role="status">The API is currently unavailable. Start the backend to load saved investigations.</div>}
              {investigations.map((item) => <Link href={`/investigations/${item.id}`} className="investigation-row real-investigation-row" key={item.id}><div className="file-info"><div className="file-icon blue"><span>▧</span></div><div><strong>{item.image.original_filename}</strong><small>{item.image.image_format} · {formatFileSize(item.image.file_size)} · {item.image.width} × {item.image.height} px</small></div></div><span className="file-date">{formatDate(item.created_at)}</span><span className="uploaded-status"><i />{item.status}</span><Icon name="chevron" /></Link>)}
            </div>
            <div className="demo-list-heading"><span>DEMO RECORDS</span><span>Interface examples · not real investigations</span></div>
            <div className="table-card demo-table"><div className="table-header"><span>FILE</span><span>ADDED</span><span>STATUS</span><span /></div>{demoInvestigations.map((item) => <div className="investigation-row" key={item.name}><div className="file-info"><div className={`file-icon ${item.tone}`}><span>▧</span></div><div><strong>{item.name}</strong><small>{item.detail}</small></div></div><span className="file-date">{item.date}</span><span className="demo-status"><i />{item.status}</span><button className="icon-button row-menu" aria-label={`Options for ${item.name}`}><Icon name="more" /></button></div>)}</div><p className="demo-disclaimer">Demo data shown for interface preview. No files have been analyzed.</p></section>
          <footer className="footer"><span>TRACEVEIL <span className="footer-version">FOUNDATION PREVIEW</span></span><span>Digital evidence deserves a closer look.</span></footer>
        </div>
      </section>
    </main>
  );
}
