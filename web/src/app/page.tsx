"use client";

import { useState } from "react";
import { AudioLines, Clapperboard, Compass, FolderOpen, Image, Layers3, Menu, Mic2, Plus, Search, Settings2, Sparkles, WandSparkles, X } from "lucide-react";

const modules = [
  { name: "Image Studio", detail: "Create visual concepts and assets", icon: Image, status: "Workspace foundation" },
  { name: "Story Studio", detail: "Turn an idea into a structured story", icon: Clapperboard, status: "Workspace foundation" },
  { name: "Audio Studio", detail: "Plan voice, sound, and music workflows", icon: AudioLines, status: "Workspace foundation" },
  { name: "Animation Studio", detail: "Prepare scenes for motion", icon: WandSparkles, status: "Workspace foundation" },
  { name: "Character Studio", detail: "Build consistent character concepts", icon: Layers3, status: "Workspace foundation" },
  { name: "Voice & Narration", detail: "Organize narration scripts and takes", icon: Mic2, status: "Workspace foundation" },
];

export default function Home() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [active, setActive] = useState("Overview");
  const [idea, setIdea] = useState("");
  const [notice, setNotice] = useState("");
  const nav = [{label:"Overview",icon:Compass},{label:"AI Director",icon:Sparkles},{label:"My Projects",icon:FolderOpen},{label:"Studios",icon:Layers3}];
  function startProject() {
    if (!idea.trim()) { setNotice("Add a project idea to get started."); return; }
    setNotice("Your idea is saved in this session. Project creation and AI generation will be connected in a later milestone.");
  }
  return <main className="app-shell">
    <aside className={`sidebar ${menuOpen ? "sidebar-open" : ""}`}>
      <div className="brand"><div className="brand-mark"><Sparkles size={19}/></div><div><strong>AI FACELESS</strong><span>STUDIO</span></div><button className="icon-button close-menu" onClick={() => setMenuOpen(false)} aria-label="Close menu"><X size={18}/></button></div>
      <div className="workspace-label">WORKSPACE</div>
      <nav>{nav.map(item => <button key={item.label} className={`nav-item ${active === item.label ? "selected" : ""}`} onClick={() => {setActive(item.label);setMenuOpen(false);}}><item.icon size={18}/>{item.label}</button>)}</nav>
      <div className="sidebar-bottom"><button className="nav-item" onClick={() => setNotice("Settings will be available as the provider and account layer is implemented.")}><Settings2 size={18}/> Settings</button><div className="profile"><div className="avatar">AF</div><div><strong>Creator workspace</strong><span>Local preview</span></div></div></div>
    </aside>
    {menuOpen && <button className="scrim" aria-label="Close navigation" onClick={() => setMenuOpen(false)}/>}
    <section className="main-area">
      <header className="topbar"><button className="icon-button mobile-menu" onClick={() => setMenuOpen(true)} aria-label="Open menu"><Menu/></button><div className="breadcrumb">Workspace <span>/</span> {active}</div><div className="top-actions"><div className="search-pill"><Search size={16}/><span>Search your studio</span><kbd>⌘ K</kbd></div><div className="avatar small-avatar">AF</div></div></header>
      <div className="content">
        <div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> YOUR CREATIVE WORKSPACE</div><h1>Make something<br/><em>remarkable.</em></h1><p className="subhead">Your ideas, tools, and creative workflows — brought together in one studio.</p></div><div className="orb-wrap"><div className="orb"><div className="orb-core"/></div><span>ONE STUDIO<br/>ENDLESS POSSIBILITIES</span></div></div>
        <section className="idea-panel"><div className="panel-top"><div><span className="eyebrow">AI DIRECTOR</span><h2>What are we creating today?</h2><p>Start with a thought. Shape it into your next project.</p></div><div className="sparkle-icon"><Sparkles size={21}/></div></div><div className="idea-input"><input value={idea} onChange={e => {setIdea(e.target.value);setNotice("");}} onKeyDown={e => {if(e.key === "Enter") startProject();}} placeholder="A story about a hidden city beneath the ocean…" aria-label="Describe your project idea"/><button onClick={startProject}><Plus size={17}/> Start a project</button></div>{notice && <p className="notice" role="status">{notice}</p>}</section>
        <div className="section-heading"><div><span className="eyebrow">YOUR TOOLKIT</span><h2>Creative studios</h2></div><button className="text-button" onClick={() => setActive("Studios")}>Explore studios <span>↗</span></button></div>
        <div className="module-grid">{modules.map((module,index) => <article className="module-card" key={module.name}><div className={`module-icon tone-${index+1}`}><module.icon size={20}/></div><div className="module-status">{module.status}</div><h3>{module.name}</h3><p>{module.detail}</p><button className="card-link" onClick={() => setNotice(`${module.name} is planned for an upcoming build milestone.`)}>Open workspace <span>↗</span></button></article>)}</div>
        <footer><span>AI FACELESS STUDIO</span><span>Built for ideas without limits.</span></footer>
      </div>
    </section>
  </main>;
}
