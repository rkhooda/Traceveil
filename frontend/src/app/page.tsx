"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { formatDate, formatFileSize, Investigation, listInvestigations } from "@/lib/api";
import ThemeToggle from "@/components/ThemeToggle";

export default function Home() {
  const [investigations, setInvestigations] = useState<Investigation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    let active = true;
    listInvestigations()
      .then((records) => { if (active) setInvestigations(records); })
      .catch(() => { if (active) setError(true); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <Link className="brand" href="/"><span className="brand-mark"><span /><span /><span /><span /></span><span>traceveil</span></Link>
        <nav className="nav-links main-navigation" aria-label="Main navigation">
          <Link className="nav-link active" href="/">Overview</Link>
          <Link className="nav-link" href="#recent">Investigations</Link>
        </nav>
        <div className="sidebar-bottom"><Link className="primary-action sidebar-action" href="/investigations/new">＋ New investigation</Link><p className="sidebar-note">Private image checks. Your originals stay on this device.</p></div>
      </aside>

      <section className="main-panel">
        <header className="topbar"><div className="breadcrumb"><span>Workspace</span><span>/</span><span>Overview</span></div><div className="topbar-right"><span className="local-label"><i />Local workspace</span><ThemeToggle /></div></header>
        <div className="content dashboard-content">
          <section className="dashboard-hero">
            <div className="eyebrow">IMAGE CHECKS, MADE CLEAR</div>
            <h1>Take a closer look at an image.</h1>
            <p>Review signs of editing, AI generation, unusual image areas, and hidden data. Results are clues, not a final verdict.</p>
            <Link className="primary-action" href="/investigations/new">Check an image <span aria-hidden="true">→</span></Link>
            <div className="privacy-note"><span aria-hidden="true">●</span> Your image is analyzed locally and the original is kept unchanged.</div>
          </section>

          <section className="recent-section" id="recent" aria-labelledby="recent-title">
            <div className="section-heading"><div><div className="eyebrow">YOUR FILES</div><h2 id="recent-title">Recent investigations</h2></div><Link href="/investigations/new" className="text-action">＋ New investigation</Link></div>
            <div className="investigation-list">
              {loading && <div className="list-message" role="status">Loading your investigations…</div>}
              {error && <div className="list-message error-text" role="alert">Could not load investigations. Check that the local API is running.</div>}
              {!loading && !error && investigations.length === 0 && <div className="empty-workspace"><h3>No images checked yet</h3><p>Start by adding an image to a new investigation.</p><Link className="secondary-action" href="/investigations/new">Add an image</Link></div>}
              {investigations.map((item) => <Link className="investigation-list-row" href={`/investigations/${item.id}`} key={item.id}>
                <span className="image-file-mark" aria-hidden="true">▧</span>
                <span className="investigation-file"><strong>{item.image.original_filename}</strong><small>{item.image.image_format} · {formatFileSize(item.image.file_size)} · {item.image.width} × {item.image.height}</small></span>
                <span className="investigation-date">{formatDate(item.created_at)}</span><span className="row-arrow" aria-hidden="true">→</span>
              </Link>)}
            </div>
          </section>
          <footer className="simple-footer">Traceveil · Image evidence deserves careful review.</footer>
        </div>
      </section>
    </main>
  );
}
