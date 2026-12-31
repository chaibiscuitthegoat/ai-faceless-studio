"use client";

import { useState } from "react";
import { Gamepad2, Layers3, Plus, Save, FolderOpen, ArrowUpRight, Trash2 } from "lucide-react";
import { createGameScaffold, emptyGamePlan, handoffBrief, type GameDocument, type GameHandoff, type GamePlan, type PlanningEntry } from "@/lib/game-studio-model";

type ProjectLink = { id: string; name: string; character_reference?: { name?: string } | null; world_reference?: { name?: string } | null };
type AssetLink = { id: string; name: string; asset_type: string };
type Props = {
  api: string; authenticated: boolean;
  request: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
  projects: ProjectLink[]; assets: AssetLink[];
  onHandoff: (target: GameHandoff, brief: string, projectId: string | null) => void;
};

const sections = ["Concept", "Design document", "Levels & systems", "Scenes & assets"] as const;
const targets: GameHandoff[] = ["Character Studio", "World Studio", "Story Studio", "Storyboard Studio", "Image Studio", "My Assets"];
type EntryGroup = "levels" | "scenes" | "asset_plan";

export default function GameStudio({ api, authenticated, request, projects, assets, onHandoff }: Props) {
  const [plan, setPlan] = useState<GamePlan>(emptyGamePlan);
  const [id, setId] = useState<string | null>(null);
  const [documents, setDocuments] = useState<GameDocument[]>([]);
  const [section, setSection] = useState<(typeof sections)[number]>("Concept");
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [showLibrary, setShowLibrary] = useState(false);
  const project = projects.find(item => item.id === plan.project_id);

  function change(updates: Partial<GamePlan>) {
    setPlan(current => ({ ...current, ...updates })); setDirty(true); setMessage(""); setError("");
  }
  function replaceAllowed() { return !dirty || window.confirm("Discard unsaved changes to this game plan?"); }
  async function call(path: string, init?: RequestInit) {
    const response = await request(`${api}/api/game-documents${path}`, init);
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check the plan fields and try again.");
    return data;
  }
  async function browse() {
    setBusy(true); setError(""); setMessage("");
    try { const data = await call(""); setDocuments(data.documents); setShowLibrary(true); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not load game plans."); }
    finally { setBusy(false); }
  }
  async function load(documentId: string) {
    if (!replaceAllowed()) return;
    setBusy(true); setError("");
    try { const data = await call(`/${documentId}`); setPlan(data.document.plan); setId(data.document.id);
      setDirty(false); setSection("Concept"); setShowLibrary(false); setMessage("Game plan loaded."); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not load game plan."); }
    finally { setBusy(false); }
  }
  async function save() {
    if (!plan.title.trim() || plan.brief.trim().length < 5 || !plan.visual_direction.trim()) {
      setError("Add a title, a brief of at least five characters and a visual direction."); setSection("Concept"); return;
    }
    setBusy(true); setError(""); setMessage("");
    try {
      const data = await call(id ? `/${id}` : "", { method: id ? "PUT" : "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(plan) });
      setId(data.document.id); setPlan(data.document.plan); setDirty(false); setMessage("Game plan saved.");
      setDocuments(current => [data.document, ...current.filter(item => item.id !== data.document.id)]);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not save game plan."); }
    finally { setBusy(false); }
  }
  function start() {
    if (!replaceAllowed()) return;
    setPlan(emptyGamePlan()); setId(null); setDirty(false); setSection("Concept"); setShowLibrary(false); setError(""); setMessage("New game plan.");
  }
  function scaffold() {
    if (plan.brief.trim().length < 5) { setError("Describe the game in at least five characters first."); return; }
    if ((plan.design_document || plan.levels.length || plan.mechanics || plan.scenes.length || plan.asset_plan.length) &&
      !window.confirm("Replace the planning sections with a new starter scaffold?")) return;
    change(createGameScaffold(plan)); setSection("Design document"); setMessage("Starter plan created. Edit each section to fit your game.");
  }
  function updateEntry(group: EntryGroup, index: number, values: Partial<PlanningEntry>) {
    change({ [group]: plan[group].map((entry, i) => i === index ? { ...entry, ...values } : entry) });
  }
  function entries(group: EntryGroup, label: string, limit: number) {
    return <div className="game-entry-group"><div className="game-group-heading"><h3>{label}</h3>
      <button className="secondary-button" type="button" disabled={plan[group].length >= limit} onClick={() => change({ [group]: [...plan[group], { name: "", notes: "" }] })}><Plus size={16}/> Add</button></div>
      {!plan[group].length && <p className="game-muted">No entries yet. Add one to start planning.</p>}
      {plan[group].map((entry, index) => <div className="game-entry" key={index}>
        <label>Name<input value={entry.name} maxLength={120} onChange={e => updateEntry(group, index, { name: e.target.value })}/></label>
        <label>Notes<textarea value={entry.notes} maxLength={4000} rows={3} onChange={e => updateEntry(group, index, { notes: e.target.value })}/></label>
        <button className="secondary-button" type="button" aria-label={`Remove ${label} entry ${index + 1}`} onClick={() => change({ [group]: plan[group].filter((_, i) => i !== index) })}><Trash2 size={15}/> Remove</button>
      </div>)}
    </div>;
  }
  return <section className="game-studio" aria-label="Game Development Studio">
    <header className="game-hero"><div><span className="eyebrow">CREATIVE WORKSPACE · GAME DESIGN</span>
      <h2>Game Development Studio</h2><p>Shape a game concept into a connected design and production plan.</p></div><div className="game-mark"><Gamepad2 size={28}/></div></header>
    <div className="game-toolbar"><span className="module-status">{dirty ? "UNSAVED CHANGES" : id ? "SAVED PLAN" : "NEW PLAN"}</span>
      <button className="secondary-button" disabled={busy} onClick={start}><Plus size={16}/> New plan</button>
      <button className="secondary-button" disabled={busy || !authenticated} onClick={() => void browse()}><FolderOpen size={16}/> Saved plans</button>
      <button className="game-primary" disabled={busy || !authenticated} onClick={() => void save()}><Save size={16}/> {busy ? "Working…" : "Save plan"}</button></div>
    {!authenticated && <p className="game-muted">Sign in to save and load plans.</p>}
    {message && <p className="game-message" role="status">{message}</p>}{error && <p className="game-error" role="alert">{error}</p>}
    {showLibrary && <div className="game-surface"><div className="game-group-heading"><h3>Saved plans</h3><button className="secondary-button" onClick={() => setShowLibrary(false)}>Close</button></div>
      {!documents.length && <p className="game-muted">No saved game plans yet.</p>}
      {documents.map(doc => <button className="game-library-item" key={doc.id} disabled={busy} onClick={() => void load(doc.id)}><span>{doc.plan.title}</span><small>{new Date(doc.updated_at).toLocaleDateString()}</small></button>)}
    </div>}
    <div className="game-tabs" aria-label="Plan sections">{sections.map((name, i) => <button key={name} aria-pressed={section === name} onClick={() => setSection(name)}><small>0{i + 1}</small>{name}</button>)}</div>
    <div className="game-surface">
      {section === "Concept" && <><span className="eyebrow">FOUNDATION</span><h3>Define the concept</h3><div className="game-fields">
        <label>Game title<input value={plan.title} maxLength={120} placeholder="e.g. Lantern Isles" onChange={e => change({ title: e.target.value })}/></label>
        <label>Linked project<select value={plan.project_id || ""} onChange={e => change({ project_id: e.target.value || null })}><option value="">No linked project</option>{projects.map(p => <option value={p.id} key={p.id}>{p.name}</option>)}</select></label>
        <label>Genre<select value={plan.genre} onChange={e => change({ genre: e.target.value })}>{["Adventure", "Puzzle", "Simulation", "Strategy", "Platformer", "Role-playing", "Sports", "Other"].map(v => <option key={v}>{v}</option>)}</select></label>
        <label>Platform<select value={plan.platform} onChange={e => change({ platform: e.target.value })}>{["Web", "Mobile", "PC", "Console", "Cross-platform"].map(v => <option key={v}>{v}</option>)}</select></label>
        <label className="game-wide">Project brief<textarea value={plan.brief} maxLength={4000} rows={4} placeholder="What does the player do, and what makes the experience distinctive?" onChange={e => change({ brief: e.target.value })}/></label>
        <label className="game-wide">Visual direction<textarea value={plan.visual_direction} maxLength={2000} rows={2} onChange={e => change({ visual_direction: e.target.value })}/></label>
      </div><button className="game-primary" onClick={scaffold}><Layers3 size={16}/> Create starter plan</button></>}
      {section === "Design document" && <><span className="eyebrow">GAME DESIGN DOCUMENT</span><h3>Design and player experience</h3><div className="game-fields">
        <label className="game-wide">Design document<textarea rows={14} maxLength={12000} value={plan.design_document} onChange={e => change({ design_document: e.target.value })}/></label>
      </div></>}
      {section === "Levels & systems" && <><span className="eyebrow">INTERACTION DESIGN</span><h3>Mechanics and progression</h3><div className="game-fields">
        <label>Gameplay mechanics<textarea rows={7} maxLength={8000} value={plan.mechanics} onChange={e => change({ mechanics: e.target.value })}/></label>
        <label>Progression<textarea rows={7} maxLength={8000} value={plan.progression} onChange={e => change({ progression: e.target.value })}/></label>
      </div>{entries("levels", "Levels & environments", 40)}</>}
      {section === "Scenes & assets" && <><span className="eyebrow">PRODUCTION PLANNING</span><h3>Scenes and asset needs</h3>{entries("scenes", "Scene plan", 40)}{entries("asset_plan", "Asset plan", 80)}
        <div className="game-entry-group"><h3>Existing assets</h3>{!assets.length && <p className="game-muted">Your asset library is empty. Visit My Assets to add references.</p>}
          <div className="game-asset-list">{assets.map(asset => <label key={asset.id}><input type="checkbox" checked={plan.asset_ids.includes(asset.id)} disabled={!plan.asset_ids.includes(asset.id) && plan.asset_ids.length >= 80} onChange={e => change({ asset_ids: e.target.checked ? [...plan.asset_ids, asset.id] : plan.asset_ids.filter(id => id !== asset.id) })}/>{asset.name} · {asset.asset_type}</label>)}
            {plan.asset_ids.filter(id => !assets.some(asset => asset.id === id)).map(id => <button key={id} className="secondary-button" onClick={() => change({ asset_ids: plan.asset_ids.filter(item => item !== id) })}>Remove unavailable asset link</button>)}</div></div></>}
    </div>
    <div className="game-surface"><span className="eyebrow">STUDIO HANDOFFS</span><h3>Continue in your workspace</h3>
      <p className="game-muted">{project ? `Linked project: ${project.name} · Character: ${project.character_reference?.name || "none"} · World: ${project.world_reference?.name || "none"}` : "Link a project to reuse its character and world references."}</p>
      <div className="game-handoffs">{targets.map(target => <button className="secondary-button" key={target} disabled={plan.brief.trim().length < 5} onClick={() => onHandoff(target, handoffBrief(plan), plan.project_id)}>{target}<ArrowUpRight size={15}/></button>)}</div>
    </div>
    <p className="game-muted">Planning workspace · Playable builds and 3D exports are not produced here.</p>
  </section>;
}
