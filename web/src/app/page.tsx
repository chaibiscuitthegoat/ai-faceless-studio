"use client";

import { useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";
import GameStudio from "./game-studio";
import type { GameHandoff } from "@/lib/game-studio-model";
import { Gamepad2 } from "lucide-react";
import { AudioLines, Clapperboard, Scissors, Compass, FolderOpen, Image, Layers3, Menu, Mic2, Plus, Search, Settings2, Sparkles, Globe2, UserRound, WandSparkles, X, ListChecks, Youtube } from "lucide-react";

type Project = { id: string; name: string; brief: string; status: string; created_at: string; character_reference?: StudioProfile | null; world_reference?: StudioProfile | null };
type GeneratedImage = { image_url: string; provider: string; asset_id?: string; stored?: boolean; asset?: Asset };
type Asset = { id: string; project_id?: string | null; folder_id?: string | null; name: string; asset_type: "image" | "video" | "audio" | "document" | "other"; source_url: string; provider: string; prompt: string; created_at: string; metadata: Record<string, unknown>; tags: string[]; is_favorite: boolean };
type AssetFolder = { id: string; name: string; created_at: string; asset_count?: number };
type AnimationPlan = { title: string; summary: string; provider: string; estimated_duration_seconds: number; shots: { scene_number: number; title: string; visual: string; shot: string; duration_seconds: number; camera_movement: string; character_motion: string; transition: string; animation_prompt: string; continuity_checklist: string[] }[]; production_notes: string[] };
type VideoTask = { task_id: string; status: string; provider: string; model?: string; output_url?: string | null; estimated_cost?: { credits?: number } | null; failure?: string | null };
type AudioPlan = { title: string; summary: string; provider: string; segments: { scene_number: number; title: string; narration: string; delivery: string; music: string; sound_effects: string[]; mix_notes: string }[]; production_notes: string[] };
type Storyboard = { title: string; summary: string; provider: string; project_id?: string | null; continuity?: { character: boolean; world: boolean }; scenes: { scene_number: number; title: string; visual: string; narration: string; shot: string; studio: string; image_url?: string }[] };
type StoryDocument = { title: string; logline: string; synopsis: string; genre: string; tone: string; characters: { name: string; role: string; description: string }[]; acts: { name: string; summary: string; beats: string[] }[]; script: string; provider: string; mode: string; constraints?: { audience?: string; format?: string; target_length?: string } };
type SavedStoryDocument = { id: string; title: string; project_id?: string | null; story: StoryDocument; created_at: string; updated_at: string };
type StudioProfile = { name: string; brief: string; style: string; [key: string]: unknown };
type Plan = { project_title: string; summary: string; audience: string; creative_directions: string[]; workflow: { step: string; studio: string; action: string }[]; deliverables: string[] };
type ChatConversation = { id: string; title: string; created_at: string; updated_at: string; last_message?: string; message_count?: number };
type ChatMessage = { id: string; role: "user" | "assistant"; content: string; provider?: string | null; created_at: string };
type ProductionItem = { id: string; scene_number: number; title: string; description: string; duration_seconds: number; transition: string; status: "planned" | "in-progress" | "review" | "complete"; asset_ids: string[]; narration: string };
type ProductionBoard = { project_id: string; title: string; status: string; items: ProductionItem[]; notes: string; updated_at: string };
type SceneRetry = { status: string; final_video_rebuild_required?: boolean };
type VisualFinding = { scene_number: number; status: string; findings?: string[]; suggested_fix?: string };
type BriefCoverageItem = { status: string; requirement: string };
type AutoJobDetails = { project_title?: string; scene_retries?: Record<string, SceneRetry>; channel_feedback_used?: boolean; channel_feedback_video_count?: number; channel_feedback_sample_count?: number; visual_review?: { status: string; scenes?: VisualFinding[] }; semantic_review?: { overall_status?: string; export_recommendation?: string; reason?: string; brief_coverage?: BriefCoverageItem[]; continuity_findings?: string[] }; completed_scenes?: number; scene_count?: number; download_url?: string; project_id?: string; audio_generated?: boolean; subtitle_asset?: string | boolean; sound_design_asset?: string | boolean; sound_effects_generated?: number; music_generated?: boolean };
type AutoJob = { id: string; status: string; stage: string; message: string; attempt_count: number; progress: number; details?: AutoJobDetails };
type OperationsMetric = { completed: number; failed: number; total: number };
type OperationsAlert = { severity: string; code: string; message: string };
type OperationsIncident = { id: string; severity: string; summary: string; job_id: string; created_at: string; recommendation: string; status: string };
type OperationsOverview = { jobs?: { queued?: number; running?: number; completed?: number; failed?: number; cancelled?: number; interrupted?: number }; queue_health?: string; workers?: { health?: string; active?: number; running?: number }; oldest_queued_age_seconds?: number | null; alerts?: OperationsAlert[] };
type OperationsAnalytics = { sample_size?: number; failure_rate_percent?: number; average_terminal_duration_seconds?: number; completed?: number; failed?: number; duration_sample_size?: number; by_style?: Record<string, OperationsMetric>; by_format?: Record<string, OperationsMetric> };
type Entitlement = { trial_eligible?: boolean; plan?: string; plan_label?: string; period_ends_at?: string | null; video_limit?: number; videos_remaining?: number; videos_used?: number };
type EntitlementNotification = { id: string; title: string; message: string };
type RefinePreview = { title: string; notes: string; items: { title: string; description: string; duration_seconds: number; transition: string; narration?: string }[] };
type YoutubeStatus = { configured?: boolean; connected?: boolean; channel?: { title?: string; connected_at?: string } | null; access?: string };
type YoutubeMonitoring = { enabled?: boolean; last_success_at?: string | null; last_error?: string | null };
type YoutubeTrendVideo = { id: string; title: string; channel: string; thumbnail?: string; views?: number; views_per_day?: number; published_at: string };
type YoutubeVideo = { id?: string; thumbnail?: string; video_id: string; title: string; views: number; likes: number; view_change?: number | null; last_checked?: string; published_at?: string; watch_minutes?: number; average_view_duration_seconds?: number; average_view_percentage?: number; subscribers_gained?: number; engagement_per_view_percent?: number | null };
type YoutubeStyleTerm = { term: string; count?: number };
type YoutubeStyleProfile = { common_title_terms?: YoutubeStyleTerm[]; average_title_words?: number; based_on_top_videos?: number; title_patterns?: Record<string, string | number>; sample_titles?: string[] };
type YoutubeInsights = { daily_series?: { date: string; views: number; videos_tracked: number }[]; top_videos?: YoutubeVideo[]; style_profile?: YoutubeStyleProfile; coverage_note?: string; sample_size?: number; sample_count?: number; tracked_video_count?: number; window_days?: number };
type YoutubeBrain = { ready?: boolean; tracked_video_count?: number; sample_count?: number; window_days?: number; style_profile?: YoutubeStyleProfile; recommendations?: string[]; top_videos?: YoutubeVideo[]; message?: string };
type YoutubeOverview = { channel: { subscribers?: number | null; views: number; video_count: number }; tracking?: YoutubeVideo[]; videos: YoutubeVideo[]; analytics_28d?: unknown };
type YoutubeContent = { available?: boolean; videos?: YoutubeVideo[]; note?: string; message?: string };
type YoutubePackageResult = { blocked_reason?: string };
const API = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

function AssetThumbnail({ asset }: { asset: Asset }) {
  const directSource = !asset.metadata.storage_key && asset.source_url.startsWith("https://") ? asset.source_url : null;
  const [previewSource, setPreviewSource] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    if (!["image", "video", "audio"].includes(asset.asset_type) || directSource || !supabase) return;
    supabase.auth.getSession().then(async ({ data }) => {
      const token = data.session?.access_token;
      if (!token) return;
      try {
        const response = await fetch(API + "/api/assets/" + asset.id + "/preview", { headers: { Authorization: "Bearer " + token } });
        if (!response.ok) return;
        const result: { url?: string } = await response.json();
        if (active && typeof result.url === "string") setPreviewSource(result.url);
      } catch {
        // Preview remains unavailable; the saved asset itself is unaffected.
      }
    });
    return () => { active = false; };
  }, [asset.id, asset.asset_type, asset.source_url, asset.metadata.storage_key, directSource]);

  const src = directSource ?? previewSource;
  if (src && asset.asset_type === "image") return <img className="asset-thumbnail" src={src} alt={asset.name} loading="lazy" />;
  if (src && asset.asset_type === "video") return <video className="asset-thumbnail" src={src} controls preload="metadata" aria-label={asset.name}/>;
  if (src && asset.asset_type === "audio") return <audio className="asset-audio-preview" src={src} controls preload="metadata" aria-label={asset.name}/>;
  return <div className="asset-thumbnail-placeholder">{asset.asset_type.toUpperCase()}</div>;
}
const modules = [
  { name: "Image Studio", detail: "Create visual concepts and assets", icon: Image, status: "Workspace foundation" },
  { name: "Story Studio", detail: "Develop original stories, characters, acts and scripts", icon: Clapperboard, status: "Story builder" },
  { name: "Clipping Studio", detail: "Cut and export real short-form MP4 clips", icon: Scissors, status: "Video editor" },
  { name: "Audio Studio", detail: "Plan voice, sound, and music workflows", icon: AudioLines, status: "Workspace foundation" },
  { name: "Animation Studio", detail: "Prepare scenes for motion", icon: WandSparkles, status: "Workspace foundation" },
  { name: "Character Studio", detail: "Build reusable character references", icon: UserRound, status: "Profile builder" },
  { name: "World Studio", detail: "Keep environments consistent across scenes", icon: Globe2, status: "Profile builder" },
  { name: "Voice & Narration", detail: "Organize narration scripts and takes", icon: Mic2, status: "Workspace foundation" },
];

export default function Home() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [active, setActive] = useState("Overview");
  const [autoPrompt, setAutoPrompt] = useState("");
  const [autoStyle, setAutoStyle] = useState("cinematic");
  const [autoFormat, setAutoFormat] = useState("youtube-video");
  const [autoBusy, setAutoBusy] = useState(false);
  const [autoResult, setAutoResult] = useState<{ project: Project; board: ProductionBoard; status: string; media_generated: boolean; message: string } | null>(null);
  const [autoJob, setAutoJob] = useState<AutoJob | null>(null);
  const [autoJobId, setAutoJobId] = useState<string | null>(null);
  const [operationsOverview, setOperationsOverview] = useState<OperationsOverview | null>(null);
  const [operationsIncidents, setOperationsIncidents] = useState<OperationsIncident[]>([]);
  const [operationsAnalytics, setOperationsAnalytics] = useState<OperationsAnalytics | null>(null);
  const [sceneRetryBusy, setSceneRetryBusy] = useState<number | null>(null);
  const [idea, setIdea] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [planning, setPlanning] = useState(false);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [planSource, setPlanSource] = useState("");
  const [imagePrompt, setImagePrompt] = useState("");
  const [imageBusy, setImageBusy] = useState(false);
  const [imageStyle, setImageStyle] = useState("cinematic");
  const [imageSize, setImageSize] = useState("1024x1024");
  const [imageProviderReady, setImageProviderReady] = useState(false);
  const [generatedImage, setGeneratedImage] = useState<GeneratedImage | null>(null);
  const [storyBrief, setStoryBrief] = useState("");
  const [storyBusy, setStoryBusy] = useState(false);
  const [storyGenerationBusy, setStoryGenerationBusy] = useState(false);
  const [storyResult, setStoryResult] = useState<StoryDocument | null>(null);
  const [storyGenre, setStoryGenre] = useState("Adventure");
  const [storyTone, setStoryTone] = useState("Hopeful");
  const [storyAudience, setStoryAudience] = useState("General");
  const [storyFormat, setStoryFormat] = useState("Short film");
  const [storyTargetLength, setStoryTargetLength] = useState("5–10 minutes");
  const [storySaveBusy, setStorySaveBusy] = useState(false);
  const [storyLoadBusy, setStoryLoadBusy] = useState(false);
  const [sceneImageBusy, setSceneImageBusy] = useState<Record<number, boolean>>({});
  const [profileImageBusy, setProfileImageBusy] = useState(false);
  const [storyboard, setStoryboard] = useState<Storyboard | null>(null);
  const [audioBusy, setAudioBusy] = useState(false);
  const [audioPlan, setAudioPlan] = useState<AudioPlan | null>(null);
  const [audioBrief, setAudioBrief] = useState("");
  const [audioProviderReady, setAudioProviderReady] = useState(false);
  const [audioVoice, setAudioVoice] = useState("alloy");
  const [audioFormat, setAudioFormat] = useState("mp3");
  const [audioSynthesisBusy, setAudioSynthesisBusy] = useState(false);
  const [audioOutputUrl, setAudioOutputUrl] = useState<string | null>(null);
  const [audioSrt, setAudioSrt] = useState("");
  const [audioSubtitleBusy, setAudioSubtitleBusy] = useState(false);
  const [animationBusy, setAnimationBusy] = useState(false);
  const [animationPlan, setAnimationPlan] = useState<AnimationPlan | null>(null);
  const [animationBrief, setAnimationBrief] = useState("");
  const [videoBusy, setVideoBusy] = useState(false);
  const [videoTask, setVideoTask] = useState<VideoTask | null>(null);
  const [clipSourceAssetId, setClipSourceAssetId] = useState("");
  const [clipStartSeconds, setClipStartSeconds] = useState("0");
  const [clipDurationSeconds, setClipDurationSeconds] = useState("30");
  const [clipBusy, setClipBusy] = useState(false);
  const [clipResult, setClipResult] = useState<Asset | null>(null);
  const [videoProviderReady, setVideoProviderReady] = useState(false);
  const [selectedShotNumber, setSelectedShotNumber] = useState(1);
  const [videoRatio, setVideoRatio] = useState("1280:720");
  const [videoPromptOverride, setVideoPromptOverride] = useState("");
  const [projects, setProjects] = useState<Project[]>([]);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [assetFolders, setAssetFolders] = useState<AssetFolder[]>([]);
  const [storageReady, setStorageReady] = useState(false);
  const [savingAsset, setSavingAsset] = useState(false);
  const [assetTypeFilter, setAssetTypeFilter] = useState("all");
  const [assetProjectFilter, setAssetProjectFilter] = useState("all");
  const [assetFolderFilter, setAssetFolderFilter] = useState("all");
  const [assetFavoriteFilter, setAssetFavoriteFilter] = useState("all");
  const [assetSort, setAssetSort] = useState("newest");
  const [assetSearch, setAssetSearch] = useState("");
  const [newFolderName, setNewFolderName] = useState("");
  const [folderBusy, setFolderBusy] = useState(false);
  const [selectedAssetIds, setSelectedAssetIds] = useState<string[]>([]);
  const [bulkProjectId, setBulkProjectId] = useState("");
  const [bulkFolderId, setBulkFolderId] = useState("");
  const [bulkDeleteConfirm, setBulkDeleteConfirm] = useState(false);
  const [assetTagsDraft, setAssetTagsDraft] = useState<Record<string, string>>({});
  const [editingAssetId, setEditingAssetId] = useState<string | null>(null);
  const [assetNameDraft, setAssetNameDraft] = useState("");
  const [assetBusy, setAssetBusy] = useState(false);
  const [confirmDeleteAssetId, setConfirmDeleteAssetId] = useState<string | null>(null);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [productionBoard, setProductionBoard] = useState<ProductionBoard | null>(null);
  const [productionBusy, setProductionBusy] = useState(false);
  const [refineInstruction, setRefineInstruction] = useState("");
  const [refinePreview, setRefinePreview] = useState<RefinePreview | null>(null);
  const [refineBusy, setRefineBusy] = useState(false);
  const [productionTitle, setProductionTitle] = useState("");
  const [productionStatus, setProductionStatus] = useState("planning");
  const [productionNotes, setProductionNotes] = useState("");
  const [productionItemTitle, setProductionItemTitle] = useState("");
  const [productionItemDescription, setProductionItemDescription] = useState("");
  const [productionItemDuration, setProductionItemDuration] = useState("10");
  const [productionItemNarration, setProductionItemNarration] = useState("");
  const [productionItemTransition, setProductionItemTransition] = useState("cut");
  const [productionItemAssets, setProductionItemAssets] = useState<string[]>([]);
  const [renderSelectedIds, setRenderSelectedIds] = useState<string[]>([]);
  const [renderAudioId, setRenderAudioId] = useState("");
  const [renderMusicId, setRenderMusicId] = useState("");
  const [renderBusy, setRenderBusy] = useState(false);
  const [renderResult, setRenderResult] = useState<{ download_url: string; asset: Asset; size_bytes: number } | null>(null);
  const [youtubePackageTitle, setYoutubePackageTitle] = useState("");
  const [youtubePackageDescription, setYoutubePackageDescription] = useState("");
  const [youtubePackageBusy, setYoutubePackageBusy] = useState(false);
  const [youtubePackageResult, setYoutubePackageResult] = useState<YoutubePackageResult | null>(null);
  const [editingProjectId, setEditingProjectId] = useState<string | null>(null);
  const [projectNameDraft, setProjectNameDraft] = useState("");
  const [projectBriefDraft, setProjectBriefDraft] = useState("");
  const [projectBusy, setProjectBusy] = useState(false);
  const [confirmDeleteProjectId, setConfirmDeleteProjectId] = useState<string | null>(null);
  const [savingReference, setSavingReference] = useState(false);
  const [profileBrief, setProfileBrief] = useState("");
  const [profileStyle, setProfileStyle] = useState("Cinematic");
  const [profileBusy, setProfileBusy] = useState(false);
  const [studioProfile, setStudioProfile] = useState<StudioProfile | null>(null);
  const [characterReference, setCharacterReference] = useState<StudioProfile | null>(null);
  const [worldReference, setWorldReference] = useState<StudioProfile | null>(null);
  const [userId, setUserId] = useState<string | null>(null);
  const [authReady, setAuthReady] = useState(!supabase);
  const [authEmail, setAuthEmail] = useState("");
  const [authBusy, setAuthBusy] = useState(false);
  const [authMessage, setAuthMessage] = useState("");
  const [chatConversations, setChatConversations] = useState<ChatConversation[]>([]);
  const [chatConversationId, setChatConversationId] = useState<string | null>(null);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatDraft, setChatDraft] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatProviderReady, setChatProviderReady] = useState(false);
  const [youtubeStatus, setYoutubeStatus] = useState<YoutubeStatus | null>(null);
  const [youtubeMonitoring, setYoutubeMonitoring] = useState<YoutubeMonitoring | null>(null);
  const [youtubeInsights, setYoutubeInsights] = useState<YoutubeInsights | null>(null);
  const [youtubeContent, setYoutubeContent] = useState<YoutubeContent | null>(null);
  const [youtubeBrain, setYoutubeBrain] = useState<YoutubeBrain | null>(null);
  const [youtubeOverview, setYoutubeOverview] = useState<YoutubeOverview | null>(null);
  const [youtubeBusy, setYoutubeBusy] = useState(false);
  const [youtubeTrendQuery, setYoutubeTrendQuery] = useState("");
  const [youtubeTrendResults, setYoutubeTrendResults] = useState<YoutubeTrendVideo[]>([]);
  const [youtubeTrendBrief, setYoutubeTrendBrief] = useState<string>("");
  const [youtubeStrategy, setYoutubeStrategy] = useState<string>("");
  const [youtubeTitleTopic, setYoutubeTitleTopic] = useState("");
  const [youtubeTitleIdeas, setYoutubeTitleIdeas] = useState("");
  const [entitlement, setEntitlement] = useState<Entitlement | null>(null);
  const [entitlementNotifications, setEntitlementNotifications] = useState<EntitlementNotification[]>([]);
  const [entitlementBusy, setEntitlementBusy] = useState(false);
  useEffect(() => {
    if (active === "YouTube Intelligence" && userId) void loadYouTubeStatus();
    if (active === "Plans & Usage" && userId) void loadEntitlements();
  }, [active, userId]);

  useEffect(() => {
    const result = new URLSearchParams(window.location.search).get("youtube");
    if (!result) return;
    const timer = window.setTimeout(() => {
      if (result === "connected") {
        setActive("YouTube Intelligence");
        setNotice("YouTube channel connected successfully. Refresh channel analytics to load your videos.");
      } else if (result === "authorization_failed" || result === "connection_error") {
        setActive("YouTube Intelligence");
        setNotice("YouTube authorization did not complete. Check Google OAuth configuration and try again.");
      }
      if (["connected", "authorization_failed", "connection_error"].includes(result)) {
        window.history.replaceState({}, "", window.location.pathname);
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  const nav = [{label:"Overview",icon:Compass},{label:"Auto Studio",icon:WandSparkles},{label:"Plans & Usage",icon:Sparkles},{label:"YouTube Intelligence",icon:Youtube},{label:"Production Pipeline",icon:ListChecks},{label:"Chat Studio",icon:Mic2},{label:"AI Director",icon:Sparkles},{label:"Image Studio",icon:Image}, {label:"Design Studio",icon:Layers3},{label:"Story Studio",icon:Clapperboard},{label:"Storyboard Studio",icon:Clapperboard},{label:"Game Development Studio",icon:Gamepad2},{label:"Audio Studio",icon:AudioLines},{label:"Animation Studio",icon:WandSparkles}, {label:"Video Studio",icon:Clapperboard},{label:"Clipping Studio",icon:Scissors},{label:"Character Studio",icon:UserRound},{label:"World Studio",icon:Globe2},{label:"My Projects",icon:FolderOpen},{label:"My Assets",icon:Image},{label:"Studios",icon:Layers3}];


  async function loadEntitlements() {
    try {
      const [statusResponse, notificationsResponse] = await Promise.all([
        apiFetch(API + "/api/entitlements"),
        apiFetch(API + "/api/entitlements/notifications"),
      ]);
      const status = await statusResponse.json();
      const notifications = await notificationsResponse.json();
      if (!statusResponse.ok) throw new Error(status.detail || "Could not load plan usage.");
      setEntitlement(status);
      setEntitlementNotifications(notifications.notifications || []);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not load plan usage.");
    }
  }

  async function submitEntitlementAction(path: string, body?: Record<string, string>) {
    setEntitlementBusy(true);
    try {
      const response = await apiFetch(API + path, {
        method: "POST",
        headers: body ? { "Content-Type": "application/json" } : undefined,
        body: body ? JSON.stringify(body) : undefined,
      });
      const result = await response.json();
      if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : result.detail?.message || "Could not update your plan.");
      setNotice(result.message || "Plan updated.");
      await loadEntitlements();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not update your plan.");
    } finally {
      setEntitlementBusy(false);
    }
  }

  async function loadYouTubeStatus() {
    try {
      const response = await apiFetch(API + "/api/youtube/status");
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not check YouTube connection.");
      setYoutubeStatus(data);
      if (data.connected) {
        void loadYouTubeInsights();
        void loadYouTubeContent();
        void loadYouTubeBrain();
        const monitoringResponse = await apiFetch(API + "/api/youtube/monitoring");
        const monitoringData = await monitoringResponse.json();
        if (monitoringResponse.ok) setYoutubeMonitoring(monitoringData);
      } else setYoutubeMonitoring(null);
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not check YouTube connection."); }
  }

  async function loadYouTubeBrain() {
    try {
      const response = await apiFetch(API + "/api/youtube/brain");
      const data = await response.json();
      if (response.ok) setYoutubeBrain(data);
    } catch { /* Brain context is optional until a channel is connected. */ }
  }

  async function loadYouTubeInsights() {
    try {
      const response = await apiFetch(API + "/api/youtube/insights?days=30");
      const data = await response.json();
      if (response.ok) setYoutubeInsights(data);
    } catch { /* Insights are supplementary; the main channel dashboard remains available. */ }
  }

  async function loadYouTubeContent() {
    try {
      const response = await apiFetch(API + "/api/youtube/content-performance?days=28&limit=20");
      const data = await response.json();
      if (response.ok) setYoutubeContent(data);
      else setYoutubeContent({available:false,message:data.detail || "Per-video analytics are not available."});
    } catch { setYoutubeContent({available:false,message:"Could not load per-video analytics."}); }
  }

  async function setYouTubeMonitoringEnabled(enabled: boolean) {
    setYoutubeBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/youtube/monitoring", {method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({enabled})});
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not update monitoring preference.");
      setYoutubeMonitoring(data);
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not update monitoring preference."); }
    finally { setYoutubeBusy(false); }
  }

  async function connectYouTube() {
    setYoutubeBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/youtube/connect");
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "YouTube connection is not configured.");
      window.location.href = data.authorization_url;
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not start YouTube authorization."); setYoutubeBusy(false); }
  }

  async function refreshYouTubeOverview() {
    setYoutubeBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/youtube/overview");
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not load channel analytics.");
      setYoutubeOverview(data);
      await Promise.all([loadYouTubeInsights(), loadYouTubeContent(), loadYouTubeBrain()]);
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not load YouTube analytics."); }
    finally { setYoutubeBusy(false); }
  }

  async function searchYouTubeTrends() {
    if (!youtubeTrendQuery.trim()) return;
    setYoutubeBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/youtube/trend-brief", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({query:youtubeTrendQuery.trim(),region:"IN"}) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not research trends.");
      setYoutubeTrendResults(data.research?.videos || []);
      setYoutubeTrendBrief(data.brief || "");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not research YouTube trends."); }
    finally { setYoutubeBusy(false); }
  }

  async function buildYouTubeStrategy() {
    setYoutubeBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/youtube/strategy", {
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({topic:youtubeTrendQuery.trim(),region:"IN"})
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not build channel strategy.");
      setYoutubeStrategy(data.strategy || "");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not build channel strategy."); }
    finally { setYoutubeBusy(false); }
  }

  function useYouTubeStrategyInAutoStudio() {
    if (!youtubeStrategy) return;
    setAutoPrompt(youtubeStrategy);
    setActive("Auto Studio");
    setNotice("Channel strategy copied into Auto Studio. Review the production brief, then start when ready.");
  }

  async function generateYouTubeTitles() {
    if (!youtubeTitleTopic.trim()) return;
    setYoutubeBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/youtube/title-ideas", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({topic:youtubeTitleTopic.trim()}) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not generate title ideas.");
      setYoutubeTitleIdeas(data.ideas || "");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not generate title ideas."); }
    finally { setYoutubeBusy(false); }
  }

  async function disconnectYouTube() {
    if (!window.confirm("Disconnect this YouTube channel from AI Faceless Studio?")) return;
    setYoutubeBusy(true);
    try {
      const response = await apiFetch(API + "/api/youtube/connection", {method:"DELETE"});
      if (!response.ok) throw new Error("Could not disconnect YouTube.");
      setYoutubeStatus({configured:true,connected:false,channel:null,access:"read-only"});
      setYoutubeOverview(null);
      setYoutubeInsights(null);
      setYoutubeBrain(null);
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not disconnect YouTube."); }
    finally { setYoutubeBusy(false); }
  }

  useEffect(() => {
    if (!autoJobId) return;
    let cancelled = false;
    const refresh = async () => {
      try {
        const response = await apiFetch(API + '/api/auto/jobs/' + autoJobId);
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || 'Could not refresh Auto Studio progress.');
        if (cancelled) return;
        setAutoJob(data.job);
        const retryRunning = (Object.values(data.job.details?.scene_retries ?? {}) as SceneRetry[]).some((retry) => retry.status === 'queued' || retry.status === 'running');
        if ((['completed', 'failed', 'cancelled', 'interrupted'].includes(data.job.status)) && !retryRunning) setAutoJobId(null);
      } catch (error) { if (!cancelled) setNotice(error instanceof Error ? error.message : 'Could not refresh Auto Studio progress.'); }
    };
    void refresh();
    const timer = window.setInterval(() => void refresh(), 8000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [autoJobId]);
  useEffect(() => {
    if (active !== 'Auto Studio' || !userId || autoJobId) return;
    let cancelled = false;
    void apiFetch(API + '/api/auto/jobs').then(response => response.json()).then(data => {
      if (cancelled) return;
      const running = (data.jobs || []).find((job: { id: string; status: string }) => job.status === 'queued' || job.status === 'running');
      if (running) { setAutoJob(running); setAutoJobId(running.id); }
    }).catch(() => undefined);
    return () => { cancelled = true; };
  }, [active, userId, autoJobId]);
  useEffect(() => {
    if (active !== "Auto Studio" || !userId) return;
    let cancelled = false;
    const refresh = async () => {
      try {
        const response = await apiFetch(API + "/api/operations/overview");
        const data = await response.json();
        if (response.ok && !cancelled) setOperationsOverview(data);
        const incidentResponse = await apiFetch(API + "/api/operations/incidents");
        const incidentData = await incidentResponse.json();
        if (incidentResponse.ok && !cancelled) setOperationsIncidents(incidentData.incidents || []);
        const analyticsResponse = await apiFetch(API + "/api/operations/analytics");
        const analyticsData = await analyticsResponse.json();
        if (analyticsResponse.ok && !cancelled) setOperationsAnalytics(analyticsData);
      } catch { /* Operations metrics are supplementary to production controls. */ }
    };
    void refresh();
    const timer = window.setInterval(() => void refresh(), 15000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [active, userId]);
  async function approveSceneRetry(sceneNumber: number) {
    if (!autoJob?.id || !window.confirm(`Approve regeneration of scene ${sceneNumber}? This submits one new video-generation request and may use provider credits. The final MP4 will need to be rebuilt afterward.`)) return;
    setSceneRetryBusy(sceneNumber); setNotice("");
    try {
      const response = await apiFetch(API + "/api/auto/jobs/" + autoJob.id + "/scene-retry", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scene_number: sceneNumber, approved: true }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not approve this scene retry.");
      const refreshed = await apiFetch(API + "/api/auto/jobs/" + autoJob.id);
      const refreshedData = await refreshed.json();
      if (refreshed.ok) setAutoJob(refreshedData.job);
      setAutoJobId(autoJob.id);
      setNotice(data.message || "Approved scene retry queued.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not approve this scene retry."); }
    finally { setSceneRetryBusy(null); }
  }

  async function cancelAutoProduction() {
    if (!autoJob?.id || !window.confirm("Cancel this Auto Studio production? It will stop at the next safe checkpoint; provider work already submitted may still finish.")) return;
    setNotice("");
    try {
      const response = await apiFetch(API + "/api/auto/jobs/" + autoJob.id + "/cancel", { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not cancel Auto Studio production.");
      setAutoJob(data.job);
      if (["cancelled", "completed", "failed", "interrupted"].includes(data.job.status)) setAutoJobId(null);
      setNotice(data.message || "Cancellation requested.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not cancel Auto Studio production."); }
  }

  async function createAutoProduction() {
    if (!autoPrompt.trim()) { setNotice('Describe what you want to create first.'); return; }
    setAutoBusy(true); setAutoResult(null); setAutoJob(null); setAutoJobId(null); setNotice('');
    try {
      const response = await apiFetch(API + '/api/auto/jobs', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt: autoPrompt.trim(), style: autoStyle, output_format: autoFormat }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : data.detail?.message || "Auto Studio could not start production.");
      setAutoJob(data.job); setAutoJobId(data.job.id);
      setNotice('Auto Studio production started. You can return later to check its saved progress.');
    } catch (error) { setNotice(error instanceof Error ? error.message : 'Auto Studio could not start production.'); }
    finally { setAutoBusy(false); }
  }

async function createClip() {
    if (!clipSourceAssetId) { setNotice("Choose a privately archived video from My Assets first."); return; }
    setClipBusy(true); setClipResult(null); setNotice("");
    try {
      const response = await apiFetch(API + "/api/clips", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          source_asset_id: clipSourceAssetId,
          start_seconds: Number(clipStartSeconds),
          duration_seconds: Number(clipDurationSeconds),
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not render this clip.");
      setClipResult(data.asset);
      setAssets(current => [data.asset, ...current.filter(asset => asset.id !== data.asset.id)]);
      setNotice(data.message || "Clip rendered and saved to My Assets.");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not render this clip.");
    } finally { setClipBusy(false); }
  }


  function handoffGame(target: GameHandoff, brief: string, projectId: string | null) {
    const project = projects.find(item => item.id === projectId);
    setSelectedProjectId(projectId || "");
    setCharacterReference(project?.character_reference || null);
    setWorldReference(project?.world_reference || null);
    if (target === "Character Studio" || target === "World Studio") {
      setProfileBrief(brief.slice(0, 2000));
      setStudioProfile(null);
    } else if (target === "Story Studio" || target === "Storyboard Studio") {
      setStoryBrief(brief);
      setStoryResult(null);
      setStoryboard(null);
    } else if (target === "Image Studio") {
      setImagePrompt(brief);
      setGeneratedImage(null);
    }
    setActive(target); setMenuOpen(false);
    setNotice(`Game Studio brief sent to ${target}.`);
  }

  async function apiFetch(input: RequestInfo | URL, init: RequestInit = {}) {
    if (!supabase) throw new Error("Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY to enable sign-in.");
    const { data } = await supabase.auth.getSession();
    const token = data.session?.access_token;
    if (!token) throw new Error("Sign in to continue.");
    const headers = new Headers(init.headers);
    headers.set("Authorization", `Bearer ${token}`);
    return fetch(input, { ...init, headers });
  }

  async function loadProductionBoard(projectId: string) {
    if (!projectId) { setProductionBoard(null); return; }
    setProductionBusy(true);
    try {
      const response = await apiFetch(API + "/api/projects/" + projectId + "/production");
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not load production board.");
      const board = data.board as ProductionBoard | null;
      setProductionBoard(board);
      setProductionTitle(board?.title || ((projects.find(project => project.id === projectId)?.name || "Project") + " production"));
      setProductionStatus(board?.status || "planning");
      setProductionNotes(board?.notes || "");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not load production board."); }
    finally { setProductionBusy(false); }
  }
  async function prepareYouTubePublishPackage() {
    if (!renderResult?.asset?.id || !youtubePackageTitle.trim()) return;
    setYoutubePackageBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/youtube/publish-package", {
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({video_asset_id:renderResult.asset.id,title:youtubePackageTitle.trim(),description:youtubePackageDescription.trim(),privacy_status:"private"})
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not prepare the YouTube package.");
      setYoutubePackageResult(data);
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not prepare the YouTube package."); }
    finally { setYoutubePackageBusy(false); }
  }

  async function renderProductionVideo() {
    if (!selectedProjectId || !renderSelectedIds.length) { setNotice("Choose at least one archived project video to render."); return; }
    setRenderBusy(true); setRenderResult(null); setNotice("");
    try {
      const response = await apiFetch(API + "/api/projects/" + selectedProjectId + "/render", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ asset_ids: renderSelectedIds, audio_asset_id: renderAudioId || null, music_asset_id: renderMusicId || null, ratio: videoRatio }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Final video rendering failed.");
      setRenderResult(data);
      setAssets(current => [data.asset, ...current.filter(asset => asset.id !== data.asset.id)]);
      setNotice("Final MP4 rendered and archived in My Assets.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Final video rendering failed."); }
    finally { setRenderBusy(false); }
  }

  async function saveProductionBoard(itemsOverride?: ProductionItem[]) {
    if (!selectedProjectId) { setNotice("Choose a project before saving its production pipeline."); return; }
    setProductionBusy(true);
    try {
      const response = await apiFetch(API + "/api/projects/" + selectedProjectId + "/production", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title: productionTitle.trim() || "Production board", status: productionStatus, notes: productionNotes, items: itemsOverride || productionBoard?.items || [] }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not save production board.");
      setProductionBoard(data.board); setNotice("Production pipeline saved.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not save production board."); }
    finally { setProductionBusy(false); }
  }
  async function refineProductionBoard(apply = false) {
    if (!selectedProjectId || refineInstruction.trim().length < 5) return;
    setRefineBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/projects/" + selectedProjectId + "/refine", {
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({instruction:refineInstruction.trim(),apply,revision:apply ? refinePreview : undefined})
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not refine the production board.");
      if (data.applied) {
        const board = data.board;
        setProductionBoard(board); setProductionTitle(board.title); setProductionStatus(board.status); setProductionNotes(board.notes);
        setRefinePreview(null); setNotice("AI production revision saved.");
      } else {
        setRefinePreview(data.preview);
      }
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not refine the production board."); }
    finally { setRefineBusy(false); }
  }

  function addProductionItem() {
    if (!productionItemTitle.trim()) { setNotice("Add a scene or task title first."); return; }
    const items = [...(productionBoard?.items || []), { id: crypto.randomUUID(), scene_number: (productionBoard?.items.length || 0) + 1, title: productionItemTitle.trim(), description: productionItemDescription.trim(), duration_seconds: Math.max(1, Math.min(3600, Number(productionItemDuration) || 10)), transition: productionItemTransition, status: "planned" as const, asset_ids: productionItemAssets, narration: productionItemNarration.trim() }];
    setProductionBoard(current => current ? { ...current, items } : { project_id: selectedProjectId, title: productionTitle || "Production board", status: productionStatus, items, notes: productionNotes, updated_at: new Date().toISOString() });
    setProductionItemTitle(""); setProductionItemDescription(""); setProductionItemNarration(""); setProductionItemAssets([]);
  }
  function updateProductionItem(itemId: string, patch: Partial<ProductionItem>) {
    setProductionBoard(current => current ? { ...current, items: current.items.map(item => item.id === itemId ? { ...item, ...patch } : item) } : current);
  }

  async function sendMagicLink() {
    if (!supabase) { setAuthMessage("Authentication is not configured. Add the Supabase public URL and anon key to the web environment."); return; }
    if (!authEmail.trim()) { setAuthMessage("Enter your email address first."); return; }
    setAuthBusy(true); setAuthMessage("");
    try {
      const { error } = await supabase.auth.signInWithOtp({ email: authEmail.trim() });
      if (error) throw error;
      setAuthMessage("Check your email for a sign-in link. Return here after confirming it.");
    } catch (error) {
      setAuthMessage(error instanceof Error ? error.message : "Could not send the sign-in link.");
    } finally { setAuthBusy(false); }
  }

  async function signOut() {
    if (!supabase) return;
    await supabase.auth.signOut();
    setUserId(null); setProjects([]); setAssets([]); setAssetFolders([]); setSelectedAssetIds([]); setChatConversations([]); setChatConversationId(null); setChatMessages([]); setAuthMessage("You are signed out.");
  }

  useEffect(() => {
    if (!supabase) return;
    // Track the active account in this subscription so private UI state is cleared
    // on logout or account changes, outside the data-loading effect.
    let currentUserId: string | null | undefined;
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      const nextUserId = session?.user.id || null;
      if (currentUserId !== nextUserId) {
        setProjects([]);
        setAssets([]);
        setAssetFolders([]);
        setSelectedAssetIds([]);
        setChatConversations([]);
        setChatConversationId(null);
        setChatMessages([]);
        currentUserId = nextUserId;
      }
      setUserId(nextUserId);
      setAuthReady(true);
    });
    supabase.auth.getSession().then(({ data }) => {
      // Do not overwrite a newer auth event if it arrived before getSession resolved.
      if (currentUserId !== undefined) return;
      currentUserId = data.session?.user.id || null;
      setUserId(currentUserId);
      setAuthReady(true);
    });
    return () => subscription.unsubscribe();
  }, []);

  useEffect(() => {
    let cancelled = false;

    fetch(API + "/api/video/providers")
      .then(response => response.json())
      .then(data => { if (!cancelled) setVideoProviderReady(Boolean(data.runway?.configured)); })
      .catch(() => { if (!cancelled) setVideoProviderReady(false); });
    fetch(API + "/api/storage/status")
      .then(response => response.json())
      .then(data => { if (!cancelled) setStorageReady(Boolean(data.configured)); })
      .catch(() => { if (!cancelled) setStorageReady(false); });
    fetch(API + "/api/chat/status")
      .then(response => response.json())
      .then(data => { if (!cancelled) setChatProviderReady(Boolean(data.configured)); })
      .catch(() => { if (!cancelled) setChatProviderReady(false); });
    fetch(API + "/api/image/status")
      .then(response => response.json())
      .then(data => { if (!cancelled) setImageProviderReady(Boolean(data.configured)); })
      .catch(() => { if (!cancelled) setImageProviderReady(false); });
    fetch(API + "/api/audio/status")
      .then(response => response.json())
      .then(data => { if (!cancelled) setAudioProviderReady(Boolean(data.configured)); })
      .catch(() => { if (!cancelled) setAudioProviderReady(false); });

    // Account transitions clear private state in the Supabase auth listener above.
    // This effect only loads data for an authenticated account.
    if (!userId) {
      return () => {
        cancelled = true;
      };
    }

    apiFetch(API + "/api/chat/conversations")
      .then(async response => {
        if (!response.ok) throw new Error("Conversations could not be loaded.");
        const data = await response.json();
        if (!cancelled) setChatConversations(data.conversations || []);
      })
      .catch(() => {
        if (!cancelled) setChatConversations([]);
      });

    apiFetch(API + "/api/projects")
      .then(async response => {
        if (!response.ok) throw new Error("Projects could not be loaded.");
        const data = await response.json();
        if (!cancelled) setProjects(data.projects || []);
      })
      .catch(error => {
        if (!cancelled) setNotice(error instanceof Error ? error.message : "Projects could not be loaded.");
      });

    apiFetch(API + "/api/assets")
      .then(async response => {
        if (!response.ok) throw new Error("Assets could not be loaded.");
        const data = await response.json();
        if (!cancelled) setAssets(data.assets || []);
      })
      .catch(() => {
        if (!cancelled) setAssets([]);
      });

    apiFetch(API + "/api/asset-folders")
      .then(async response => {
        if (!response.ok) throw new Error("Folders could not be loaded.");
        const data = await response.json();
        if (!cancelled) setAssetFolders(data.folders || []);
      })
      .catch(() => {
        if (!cancelled) setAssetFolders([]);
      });

    return () => {
      cancelled = true;
    };
  }, [userId]);

  async function openChatConversation(conversationId: string) {
    setChatLoading(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/chat/conversations/" + conversationId);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not open conversation.");
      setChatConversationId(conversationId); setChatMessages(data.messages || []); setActive("Chat Studio");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not open conversation."); }
    finally { setChatLoading(false); }
  }

  async function sendChatMessage() {
    const content = chatDraft.trim();
    if (!content || chatBusy) return;
    if (!userId) { setNotice("Sign in to use private chat."); return; }
    setChatBusy(true); setNotice("");
    try {
      let conversationId = chatConversationId;
      if (!conversationId) {
        const created = await apiFetch(API + "/api/chat/conversations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title: content.slice(0, 70) }) });
        const createdData = await created.json();
        if (!created.ok) throw new Error(createdData.detail || "Could not start conversation.");
        conversationId = createdData.conversation.id;
        setChatConversationId(conversationId);
      }
      const optimistic: ChatMessage = { id: "pending-" + Date.now(), role: "user", content, created_at: new Date().toISOString() };
      setChatMessages(current => [...current, optimistic]); setChatDraft("");
      const response = await apiFetch(API + "/api/chat/conversations/" + conversationId + "/messages", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "The assistant could not reply. Your message may have been saved.");
      const detail = await apiFetch(API + "/api/chat/conversations/" + conversationId);
      const conversationData = await detail.json();
      if (detail.ok) setChatMessages(conversationData.messages || []);
      setChatConversations(current => [conversationData.conversation || { id: conversationId, title: content.slice(0,70), created_at: new Date().toISOString(), updated_at: new Date().toISOString() }, ...current.filter(item => item.id !== conversationId)]);
    } catch (error) { setNotice(error instanceof Error ? error.message : "Chat request failed."); }
    finally { setChatBusy(false); }
  }

  async function deleteChat(conversationId: string) {
    if (!window.confirm("Delete this conversation and its messages?")) return;
    try {
      const response = await apiFetch(API + "/api/chat/conversations/" + conversationId, { method: "DELETE" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not delete conversation.");
      setChatConversations(current => current.filter(item => item.id !== conversationId));
      if (chatConversationId === conversationId) { setChatConversationId(null); setChatMessages([]); }
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not delete conversation."); }
  }

  async function startProject() {
    if (idea.trim().length < 3) { setNotice("Add at least 3 characters describing your project."); return; }
    setBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/projects", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ brief: idea.trim() }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Project creation failed.");
      setProjects(current => [data.project, ...current]); setIdea(""); setActive("My Projects");
      setNotice("Project saved successfully.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not reach the API."); }
    finally { setBusy(false); }
  }

  async function updateAssetDetails(assetId: string, updates: { name?: string; project_id?: string | null; folder_id?: string | null; tags?: string[]; is_favorite?: boolean }) {
    setAssetBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/assets/" + assetId, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(updates) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not update this asset.");
      setAssets(current => current.map(asset => asset.id === assetId ? data.asset : asset));
      setEditingAssetId(null); setNotice("Asset details updated.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not update this asset."); }
    finally { setAssetBusy(false); }
  }

  async function createAssetFolder() {
    if (!newFolderName.trim()) return;
    setFolderBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/asset-folders", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: newFolderName.trim() }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not create folder.");
      setAssetFolders(current => [...current, data.folder].sort((a, b) => a.name.localeCompare(b.name)));
      setNewFolderName(""); setNotice("Folder created.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not create folder."); }
    finally { setFolderBusy(false); }
  }

  async function renameAssetFolder(folder: AssetFolder) {
    const nextName = window.prompt("Rename folder", folder.name);
    if (nextName === null || !nextName.trim() || nextName.trim() === folder.name) return;
    setFolderBusy(true);
    try {
      const response = await apiFetch(API + "/api/asset-folders/" + folder.id, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: nextName.trim() }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not rename folder.");
      setAssetFolders(current => current.map(item => item.id === folder.id ? { ...item, ...data.folder } : item));
      setNotice("Folder renamed.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not rename folder."); }
    finally { setFolderBusy(false); }
  }

  async function removeAssetFolder(folder: AssetFolder) {
    if (!window.confirm("Delete this folder? Its assets and stored files will be kept and moved to Unfiled.")) return;
    setFolderBusy(true);
    try {
      const response = await apiFetch(API + "/api/asset-folders/" + folder.id, { method: "DELETE" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not delete folder.");
      setAssetFolders(current => current.filter(item => item.id !== folder.id));
      setAssets(current => current.map(asset => asset.folder_id === folder.id ? { ...asset, folder_id: null } : asset));
      if (assetFolderFilter === folder.id) setAssetFolderFilter("all");
      setNotice("Folder deleted. Assets were preserved.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not delete folder."); }
    finally { setFolderBusy(false); }
  }

  async function updateSelectedAssets(updates: { project_id?: string | null; folder_id?: string | null; is_favorite?: boolean }) {
    if (!selectedAssetIds.length) return;
    setAssetBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/assets/bulk-update", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ asset_ids: selectedAssetIds, ...updates }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Bulk update failed.");
      setAssets(current => current.map(asset => data.assets.find((updated: Asset) => updated.id === asset.id) || asset));
      setSelectedAssetIds([]); setNotice(data.updated_count + " assets updated.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Bulk update failed."); }
    finally { setAssetBusy(false); }
  }

  async function deleteSelectedAssets() {
    if (!selectedAssetIds.length) return;
    setAssetBusy(true); setNotice("");
    const deleted: string[] = [];
    const failures: string[] = [];
    for (const assetId of selectedAssetIds) {
      try {
        const response = await apiFetch(API + "/api/assets/" + assetId, { method: "DELETE" });
        if (!response.ok) { const data = await response.json(); throw new Error(data.detail || "Delete failed."); }
        deleted.push(assetId);
      } catch (error) { failures.push(error instanceof Error ? error.message : "Delete failed."); }
    }
    setAssets(current => current.filter(asset => !deleted.includes(asset.id)));
    setSelectedAssetIds(current => current.filter(id => !deleted.includes(id)));
    setBulkDeleteConfirm(false); setAssetBusy(false);
    setNotice(deleted.length + " assets deleted." + (failures.length ? " " + failures.length + " could not be deleted: " + failures[0] : ""));
  }

  async function deleteAsset(assetId: string) {
    setAssetBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/assets/" + assetId, { method: "DELETE" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not delete this asset.");
      setAssets(current => current.filter(asset => asset.id !== assetId));
      setConfirmDeleteAssetId(null); setEditingAssetId(null);
      setNotice(data.stored_file_deleted ? "Asset and private stored file deleted." : "Asset reference deleted.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not delete this asset."); }
    finally { setAssetBusy(false); }
  }

  async function updateProjectDetails(projectId: string) {
    if (!projectNameDraft.trim() || projectBriefDraft.trim().length < 3) { setNotice("Add a project name and a brief of at least 3 characters."); return; }
    setProjectBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/projects/" + projectId, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: projectNameDraft.trim(), brief: projectBriefDraft.trim() }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not update this project.");
      setProjects(current => current.map(project => project.id === projectId ? data.project : project));
      setEditingProjectId(null); setNotice("Project updated.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not update this project."); }
    finally { setProjectBusy(false); }
  }

  async function deleteProject(projectId: string) {
    setProjectBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/projects/" + projectId, { method: "DELETE" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not delete this project.");
      setProjects(current => current.filter(project => project.id !== projectId));
      setAssets(current => current.map(asset => asset.project_id === projectId ? { ...asset, project_id: null } : asset));
      if (selectedProjectId === projectId) setSelectedProjectId("");
      setEditingProjectId(null); setConfirmDeleteProjectId(null);
      setNotice("Project deleted. Its saved assets were preserved and moved to Unassigned.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not delete this project."); }
    finally { setProjectBusy(false); }
  }

  async function saveAsset(assetType: Asset["asset_type"], name: string, sourceUrl: string, provider: string, prompt: string, metadata: Record<string, unknown> = {}) {
    if (!sourceUrl) return;
    setSavingAsset(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/assets", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, asset_type: assetType, source_url: sourceUrl, project_id: selectedProjectId || null, provider, prompt, metadata })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not save this asset.");
      setAssets(current => [data.asset, ...current]);
      setNotice("Asset reference saved to My Assets.");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not save this asset.");
    } finally {
      setSavingAsset(false);
    }
  }

  async function generateStory() {
    if (storyBrief.trim().length < 5) { setNotice("Describe your story idea before generating."); return; }
    setStoryGenerationBusy(true); setNotice(""); setStoryResult(null);
    try {
      const response = await apiFetch(API + "/api/story/generate", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ concept: storyBrief.trim(), genre: storyGenre, tone: storyTone, audience: storyAudience, format: storyFormat, target_length: storyTargetLength })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Story generation failed.");
      setStoryResult(data.story);
      setActive("Story Studio");
      setNotice(data.mode === "setup" ? "A structured story scaffold is ready. Configure the AI provider for a full generated story draft." : "Your original story draft is ready. Review and edit it before production.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not reach Story Studio."); }
    finally { setStoryGenerationBusy(false); }
  }

  async function saveStoryDocument() {
    if (!storyResult) return;
    if (!selectedProjectId) { setNotice("Choose a project first to save this story."); return; }
    setStorySaveBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/story-documents", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: storyResult.title, project_id: selectedProjectId, story: storyResult })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not save this story.");
      setNotice("Story saved to the selected project. You can load it again from Story Studio.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not save this story."); }
    finally { setStorySaveBusy(false); }
  }

  async function loadLatestStoryDocument() {
    if (!selectedProjectId) { setNotice("Choose a project first to load its saved story."); return; }
    setStoryLoadBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/story-documents?project_id=" + encodeURIComponent(selectedProjectId));
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not load saved stories.");
      const latest = (data.documents as SavedStoryDocument[])[0];
      if (!latest) { setNotice("There are no saved stories in this project yet."); return; }
      setStoryResult(latest.story);
      setStoryBrief(latest.story.title + "\n\n" + latest.story.logline);
      setActive("Story Studio");
      setNotice("Loaded saved story: " + latest.title);
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not load saved story."); }
    finally { setStoryLoadBusy(false); }
  }

  async function generateStoryboard() {
    if (storyBrief.trim().length < 5) { setNotice("Describe the story before generating scenes."); return; }
    setStoryBusy(true); setNotice(""); setStoryboard(null);
    try {
      const response = await apiFetch(API + "/api/storyboard/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ brief: storyBrief.trim(), scene_count: 6, project_id: selectedProjectId || null, character_reference: characterReference, world_reference: worldReference }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Storyboard generation failed.");
      setStoryboard(data); setActive("Storyboard Studio");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not reach Storyboard Studio."); }
    finally { setStoryBusy(false); }
  }

  async function generateStoryboardSceneImage(scene: Storyboard["scenes"][number]) {
    setSceneImageBusy(current => ({ ...current, [scene.scene_number]: true }));
    setNotice("");
    try {
      const response = await apiFetch(API + "/api/storyboard/scene-image", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scene_number: scene.scene_number, title: scene.title, visual: scene.visual,
          project_id: selectedProjectId || storyboard?.project_id || null,
          style: imageStyle, size: imageSize,
          character_reference: characterReference, world_reference: worldReference
        })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not generate this storyboard frame.");
      setStoryboard(current => current ? {
        ...current,
        scenes: current.scenes.map(item => item.scene_number === scene.scene_number ? { ...item, image_url: data.image_url } : item)
      } : current);
      if (data.asset) setAssets(current => [data.asset, ...current]);
      setNotice(data.stored ? `Scene ${scene.scene_number} frame generated and archived.` : `Scene ${scene.scene_number} frame generated. Provider links may expire; configure private storage for durable archival.`);
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not generate the storyboard frame."); }
    finally { setSceneImageBusy(current => ({ ...current, [scene.scene_number]: false })); }
  }

  async function generateProfileReferenceImage() {
    if (!studioProfile) return;
    const kind = active === "Character Studio" ? "character" : "world";
    setProfileImageBusy(true); setNotice("");
    try {
      const prompt = kind === "character"
        ? `Create a polished character reference sheet for ${studioProfile.name}. Show a clear full-body primary view and a few consistent detail views of the same character. Reference brief: ${studioProfile.brief}. Preserve the same face, silhouette, clothing, colors and signature accessories. Clean neutral presentation, no labels or text.`
        : `Create an environment concept reference sheet for ${studioProfile.name}. Show a wide establishing environment view plus clear foreground, midground and background details. Reference brief: ${studioProfile.brief}. Preserve consistent geography, landmarks, lighting and palette. No labels or text.`;
      const response = await apiFetch(API + "/api/image/generate", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt, size: "1536x1024", style: imageStyle, project_id: selectedProjectId || null, character_reference: kind === "character" ? studioProfile : characterReference, world_reference: kind === "world" ? studioProfile : worldReference })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not generate the reference image.");
      setGeneratedImage(data);
      if (data.asset) setAssets(current => [data.asset, ...current]);
      setActive("Image Studio");
      setNotice(data.stored ? "Reference image generated and archived in My Assets." : "Reference image generated. Archive it to private storage before relying on a provider-hosted link.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not generate the reference image."); }
    finally { setProfileImageBusy(false); }
  }

  async function generateImage() {
    if (imagePrompt.trim().length < 5) { setNotice("Describe the image you want to create."); return; }
    setImageBusy(true); setNotice(""); setGeneratedImage(null);
    try {
      const response = await apiFetch(API + "/api/image/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt: imagePrompt.trim(), size: imageSize, style: imageStyle, project_id: selectedProjectId || null, character_reference: characterReference, world_reference: worldReference }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Image generation failed.");
      setGeneratedImage(data); if (data.asset) setAssets(current => [data.asset, ...current]); setActive("Image Studio");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not reach the Image Studio API."); }
    finally { setImageBusy(false); }
  }

  async function buildStudioProfile(kind: "character" | "world") {
    if (profileBrief.trim().length < 5) { setNotice("Describe the character or environment first."); return; }
    setProfileBusy(true); setNotice(""); setStudioProfile(null);
    try {
      const response = await apiFetch(API + `/api/${kind}/profile`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ brief: profileBrief.trim(), style: profileStyle }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Profile creation failed.");
      setStudioProfile(data.profile); if (kind === "character") setCharacterReference(data.profile); else setWorldReference(data.profile); setActive(kind === "character" ? "Character Studio" : "World Studio");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not reach the profile builder API."); }
    finally { setProfileBusy(false); }
  }

  async function selectProjectForReferences(projectId: string) {
    setSelectedProjectId(projectId);
    try {
      const response = await apiFetch(API + `/api/projects/${projectId}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not load project references.");
      setCharacterReference(data.project.character_reference || null);
      setWorldReference(data.project.world_reference || null);
      setNotice("Project loaded. Its saved character and world references are ready for connected studios.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not load project references."); }
  }

  async function saveReferenceToProject() {
    if (!selectedProjectId || !studioProfile) { setNotice("Choose a project and build a profile first."); return; }
    const kind = active === "Character Studio" ? "character" : "world";
    setSavingReference(true); setNotice("");
    try {
      const response = await apiFetch(API + `/api/projects/${selectedProjectId}/references`, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reference_kind: kind, profile: studioProfile })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not save this reference.");
      setProjects(current => current.map(project => project.id === selectedProjectId ? data.project : project));
      setNotice(`${kind === "character" ? "Character" : "World"} reference saved to project.`);
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not save the reference."); }
    finally { setSavingReference(false); }
  }

  async function generateVideoClip() {
    const shot = animationPlan?.shots.find(item => item.scene_number === selectedShotNumber);
    if (!shot) { setNotice("Create an animation plan and select a shot first."); return; }
    setVideoBusy(true); setNotice(""); setVideoTask(null);
    try {
      const response = await apiFetch(API + "/api/video/generate", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: videoPromptOverride.trim() || shot.animation_prompt, ratio: videoRatio })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Video generation could not start.");
      setVideoTask(data);
      setNotice("Video task submitted. Check its status below.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not start video generation."); }
    finally { setVideoBusy(false); }
  }

  async function generateVideoFromPrompt() {
    const prompt = videoPromptOverride.trim();
    if (prompt.length < 5) { setNotice("Write a video prompt before starting generation."); return; }
    setVideoBusy(true); setNotice(""); setVideoTask(null);
    try {
      const response = await apiFetch(API + "/api/video/generate", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt, ratio: videoRatio })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Video generation could not start.");
      setVideoTask(data);
      setNotice("Video task submitted. Refresh its status to check progress.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not start video generation."); }
    finally { setVideoBusy(false); }
  }

  async function refreshVideoTask() {
    if (!videoTask?.task_id) return;
    setVideoBusy(true);
    try {
      const response = await apiFetch(API + `/api/video/tasks/${videoTask.task_id}?provider=${encodeURIComponent(videoTask.provider)}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not retrieve video task.");
      setVideoTask(current => current ? { ...current, ...data } : data);
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not refresh video task."); }
    finally { setVideoBusy(false); }
  }

  async function archiveVideoTask() {
    if (!videoTask?.task_id || videoTask.status !== "SUCCEEDED") return;
    setVideoBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + `/api/video/tasks/${videoTask.task_id}/archive?provider=${encodeURIComponent(videoTask.provider)}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_id: selectedProjectId || null })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not archive this video.");
      setAssets(current => [data.asset, ...current.filter(asset => asset.id !== data.asset.id)]);
      setNotice("Video archived in private project storage.");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not archive this video.");
    } finally { setVideoBusy(false); }
  }

  async function generateAnimationPlan() {
    const brief = animationBrief.trim() || storyBrief.trim() || idea.trim();
    if (brief.length < 5) { setNotice("Add an animation brief or create a storyboard first."); return; }
    setAnimationBusy(true); setNotice(""); setAnimationPlan(null);
    try {
      const response = await apiFetch(API + "/api/animation/plan", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ brief, scenes: storyboard?.scenes || [] })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Animation planning failed.");
      setAnimationPlan(data); setActive("Animation Studio");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not reach Animation Studio."); }
    finally { setAnimationBusy(false); }
  }

  async function synthesizeNarration() {
    const text = audioPlan?.segments.map(segment => segment.narration).filter(Boolean).join("\n\n") || storyboard?.scenes.map(scene => scene.narration).filter(Boolean).join("\n\n") || audioBrief.trim();
    if (text.trim().length < 1) { setNotice("Create an audio plan or add narration text first."); return; }
    setAudioSynthesisBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/audio/synthesize", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, voice: audioVoice, response_format: audioFormat, project_id: selectedProjectId || null })
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || "Narration synthesis failed.");
      }
      const blob = await response.blob();
      if (audioOutputUrl) URL.revokeObjectURL(audioOutputUrl);
      setAudioOutputUrl(URL.createObjectURL(blob));
      if (response.headers.get("X-Audio-Stored") === "true") {
        const assetResponse = await apiFetch(API + "/api/assets");
        if (assetResponse.ok) {
          const data = await assetResponse.json();
          setAssets(data.assets || []);
        }
        setNotice("Narration generated and archived in private project storage.");
      } else {
        setNotice("Narration generated. It is available in this session; configure private storage to archive it permanently.");
      }
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not generate narration."); }
    finally { setAudioSynthesisBusy(false); }
  }

  async function generateAudioSubtitles() {
    const scenes = audioPlan?.segments || storyboard?.scenes || (audioBrief.trim() ? [{ narration: audioBrief.trim() }] : []);
    if (!scenes.length) { setNotice("Create a storyboard or add narration before exporting subtitles."); return; }
    setAudioSubtitleBusy(true); setNotice("");
    try {
      const response = await apiFetch(API + "/api/audio/subtitles", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenes })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Subtitle export failed.");
      setAudioSrt(data.srt || "");
      setNotice("Editable SRT subtitles created. Timing is estimated from narration length.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not create subtitles."); }
    finally { setAudioSubtitleBusy(false); }
  }

  async function generateAudioPlan() {
    const brief = audioBrief.trim() || storyBrief.trim() || idea.trim();
    if (brief.length < 5) { setNotice("Add an audio brief or create a storyboard first."); return; }
    setAudioBusy(true); setNotice(""); setAudioPlan(null);
    try {
      const response = await apiFetch(API + "/api/audio/plan", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ brief, scenes: storyboard?.scenes || [] })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Audio planning failed.");
      setAudioPlan(data); setActive("Audio Studio");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not reach Audio Studio."); }
    finally { setAudioBusy(false); }
  }

  async function planWithDirector() {
    if (idea.trim().length < 3) { setNotice("Describe your idea first, then ask the AI Director to plan it."); return; }
    setPlanning(true); setNotice(""); setPlan(null);
    try {
      const response = await apiFetch(API + "/api/director/plan", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ brief: idea.trim() }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "The AI Director could not create a plan.");
      setPlan(data.plan); setPlanSource(data.provider); setActive("AI Director");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not reach the AI Director API."); }
    finally { setPlanning(false); }
  }

  const estimatedAssetBytes = assets.reduce((total, asset) => total + Number(asset.metadata.size_bytes || 0), 0);
  const duplicateFingerprintCounts = assets.reduce((counts, asset) => {
    const fingerprint = String(asset.metadata.storage_key || asset.metadata.content_hash || asset.source_url || "");
    if (fingerprint) counts[fingerprint] = (counts[fingerprint] || 0) + 1;
    return counts;
  }, {} as Record<string, number>);
  const duplicateGroupCount = Object.values(duplicateFingerprintCounts).filter(count => count > 1).length;
  const visibleAssets = assets.filter(asset =>
    (assetTypeFilter === "all" || asset.asset_type === assetTypeFilter) &&
    (assetProjectFilter === "all" || (assetProjectFilter === "unassigned" ? !asset.project_id : asset.project_id === assetProjectFilter)) &&
    (assetFolderFilter === "all" || (assetFolderFilter === "unfiled" ? !asset.folder_id : asset.folder_id === assetFolderFilter)) &&
    (assetFavoriteFilter === "all" || (assetFavoriteFilter === "favorites" ? asset.is_favorite : !asset.is_favorite)) &&
    (asset.name + " " + asset.prompt + " " + asset.provider + " " + (asset.tags || []).join(" ")).toLowerCase().includes(assetSearch.toLowerCase())
  ).sort((a, b) => assetSort === "oldest" ? a.created_at.localeCompare(b.created_at) : assetSort === "name" ? a.name.localeCompare(b.name) : assetSort === "largest" ? Number(b.metadata.size_bytes || 0) - Number(a.metadata.size_bytes || 0) : b.created_at.localeCompare(a.created_at));
  return <main className="app-shell">
    <aside id="studio-sidebar" className={`sidebar ${menuOpen ? "sidebar-open" : ""}`}>
      <div className="brand"><div className="brand-mark"><Sparkles size={19}/></div><div><strong>AI FACELESS</strong><span>STUDIO</span></div><button className="icon-button close-menu" onClick={() => setMenuOpen(false)} aria-label="Close menu"><X size={18}/></button></div>
      <div className="workspace-label">WORKSPACE</div>
      <nav>{nav.map(item => <button key={item.label} className={`nav-item ${active === item.label ? "selected" : ""}`} aria-current={active === item.label ? "page" : undefined} onClick={() => {setActive(item.label);setMenuOpen(false);}}><item.icon size={18}/>{item.label}</button>)}</nav>
      <div className="sidebar-bottom"><button className="nav-item" onClick={() => setNotice("Provider settings are configured on the API server using environment variables.")}><Settings2 size={18}/> Settings</button><div className="profile"><div className="avatar">AF</div><div><strong>Creator workspace</strong><span>Local preview</span></div></div></div>
    </aside>
    {menuOpen && <button className="scrim" aria-label="Close navigation" onClick={() => setMenuOpen(false)}/>}
    <section className="main-area">
      <header className="topbar"><button className="icon-button mobile-menu" onClick={() => setMenuOpen(true)} aria-label="Open navigation" aria-controls="studio-sidebar" aria-expanded={menuOpen}><Menu/></button><div className="breadcrumb">Workspace <span>/</span> {active}</div><div className="top-actions"><div className="search-pill"><Search size={16}/><span>Search your studio</span><kbd>⌘ K</kbd></div><div className="avatar small-avatar">AF</div></div></header>
      <div className="content">
        <div hidden={active !== "Game Development Studio"}>
          <GameStudio key={userId || "guest"} api={API} authenticated={Boolean(userId)} request={apiFetch}
            projects={projects} assets={assets} onHandoff={handoffGame}/>
        </div>
        <section className="auth-panel">
          <div><span className="eyebrow">ACCOUNT SECURITY</span><h2>{userId ? "Your private workspace is active" : "Sign in to your studio"}</h2><p>{userId ? "Your saved projects and assets are linked to your account." : "Use a secure email sign-in link to access your saved projects and assets."}</p></div>
          {userId ? <button className="primary-button" onClick={() => void signOut()}>Sign out</button> : <div className="auth-controls"><input type="email" value={authEmail} onChange={e => setAuthEmail(e.target.value)} placeholder="you@example.com" aria-label="Email address" disabled={!authReady || authBusy}/><button className="primary-button" onClick={() => void sendMagicLink()} disabled={!authReady || authBusy || !supabase}>{authBusy ? "Sending…" : "Email me a sign-in link"}</button></div>}
          {authMessage && <p className="auth-message">{authMessage}</p>}
          {!supabase && <p className="auth-message">Supabase is not configured yet. Add the two public web environment variables to enable sign-in.</p>}
        </section>
        
        {active === "Plans & Usage" && <section className="idea-panel production-panel">
          <div className="panel-top"><div><span className="eyebrow">MEMBERSHIP</span><h2>Plans & usage</h2><p>Three free videos per 30-day period. Trials are optional and never convert into paid subscriptions automatically.</p></div><button className="secondary-button" onClick={() => void loadEntitlements()} disabled={entitlementBusy}>Refresh</button></div>
          {entitlement && <div className="production-board-fields">
            <div><span className="eyebrow">CURRENT PLAN</span><h3>{entitlement.plan_label}</h3></div>
            <div><span className="eyebrow">VIDEOS USED</span><h3>{entitlement.videos_used} / {entitlement.video_limit ?? "Configured quota"}</h3></div>
            <div><span className="eyebrow">REMAINING</span><h3>{entitlement.videos_remaining ?? "—"}</h3></div>
            <div><span className="eyebrow">RENEWAL / END</span><h3>{entitlement.period_ends_at ? new Date(entitlement.period_ends_at).toLocaleDateString() : "—"}</h3></div>
          </div>}
          <div className="plan-grid">
            <article className="plan-card"><span className="eyebrow">OPTION 1</span><h3>Trial</h3><p>7 days of PRO access, only when you choose to start it. Returns to Free automatically; no charge.</p><strong>7 days</strong><button className="primary-button" disabled={entitlementBusy || !entitlement?.trial_eligible || entitlement?.plan === "trial"} onClick={() => void submitEntitlementAction("/api/entitlements/trial/accept")}>{entitlement?.trial_eligible ? "Start optional trial" : "Trial already used"}</button></article>
            {(["jupiter","saturn","neptune"] as const).map((plan, index) => <article className="plan-card" key={plan}><span className="eyebrow">OPTION {index + 2}</span><h3>{plan[0].toUpperCase()+plan.slice(1)}</h3><p>Paid PRO tier. Video allowance and pricing are set by the studio administrator.</p><strong>{entitlement?.plan === plan ? "Active" : "Quota set by admin"}</strong><button className="secondary-button" disabled={entitlementBusy || entitlement?.plan === plan} onClick={() => void submitEntitlementAction("/api/entitlements/upgrade-request", {plan})}>Request upgrade</button></article>)}
          </div>
          <p className="plan-footnote">No automatic billing is enabled. Upgrade requests do not charge you or unlock paid features. Paid access requires administrator-confirmed, verified payment. Payment processing is not connected yet.</p>
          <div className="analytics-breakdown"><strong>Account notifications</strong>{entitlementNotifications.length ? entitlementNotifications.map((item: EntitlementNotification) => <div key={item.id}><span>{item.title}</span><span>{item.message}</span></div>) : <p>No plan notifications yet.</p>}</div>
        </section>}
        {active === "YouTube Intelligence" && <section className="idea-panel production-panel">
          <div className="panel-top"><div><span className="eyebrow">CHANNEL INTELLIGENCE</span><h2>Your YouTube channel, understood by your AI studio.</h2><p>Connect your channel to review recent uploads, track available analytics, research public topic trends, and generate original titles in your channel&apos;s style.</p></div><div className="sparkle-icon"><Youtube size={21}/></div></div>
          <div className="image-provider-row"><span className="module-status">{youtubeStatus?.connected ? "CHANNEL CONNECTED · READ ONLY" : "CHANNEL NOT CONNECTED"}</span><span className="subhead">No upload, edit, comment, or delete permissions are requested.</span></div>
          {!youtubeStatus?.connected ? <div className="production-board-fields"><p>{youtubeStatus?.configured === false ? "Google OAuth setup is required on the API server before connecting." : "Connect with the Google account that owns the channel."}</p><button onClick={() => void connectYouTube()} disabled={youtubeBusy || !userId}>Connect YouTube channel</button><button className="text-button" onClick={() => void loadYouTubeStatus()}>Check connection setup</button></div> : <>
            <div className="production-board-fields"><div><strong>{youtubeStatus.channel?.title}</strong><p className="subhead">Connected {youtubeStatus.channel?.connected_at || ""}</p></div><button onClick={() => void refreshYouTubeOverview()} disabled={youtubeBusy}>Refresh channel analytics</button><button className="text-button" onClick={() => void disconnectYouTube()} disabled={youtubeBusy}>Disconnect</button></div>
            <div className="video-task-status"><div className="panel-top"><div><span className="eyebrow">AI CHANNEL BRAIN</span><h3>Your channel&apos;s creative memory</h3><p>These insights are used as private planning context by AI Director, title suggestions and Auto Studio.</p></div><button className="text-button" onClick={() => void loadYouTubeBrain()} disabled={youtubeBusy}>Refresh brain</button></div>
              {youtubeBrain?.ready ? <><div className="direction-grid"><article className="direction-card"><span>TRACKED VIDEOS</span><strong>{youtubeBrain.tracked_video_count}</strong></article><article className="direction-card"><span>OBSERVATIONS</span><strong>{youtubeBrain.sample_count}</strong></article><article className="direction-card"><span>PROFILE WINDOW</span><strong>{youtubeBrain.window_days} days</strong></article></div><p><strong>Recurring title terms:</strong> {(youtubeBrain.style_profile?.common_title_terms||[]).map((item: YoutubeStyleTerm)=>item.term).join(" · ") || "Still learning"}</p><p><strong>Average title length:</strong> {youtubeBrain.style_profile?.average_title_words ?? "Not enough data"} words</p><h4>Evidence-led recommendations</h4><ul>{(youtubeBrain.recommendations||[]).map((item:string)=><li key={item}>{item}</li>)}</ul><h4>Top channel examples</h4><ul>{(youtubeBrain.top_videos||[]).slice(0,3).map((item: YoutubeVideo)=><li key={item.video_id}>{item.title} — {item.views.toLocaleString()} views</li>)}</ul></> : <p className="subhead">{youtubeBrain?.message || "Refresh channel analytics to start building your channel-specific creative memory."}</p>}
              <p className="plan-footnote">Channel context is private to your account. Performance patterns are directional evidence, not guarantees. AI-generated work remains original and does not copy titles or scripts.</p>
            </div>
            <div className="video-task-status"><strong>Scheduled channel monitoring</strong><p>Choose whether this app may refresh your channel metrics once per day. You can turn it off at any time.</p><div className="audio-action-row"><button onClick={() => void setYouTubeMonitoringEnabled(!youtubeMonitoring?.enabled)} disabled={youtubeBusy}>{youtubeMonitoring?.enabled ? "Turn daily monitoring off" : "Enable daily monitoring"}</button><span className="subhead">{youtubeMonitoring?.enabled ? "Enabled · owner opted in" : "Off · no scheduled checks"}</span></div><p className="subhead">{youtubeMonitoring?.last_success_at ? "Last successful check: " + new Date(youtubeMonitoring.last_success_at).toLocaleString() : "No scheduled check has completed yet."}{youtubeMonitoring?.last_error ? " · Last error: " + youtubeMonitoring.last_error : ""}</p></div>
            {youtubeOverview && <><div className="direction-grid"><article className="direction-card"><span>SUBSCRIBERS</span><strong>{youtubeOverview.channel.subscribers ?? "Hidden"}</strong></article><article className="direction-card"><span>CHANNEL VIEWS</span><strong>{youtubeOverview.channel.views.toLocaleString()}</strong></article><article className="direction-card"><span>VIDEOS</span><strong>{youtubeOverview.channel.video_count}</strong></article></div><h3>Video performance tracking</h3><p className="subhead">Each refresh records a private snapshot. Changes compare the latest refresh with the previous one; a first check establishes the baseline.</p><div className="module-grid">{(youtubeOverview.tracking || []).map((video: YoutubeVideo)=><article className="module-card" key={video.video_id}><h3>{video.title}</h3><p>{video.views.toLocaleString()} views · {video.likes.toLocaleString()} likes</p><strong>{video.view_change == null ? "Baseline saved" : (video.view_change >= 0 ? "+" : "") + video.view_change.toLocaleString() + " views since last check"}</strong><span className="card-link">Last checked {video.last_checked ? new Date(video.last_checked).toLocaleString() : "Not checked yet"}</span></article>)}</div><h3>Recent uploads</h3><div className="module-grid">{youtubeOverview.videos.map((video: YoutubeVideo)=><article className="module-card" key={video.id}>{video.thumbnail && <img className="asset-thumbnail" src={video.thumbnail} alt=""/>}<h3>{video.title}</h3><p>{video.views.toLocaleString()} views · {video.likes.toLocaleString()} likes</p><span className="card-link">{video.published_at ? new Date(video.published_at).toLocaleDateString() : "Date unavailable"}</span></article>)}</div><h3>28-day channel analytics</h3><pre className="production-notes-label">{JSON.stringify(youtubeOverview.analytics_28d,null,2)}</pre><div className="video-task-status"><div className="panel-top"><div><span className="eyebrow">VIDEO-LEVEL ANALYTICS</span><h3>What viewers actually watch</h3><p>Watch time, average view duration, retention percentage and subscriber contribution from YouTube Analytics.</p></div><button className="text-button" onClick={() => void loadYouTubeContent()} disabled={youtubeBusy}>Refresh video metrics</button></div>{youtubeContent?.available ? <><div className="module-grid">{(youtubeContent.videos||[]).slice(0,10).map((video: YoutubeVideo)=><article className="module-card" key={video.video_id}><h4>{video.title}</h4><p>{video.views.toLocaleString()} views · {(video.watch_minutes ?? 0).toLocaleString()} watch minutes</p><div className="direction-grid"><article className="direction-card"><span>AVG. VIEW DURATION</span><strong>{Math.round((video.average_view_duration_seconds ?? 0)/60)}m {Math.round((video.average_view_duration_seconds ?? 0)%60)}s</strong></article><article className="direction-card"><span>AVG. VIEWED</span><strong>{video.average_view_percentage}%</strong></article><article className="direction-card"><span>SUBSCRIBERS GAINED</span><strong>{video.subscribers_gained}</strong></article></div><span className="card-link">{video.engagement_per_view_percent == null ? "Engagement ratio unavailable" : video.engagement_per_view_percent + "% likes, comments and shares per view"}</span></article>)}</div>{!youtubeContent.videos?.length && <p className="subhead">YouTube has not returned per-video rows for this date window yet.</p>}<p className="plan-footnote">{youtubeContent.note}</p></> : <p className="subhead">{youtubeContent?.message || "Refresh channel analytics to load per-video watch metrics."}</p>}</div></>}
            <div className="video-task-status"><div className="panel-top"><div><span className="eyebrow">PERFORMANCE INTELLIGENCE</span><h3>Historical channel performance</h3><p>Daily totals are calculated from videos captured on each refresh. Missing dates indicate no snapshot was recorded.</p></div><button className="text-button" onClick={() => void loadYouTubeInsights()} disabled={youtubeBusy}>Refresh insights</button></div>
              <div className="direction-grid"><article className="direction-card"><span>TRACKED VIDEOS</span><strong>{youtubeInsights?.tracked_video_count ?? 0}</strong></article><article className="direction-card"><span>SNAPSHOTS</span><strong>{youtubeInsights?.sample_count ?? 0}</strong></article><article className="direction-card"><span>HISTORY WINDOW</span><strong>{youtubeInsights?.window_days ?? 30} days</strong></article></div>
              <h4>Daily tracked views</h4>{youtubeInsights?.daily_series?.length ? <div className="module-grid">{youtubeInsights.daily_series.slice(-14).map((point: { date: string; views: number; videos_tracked: number })=>{const max=Math.max(1,...(youtubeInsights.daily_series || []).map(item=>item.views));return <article className="module-card" key={point.date}><strong>{new Date(point.date+"T00:00:00").toLocaleDateString()}</strong><p>{point.views.toLocaleString()} views</p><div className="progress-track"><div className="progress-fill" style={{width:(point.views/max*100)+"%"}}/></div><span className="card-link">{point.videos_tracked} videos sampled</span></article>})}</div> : <p className="subhead">No history yet. Refresh channel analytics to create your first snapshots.</p>}
              <h4>Top videos in the tracked set</h4>{youtubeInsights?.top_videos?.length ? <div className="module-grid">{youtubeInsights.top_videos.slice(0,5).map((video: YoutubeVideo)=><article className="module-card" key={video.video_id}><h4>{video.title}</h4><p>{video.views.toLocaleString()} views · {video.likes.toLocaleString()} likes</p><strong>{video.view_change == null ? "Need another snapshot for growth" : (video.view_change>=0?"+":"")+video.view_change.toLocaleString()+" views since previous observation"}</strong></article>)}</div> : <p className="subhead">Top-video rankings appear after channel snapshots are collected.</p>}
              <h4>Your channel title-style profile</h4><p className="subhead">Patterns detected from your own top-viewed video titles—not copied scripts or guaranteed formulas.</p>{youtubeInsights?.style_profile?.based_on_top_videos ? <><div className="direction-grid"><article className="direction-card"><span>AVERAGE TITLE LENGTH</span><strong>{youtubeInsights.style_profile.average_title_words} words</strong></article><article className="direction-card"><span>TOP VIDEO SAMPLE</span><strong>{youtubeInsights.style_profile.based_on_top_videos}</strong></article></div><p><strong>Common terms:</strong> {(youtubeInsights.style_profile.common_title_terms||[]).map((item: YoutubeStyleTerm)=>item.term+" ("+item.count+")").join(" · ") || "Not enough repeated terms yet"}</p><p><strong>Title signals:</strong> {Object.entries(youtubeInsights.style_profile.title_patterns||{}).map(([key,value])=>key.replaceAll("_"," ")+": "+String(value)).join(" · ")}</p><ul>{(youtubeInsights.style_profile.sample_titles ?? []).map((title:string)=><li key={title}>{title}</li>)}</ul></> : <p className="subhead">The profile will appear after videos have been sampled.</p>}
              <p className="plan-footnote">{youtubeInsights?.coverage_note || "Historical insights are based on refresh snapshots; this is not a complete lifetime analytics export."}</p>
            </div>
            <div className="video-task-status"><div className="panel-top"><div><span className="eyebrow">CHANNEL-TO-CREATION FEEDBACK LOOP</span><h3>Build a unified channel strategy</h3><p>Combines your channel&apos;s observed title/style patterns, recent retention signals, and the optional public trend topic above. Private analytics remain internal guidance.</p></div><button className="text-button" onClick={() => void buildYouTubeStrategy()} disabled={youtubeBusy || !youtubeStatus?.connected}>Build strategy</button></div>{youtubeStrategy && <><pre className="production-notes-label">{youtubeStrategy}</pre><button onClick={useYouTubeStrategyInAutoStudio}>Use strategy in Auto Studio</button><p className="plan-footnote">Review the generated brief before starting production. The strategy is evidence-led guidance, not a performance prediction.</p></>}</div>
            <h3>Research YouTube trends</h3><div className="asset-edit-row"><input value={youtubeTrendQuery} onChange={e=>setYoutubeTrendQuery(e.target.value)} placeholder="e.g. beginner animation storytelling"/><button onClick={()=>void searchYouTubeTrends()} disabled={youtubeBusy || youtubeTrendQuery.trim().length<2}>Find trends</button></div><div className="module-grid">{youtubeTrendResults.map(video=><article className="module-card" key={video.id}>{video.thumbnail && <img className="asset-thumbnail" src={video.thumbnail} alt=""/>}<h3>{video.title}</h3><p>{video.channel}</p><strong>{video.views?.toLocaleString?.() ?? "—"} views · {video.views_per_day?.toLocaleString?.() ?? "—"} views/day</strong><span className="card-link">{video.published_at ? new Date(video.published_at).toLocaleDateString() : "Date unavailable"}</span></article>)}</div>{youtubeTrendBrief && <div className="video-task-status"><span className="eyebrow">AI TREND OPPORTUNITY BRIEF</span><pre className="production-notes-label">{youtubeTrendBrief}</pre><p className="plan-footnote">Ranked by observed views per day in a limited public search sample. This is a discovery signal, not a prediction. Concepts are original and do not copy source titles.</p></div>}
            <h3>Generate titles in your channel&apos;s style</h3><div className="asset-edit-row"><input value={youtubeTitleTopic} onChange={e=>setYoutubeTitleTopic(e.target.value)} placeholder="What is your next video about?"/><button onClick={()=>void generateYouTubeTitles()} disabled={youtubeBusy || youtubeTitleTopic.trim().length<3}>Suggest titles</button></div>{youtubeTitleIdeas && <pre className="production-notes-label">{youtubeTitleIdeas}</pre>}
          </>}
          <p className="plan-footnote">Analytics and recent uploads require channel authorization. Public trend research requires a YouTube Data API key. Trend results are discovery signals, not proof that a topic will perform well. Daily monitoring runs only after the deployment owner configures a scheduler and its server-side secret. This feature does not publish or edit videos.</p>
        </section>}
        {active === "Auto Studio" && <section className="idea-panel production-panel auto-studio-panel">
          
            <div className="operations-analytics">
              <div className="panel-top"><div><span className="eyebrow">PRODUCTION INTELLIGENCE</span><h3>Recent performance</h3><p>Based on your latest {operationsAnalytics?.sample_size ?? "—"} productions. These are operational metrics, not predictions of video performance.</p></div></div>
              <div className="production-board-fields">
                <div><span className="eyebrow">FAILURE RATE</span><h3>{operationsAnalytics?.failure_rate_percent == null ? "—" : operationsAnalytics.failure_rate_percent + "%"}</h3></div>
                <div><span className="eyebrow">AVG. JOB TIME</span><h3>{operationsAnalytics?.average_terminal_duration_seconds == null ? "—" : Math.round(operationsAnalytics.average_terminal_duration_seconds / 60) + " min"}</h3></div>
                <div><span className="eyebrow">COMPLETED</span><h3>{operationsAnalytics?.completed ?? "—"}</h3></div>
                <div><span className="eyebrow">FAILED</span><h3>{operationsAnalytics?.failed ?? "—"}</h3></div>
              </div>
              {!!operationsAnalytics?.by_style && <div className="analytics-breakdown"><strong>By visual style</strong>{Object.entries(operationsAnalytics.by_style).map(([style, value]) => { const metric = value as OperationsMetric; return <div key={style}><span>{style}</span><span>{metric.completed} complete · {metric.failed} failed · {metric.total} total</span></div>; })}</div>}
              {!!operationsAnalytics?.by_format && <div className="analytics-breakdown"><strong>By output format</strong>{Object.entries(operationsAnalytics.by_format).map(([format, value]) => { const metric = value as OperationsMetric; return <div key={format}><span>{format.replaceAll("-", " ")}</span><span>{metric.completed} complete · {metric.failed} failed · {metric.total} total</span></div>; })}</div>}
              <p className="plan-footnote">Duration uses job creation-to-last-update time for terminal jobs; sample size: {operationsAnalytics?.duration_sample_size ?? 0}. Only your own latest 100 jobs are included.</p>
            </div><div className="operations-overview">
            <div className="panel-top"><div><span className="eyebrow">PRODUCTION OPERATIONS</span><h2>Queue and worker health</h2><p>Live operational summary for your productions. Worker counts reflect recent server heartbeats.</p></div><span className="notice">{operationsOverview ? "Updated just now" : "Loading status…"}</span></div>
            <div className="production-board-fields">
              <div><span className="eyebrow">QUEUED</span><h3>{operationsOverview?.jobs?.queued ?? "—"}</h3></div>
              <div><span className="eyebrow">RUNNING</span><h3>{operationsOverview?.jobs?.running ?? "—"}</h3></div>
              <div><span className="eyebrow">COMPLETED</span><h3>{operationsOverview?.jobs?.completed ?? "—"}</h3></div>
              <div><span className="eyebrow">FAILED</span><h3>{operationsOverview?.jobs?.failed ?? "—"}</h3></div>
              <div><span className="eyebrow">CANCELLED</span><h3>{operationsOverview?.jobs?.cancelled ?? "—"}</h3></div>
              <div><span className="eyebrow">INTERRUPTED</span><h3>{operationsOverview?.jobs?.interrupted ?? "—"}</h3></div>
            </div>
            <p className="plan-footnote">Queue: {String(operationsOverview?.queue_health || "checking").replaceAll("_", " ")} · Workers: {operationsOverview?.workers?.health || "checking"} ({operationsOverview?.workers?.active ?? "—"} online, {operationsOverview?.workers?.running ?? "—"} processing) · Oldest queued job: {operationsOverview?.oldest_queued_age_seconds == null ? "None" : Math.floor(operationsOverview.oldest_queued_age_seconds / 60) + " min"}. Refreshes every 15 seconds.</p>
            {!!operationsOverview?.alerts?.length && <div className="operations-alerts" aria-live="polite"><strong>Needs attention</strong>{operationsOverview.alerts.map((alert: OperationsAlert) => <div className={`operations-alert operations-alert-${alert.severity}`} key={alert.code}><span>{alert.severity === "critical" ? "ACTION" : "NOTICE"}</span><p>{alert.message}</p></div>)}</div>}
            {operationsOverview && !operationsOverview.alerts?.length && <p className="operations-clear" role="status">No queue or worker alerts. Production services are reporting normally.</p>}
            {!!operationsIncidents.length && <div className="operations-incidents"><strong>Incident history</strong>{operationsIncidents.map((incident: OperationsIncident) => <div className="operations-incident" key={incident.id}><div><span className={incident.severity === "critical" ? "incident-critical" : "incident-info"}>{incident.severity === "critical" ? "REVIEW REQUIRED" : "RECOVERED"}</span><b>{incident.summary}</b><small>Job {incident.job_id} · {new Date(incident.created_at).toLocaleString()}</small><p>{incident.recommendation === "safe_to_resume" ? "Recommendation: safe to resume — this job was requeued before media generation." : "Recommendation: review provider task and saved assets before retrying; generation may already have started."}</p></div>{incident.status === "open" ? <button className="secondary-button" onClick={async () => { try { const response = await apiFetch(API + "/api/operations/incidents/" + encodeURIComponent(incident.id) + "/review", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ note: "Reviewed in Operations Centre." }) }); if (response.ok) setOperationsIncidents(items => items.map(item => item.id === incident.id ? { ...item, status: "reviewed" } : item)); } catch { setNotice("Could not update incident review status."); } }}>Mark reviewed</button> : <span className="incident-reviewed">Reviewed</span>}</div>)}</div>}
          </div>
          <div className="panel-top"><div><span className="eyebrow">PHASE 8 · AUTO STUDIO</span><h2>One prompt. One finished creation journey.</h2><p>Describe your idea, choose a style and format, and Auto Studio will generate scenes, archive them, and assemble a final MP4 when the account owner has enabled the required providers. Manual editing stays optional.</p></div><div className="sparkle-icon"><WandSparkles size={21}/></div></div>
          <label className="production-notes-label">Your creative prompt<textarea value={autoPrompt} onChange={e => setAutoPrompt(e.target.value)} placeholder="A cinematic 60-second story about a tiny robot exploring an abandoned greenhouse…" rows={5} maxLength={4000}/></label>
          <div className="production-board-fields">
            <label>Visual style<select className="profile-style" value={autoStyle} onChange={e => setAutoStyle(e.target.value)}><option value="cinematic">Cinematic</option><option value="documentary">Documentary</option><option value="anime">Anime</option><option value="illustration">Illustration</option><option value="photorealistic">Photorealistic</option><option value="3d">3D</option><option value="minimal">Minimal</option><option value="editorial">Editorial</option></select></label>
            <label>Output format<select className="profile-style" value={autoFormat} onChange={e => setAutoFormat(e.target.value)}><option value="youtube-video">YouTube video</option><option value="youtube-short">YouTube Short</option><option value="social-reel">Social reel</option><option value="story-video">Story video</option></select></label>
          </div>
          <div className="audio-action-row"><button onClick={() => void createAutoProduction()} disabled={!userId || autoBusy || autoPrompt.trim().length < 10}>{autoBusy ? "Starting production…" : "Start full production"}</button></div>
          {!userId && <p className="notice">Sign in above to create and save a private production.</p>}
          {autoJob && <div className="video-task-status"><strong>{autoJob.details?.project_title || "Auto Studio production"}</strong><span>{autoJob.status.toUpperCase()} · {autoJob.stage.replaceAll("_"," ")}</span><p>{autoJob.message}</p>{autoJob.details?.channel_feedback_used ? <p className="plan-footnote">Channel-aware planning used {autoJob.details.channel_feedback_video_count || 0} tracked videos and {autoJob.details.channel_feedback_sample_count || 0} recent retention reports. These are descriptive signals, not performance predictions.</p> : <p className="plan-footnote">No usable channel retention history was available; this production is guided by your prompt and selected style.</p>}{["queued","running"].includes(autoJob.status) && <button className="text-button" onClick={() => void cancelAutoProduction()}>Cancel production</button>}{autoJob.status === "interrupted" && <p>This job stopped after generation had begun. Review its saved assets before deciding whether to start another paid run.</p>}{autoJob.attempt_count > 0 && <p>Worker attempt {autoJob.attempt_count}</p>}{autoJob.details?.visual_review?.status === "completed" && <section className="video-task-status"><strong>Visual review</strong><p>Advisory review of three sampled moments per scene. Review findings are not a guarantee of full-clip accuracy.</p>{(autoJob.details.visual_review.scenes || []).map((finding: VisualFinding) => <div key={finding.scene_number} className="video-task-status"><strong>Scene {finding.scene_number} · {finding.status.replaceAll("_"," ")}</strong>{(finding.findings || []).map((note: string, index: number) => <p key={index}>{note}</p>)}{finding.suggested_fix && <p>Suggested correction: {finding.suggested_fix}</p>}{finding.status === "needs_attention" && <button onClick={() => void approveSceneRetry(finding.scene_number)} disabled={sceneRetryBusy !== null || autoJob.details?.scene_retries?.[String(finding.scene_number)]?.status === "queued" || autoJob.details?.scene_retries?.[String(finding.scene_number)]?.status === "running" || autoJob.details?.scene_retries?.[String(finding.scene_number)]?.status === "completed"}>{sceneRetryBusy === finding.scene_number ? "Submitting retry…" : autoJob.details?.scene_retries?.[String(finding.scene_number)]?.status ? "Retry " + autoJob.details.scene_retries[String(finding.scene_number)].status : "Approve & regenerate scene"}</button>}{autoJob.details?.scene_retries?.[String(finding.scene_number)]?.status === "completed" && <p>{autoJob.details.scene_retries[String(finding.scene_number)].final_video_rebuild_required ? "Replacement scene saved, but the final MP4 rebuild needs attention." : "Replacement scene saved and the final MP4 was rebuilt."}</p>}</div>)}</section>}{autoJob.details?.semantic_review && <section className="video-task-status"><strong>Semantic quality review</strong><p>Brief coverage: {autoJob.details.semantic_review.overall_status || "uncertain"} · Export decision: {autoJob.details.semantic_review.export_recommendation || "human_review"}</p>{autoJob.details.semantic_review.reason && <p>{autoJob.details.semantic_review.reason}</p>}{(autoJob.details.semantic_review.brief_coverage || []).map((item: BriefCoverageItem, index: number) => <p key={index}>{item.status === "satisfied" ? "✓" : item.status === "missing" ? "!" : "?"} {item.requirement} — {item.status}</p>)}{(autoJob.details.semantic_review.continuity_findings || []).map((note: string, index: number) => <p key={"continuity-" + index}>Continuity: {note}</p>)}{autoJob.details.semantic_review.export_recommendation !== "pass" && <p>The replacement scene is saved, but the final export is held for correction or human review.</p>}</section>}<div className="progress-track"><div className="progress-fill" style={{width: autoJob.progress + "%"}} /></div><p>{autoJob.progress}% complete · {autoJob.details?.completed_scenes || 0}/{autoJob.details?.scene_count || 0} scenes archived</p>{autoJob.status === "completed" && autoJob.details?.download_url && <><a className="copy-prompt" href={autoJob.details.download_url} target="_blank" rel="noreferrer">Open final MP4</a><p>Final MP4 saved in My Assets. Project ID: {autoJob.details.project_id}</p></>}{autoJob.status === "failed" && <p>The job stopped before export. Your completed assets remain in the project if any scenes were already archived.</p>}{autoJob.status === "completed" && <p>{autoJob.details?.audio_generated ? "Narration voice track included in the final MP4." : "No generated voice track was added; configure the optional text-to-speech provider to enable it."} {autoJob.details?.subtitle_asset ? "Editable SRT subtitles are saved in My Assets and a soft subtitle track is embedded in the MP4." : ""}</p>}{autoJob.status === "completed" && autoJob.details?.sound_design_asset && <p>Scene-by-scene sound-design cue sheet saved in My Assets. {autoJob.details?.sound_effects_generated ? autoJob.details.sound_effects_generated + " generated sound effects were timed and mixed into the final MP4." : "Sound-effect suggestions are ready; generated effects are optional and require owner-approved provider setup."} {autoJob.details?.music_generated ? "An original instrumental score was also generated and mixed into the final MP4." : "Automatic instrumental scoring is optional and requires separate owner-approved provider setup."}</p>}</div>}{autoResult && <div className="video-task-status"><strong>{autoResult.project.name}</strong><span>Production blueprint saved · {autoResult.board.items.length} workflow steps</span><p>{autoResult.message}</p></div>}
          {notice && active === "Auto Studio" && <p className="notice" role="status">{notice}</p>}
        </section>}
        {active !== "Chat Studio" && <><div className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> YOUR CREATIVE WORKSPACE</div><h1>Make something<br/><em>remarkable.</em></h1><p className="subhead">Your ideas, tools, and creative workflows — brought together in one studio.</p></div><div className="orb-wrap"><div className="orb"><div className="orb-core"/></div><span>ONE STUDIO<br/>ENDLESS POSSIBILITIES</span></div></div>
        <section className="idea-panel"><div className="panel-top"><div><span className="eyebrow">AI DIRECTOR</span><h2>What are we creating today?</h2><p>Describe your idea and get a production plan with creative directions and studio steps.</p></div><div className="sparkle-icon"><Sparkles size={21}/></div></div><div className="idea-input"><input value={idea} onChange={e => {setIdea(e.target.value);setNotice("");}} onKeyDown={e => {if(e.key === "Enter") void planWithDirector();}} placeholder="A faceless YouTube documentary about deep sea discoveries…" aria-label="Describe your project idea"/><button onClick={() => void planWithDirector()} disabled={planning}><Sparkles size={17}/>{planning ? "Planning…" : "Plan with AI Director"}</button></div><div className="idea-actions"><button className="text-button" onClick={() => void startProject()} disabled={busy}><Plus size={14}/>{busy ? "Saving…" : "Save as project"}</button></div>{notice && <p className="notice" role="status">{notice}</p>}</section>
        </>}
        {active === "Chat Studio" && <section className="chat-workspace">
          <aside className="chat-history-panel"><div className="chat-history-head"><div><span className="eyebrow">YOUR ASSISTANT</span><h2>Conversations</h2></div><button className="primary-button" onClick={() => { setChatConversationId(null); setChatMessages([]); setChatDraft(""); }} disabled={!userId}>New chat</button></div>
            {chatConversations.length ? chatConversations.map(item => <div className={chatConversationId === item.id ? "chat-history-item active" : "chat-history-item"} key={item.id}><button onClick={() => void openChatConversation(item.id)}><strong>{item.title}</strong><span>{item.message_count || 0} messages</span></button><button className="chat-delete" onClick={() => void deleteChat(item.id)} aria-label="Delete conversation">×</button></div>) : <p className="subhead">Your saved conversations will appear here.</p>}
          </aside>
          <div className="chat-main-panel"><div className="chat-heading"><div><span className="eyebrow">AI FACELESS STUDIO · CHAT</span><h2>What are we working on?</h2><p>Brainstorm, plan, write, troubleshoot and move ideas into your creative studios.</p></div><span className="module-status">{chatProviderReady ? "AI PROVIDER READY" : "AI SETUP REQUIRED"} · PRIVATE</span></div>
            <div className="chat-message-list">{chatLoading ? <p className="subhead">Loading conversation…</p> : chatMessages.length ? chatMessages.map(message => <article className={message.role === "user" ? "chat-message user-message" : "chat-message assistant-message"} key={message.id}><span>{message.role === "user" ? "YOU" : "AI STUDIO"}</span><p>{message.content}</p>{message.provider && <small>{message.provider}</small>}</article>) : <div className="chat-empty"><div className="sparkle-icon"><Sparkles size={22}/></div><h3>Your creative copilot is ready.</h3><p>Ask for a YouTube concept, a Roblox game mechanic, a story outline, a visual prompt, or help planning your next project.</p><div className="chat-suggestions"><button onClick={() => setChatDraft("Help me develop a faceless YouTube channel idea about science and discovery.")}>Develop a YouTube idea</button><button onClick={() => setChatDraft("Help me design a Roblox game concept with a fun core gameplay loop.")}>Design a Roblox game</button><button onClick={() => setChatDraft("Turn this rough idea into a storyboard and production workflow.")}>Plan a storyboard</button></div></div>}</div>
            <div className="chat-composer"><textarea value={chatDraft} onChange={e => setChatDraft(e.target.value)} onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void sendChatMessage(); } }} placeholder={userId ? "Message AI Faceless Studio… (Enter to send, Shift+Enter for a new line)" : "Sign in above to start a private conversation."} aria-label="Chat message" disabled={!userId || chatBusy}/><button className="primary-button" onClick={() => void sendChatMessage()} disabled={!userId || chatBusy || !chatDraft.trim()}>{chatBusy ? "Thinking…" : "Send message"}</button></div>
          </div>
        </section>}
        {active !== "Chat Studio" && <>
        {active === "Production Pipeline" && <section className="idea-panel production-panel">
          <div className="panel-top"><div><span className="eyebrow">PHASE 7 · CREATIVE PRODUCTION PIPELINE</span><h2>Bring every studio into one production flow.</h2><p>Build a scene-by-scene timeline, connect saved assets, track progress and keep production notes with each project.</p></div><div className="sparkle-icon"><ListChecks size={21}/></div></div>
          <label className="asset-project-label">Project<select className="profile-style" value={selectedProjectId} onChange={e => { setSelectedProjectId(e.target.value); void loadProductionBoard(e.target.value); }}><option value="">Choose a project…</option>{projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>
          {!projects.length && <p className="subhead">Create a project first in My Projects to start a production pipeline.</p>}
          {selectedProjectId && <>
            <div className="production-add-card"><span className="eyebrow">AI NATURAL-LANGUAGE EDITOR</span><h3>Refine the production plan</h3><p>Describe changes to pacing, scene direction, narration or transitions. The AI previews a revision without changing your saved board.</p><textarea className="image-prompt" value={refineInstruction} onChange={e=>setRefineInstruction(e.target.value)} placeholder="Make the opening more intriguing, add breathing room before the reveal, and tighten the ending."/><button onClick={()=>void refineProductionBoard(false)} disabled={refineBusy || refineInstruction.trim().length<5}>{refineBusy ? "Preparing revision…" : "Preview AI revision"}</button>{refinePreview && <div className="video-task-status"><strong>{refinePreview.title}</strong><p>{refinePreview.notes}</p>{(refinePreview.items||[]).map((item: RefinePreview["items"][number],index:number)=><article className="production-timeline-item" key={index}><strong>{index+1}. {item.title}</strong><p>{item.description}</p><span>{item.duration_seconds}s · {item.transition}</span>{item.narration && <blockquote>{item.narration}</blockquote>}</article>)}<button onClick={()=>void refineProductionBoard(true)} disabled={refineBusy}>{refineBusy ? "Saving revision…" : "Approve and save revision"}</button><p className="plan-footnote">Approval asks the AI to regenerate the same revision and then saves it. Existing asset links and scene order are preserved.</p></div>}</div>
            <div className="production-board-fields"><label>Production title<input value={productionTitle} onChange={e => setProductionTitle(e.target.value)} placeholder="Production title"/></label><label>Overall status<select className="profile-style" value={productionStatus} onChange={e => setProductionStatus(e.target.value)}><option value="planning">Planning</option><option value="in-production">In production</option><option value="review">Review</option><option value="complete">Complete</option><option value="on-hold">On hold</option></select></label></div>
            <div className="production-add-card"><h3>Add a scene or production task</h3><input value={productionItemTitle} onChange={e => setProductionItemTitle(e.target.value)} placeholder="Scene or task title"/><textarea className="image-prompt" value={productionItemDescription} onChange={e => setProductionItemDescription(e.target.value)} placeholder="Visual direction or production notes"/><div className="production-board-fields"><label>Duration (seconds)<input type="number" min="1" max="3600" value={productionItemDuration} onChange={e => setProductionItemDuration(e.target.value)}/></label><label>Transition<select className="profile-style" value={productionItemTransition} onChange={e => setProductionItemTransition(e.target.value)}><option value="cut">Cut</option><option value="fade">Fade</option><option value="dissolve">Dissolve</option><option value="wipe">Wipe</option><option value="match-cut">Match cut</option><option value="other">Other</option></select></label></div><textarea className="image-prompt" value={productionItemNarration} onChange={e => setProductionItemNarration(e.target.value)} placeholder="Narration or dialogue for this scene"/><div className="production-asset-picker"><strong>Attach saved assets</strong>{assets.length ? assets.map(asset => <label key={asset.id}><input type="checkbox" checked={productionItemAssets.includes(asset.id)} onChange={e => setProductionItemAssets(current => e.target.checked ? [...current, asset.id] : current.filter(id => id !== asset.id))}/>{asset.name} · {asset.asset_type}</label>) : <span>No saved assets yet. Generate and save media in the studios first.</span>}</div><button onClick={addProductionItem} disabled={!productionItemTitle.trim()}>Add to timeline</button></div>
            <div className="production-timeline-heading"><h3>Production timeline</h3><span>{productionBoard?.items.length || 0} items · {(productionBoard?.items || []).reduce((sum,item) => sum + item.duration_seconds,0)} sec total</span></div>
            {(productionBoard?.items || []).length ? <div className="production-timeline">{productionBoard!.items.map((item,index) => <article className="production-timeline-item" key={item.id}><div className="production-step-number">{String(index+1).padStart(2,"0")}</div><div className="production-item-content"><strong>{item.title}</strong><p>{item.description || "No description added."}</p><span>{item.duration_seconds}s · {item.transition} · {item.asset_ids.length} linked assets</span>{item.narration && <blockquote>{item.narration}</blockquote>}<label>Status<select className="profile-style" value={item.status} onChange={e => updateProductionItem(item.id,{status:e.target.value as ProductionItem["status"]})}><option value="planned">Planned</option><option value="in-progress">In progress</option><option value="review">Review</option><option value="complete">Complete</option></select></label><div className="production-item-actions"><button className="text-button" onClick={() => setProductionBoard(current => current ? {...current,items:current.items.filter(entry => entry.id !== item.id).map((entry,i)=>({...entry,scene_number:i+1}))} : current)}>Remove</button></div></div></article>)}</div> : <p className="subhead">Your timeline is empty. Add your first scene or task above.</p>}
            <label className="production-notes-label">Production notes<textarea className="image-prompt" value={productionNotes} onChange={e => setProductionNotes(e.target.value)} placeholder="Review checklist, export requirements, handoff notes…"/></label>
            <div className="image-actions"><span>{productionBoard?.updated_at ? "Last saved " + new Date(productionBoard.updated_at).toLocaleString() : "Not saved yet"}</span><button onClick={() => void saveProductionBoard()} disabled={productionBusy}>{productionBusy ? "Saving…" : "Save production pipeline"}</button></div>
            <div className="video-generation-panel render-export-panel">
              <div className="story-scene-top"><span>FINAL VIDEO EXPORT</span><span>FFMPEG · MP4</span></div>
              <p>Assemble archived video clips in the selected order. Optionally add a saved narration track. Only private, project-owned media is accepted.</p>
              <div className="production-asset-picker"><strong>Choose archived video clips (up to 20)</strong>{assets.filter(asset => asset.project_id === selectedProjectId && asset.asset_type === "video" && typeof asset.metadata.storage_key === "string" && asset.metadata.storage_key.toString().includes("/videos/")).map(asset => <label key={asset.id}><input type="checkbox" checked={renderSelectedIds.includes(asset.id)} onChange={e => setRenderSelectedIds(current => e.target.checked ? [...current, asset.id] : current.filter(id => id !== asset.id))} disabled={!renderSelectedIds.includes(asset.id) && renderSelectedIds.length >= 20}/>{asset.name}</label>)}{!assets.some(asset => asset.project_id === selectedProjectId && asset.asset_type === "video" && typeof asset.metadata.storage_key === "string" && asset.metadata.storage_key.toString().includes("/videos/")) && <span>No archived video clips for this project yet. Generate a clip and archive it first.</span>}</div>
              <label className="asset-project-label">Optional narration track<select className="profile-style" value={renderAudioId} onChange={e => setRenderAudioId(e.target.value)}><option value="">No separate narration track</option>{assets.filter(asset => asset.project_id === selectedProjectId && asset.asset_type === "audio" && typeof asset.metadata.storage_key === "string").map(asset => <option key={asset.id} value={asset.id}>{asset.name}</option>)}</select></label><label className="asset-project-label">Optional background music<select className="profile-style" value={renderMusicId} onChange={e => setRenderMusicId(e.target.value)}><option value="">No background music</option>{assets.filter(asset => asset.project_id === selectedProjectId && asset.asset_type === "audio" && typeof asset.metadata.storage_key === "string" && asset.id !== renderAudioId).map(asset => <option key={asset.id} value={asset.id}>{asset.name}</option>)}</select></label><p className="notice">Background music is mixed at a lower level under narration and looped to cover the video duration. Only use audio you have permission to use.</p>
              <div className="video-controls"><select className="profile-style" value={videoRatio} onChange={e => setVideoRatio(e.target.value)}><option value="1280:720">Landscape 16:9</option><option value="720:1280">Portrait 9:16</option></select><button onClick={() => void renderProductionVideo()} disabled={renderBusy || !userId || !renderSelectedIds.length}>{renderBusy ? "Rendering MP4…" : "Render final MP4"}</button></div>
              {renderResult && <div className="video-task-status"><strong>Final MP4 ready</strong><span>{(renderResult.size_bytes / (1024 * 1024)).toFixed(1)} MB · Saved to My Assets</span><a href={renderResult.download_url} target="_blank" rel="noreferrer">Download rendered video</a><span className="eyebrow">YOUTUBE UPLOAD PACKAGE</span><input value={youtubePackageTitle} onChange={e=>setYoutubePackageTitle(e.target.value)} maxLength={100} placeholder="YouTube video title"/><textarea className="image-prompt" value={youtubePackageDescription} onChange={e=>setYoutubePackageDescription(e.target.value)} maxLength={5000} placeholder="Video description and credits"/><button onClick={()=>void prepareYouTubePublishPackage()} disabled={youtubePackageBusy || !youtubePackageTitle.trim()}>{youtubePackageBusy ? "Preparing package…" : "Prepare YouTube upload package"}</button>{youtubePackageResult && <div className="video-task-status"><strong>Package prepared — not published</strong><p>{youtubePackageResult.blocked_reason}</p><p className="plan-footnote">No upload or channel change was made. Publishing requires the channel owner&apos;s separate authorization for upload access.</p></div>}</div>}
            </div>
          </>}
        </section>}
        {active === "Story Studio" && <section className="idea-panel"><div className="panel-top"><div><span className="eyebrow">STORY STUDIO</span><h2>Build the story before the scenes.</h2><p>Develop an original premise into a logline, synopsis, character cast, three-act structure and script draft. Your story can then move into Storyboard Studio.</p></div><div className="sparkle-icon"><Clapperboard size={21}/></div></div><textarea className="image-prompt" value={storyBrief} onChange={e => setStoryBrief(e.target.value)} placeholder="A young cartographer discovers a hidden island that appears only at sunrise…" aria-label="Story concept"/><div className="image-options"><label>Genre<select className="profile-style" value={storyGenre} onChange={e => setStoryGenre(e.target.value)}><option>Adventure</option><option>Fantasy</option><option>Science fiction</option><option>Mystery</option><option>Comedy</option><option>Drama</option><option>Documentary-style</option></select></label><label>Tone<select className="profile-style" value={storyTone} onChange={e => setStoryTone(e.target.value)}><option>Hopeful</option><option>Whimsical</option><option>Suspenseful</option><option>Inspirational</option><option>Lighthearted</option><option>Reflective</option></select></label><label>Audience<select className="profile-style" value={storyAudience} onChange={e => setStoryAudience(e.target.value)}><option>General</option><option>Children</option><option>Family</option><option>Teen</option></select></label><label>Format<select className="profile-style" value={storyFormat} onChange={e => setStoryFormat(e.target.value)}><option>Short film</option><option>YouTube video</option><option>Animated short</option><option>Series episode</option><option>Game narrative</option><option>Audio story</option></select></label><label>Target length<select className="profile-style" value={storyTargetLength} onChange={e => setStoryTargetLength(e.target.value)}><option>1–3 minutes</option><option>5–10 minutes</option><option>10–20 minutes</option><option>20–30 minutes</option><option>Feature-length outline</option></select></label></div><div className="image-actions"><span>Original story · character and act structure</span><button onClick={() => void generateStory()} disabled={storyGenerationBusy}><Sparkles size={16}/>{storyGenerationBusy ? "Developing story…" : "Develop story"}</button></div></section>}
        {storyResult && active === "Story Studio" && <section className="plan-panel"><div className="section-heading"><div><span className="eyebrow">STORY DRAFT · {storyResult.provider}</span><h2>{storyResult.title}</h2></div></div><p className="subhead">{storyResult.logline}</p><div className="audio-detail"><strong>SYNOPSIS</strong><p>{storyResult.synopsis}</p></div><div className="story-scene-top"><span>{storyResult.genre.toUpperCase()}</span><span>{storyResult.tone.toUpperCase()}</span></div><h3>Characters</h3><div className="profile-reference-grid">{storyResult.characters.map(character => <article className="profile-reference-card" key={character.name}><strong>{character.name} · {character.role}</strong><p>{character.description}</p></article>)}</div><h3>Story structure</h3><div className="audio-segment-list">{storyResult.acts.map((act,index) => <article className="audio-segment" key={act.name}><div className="story-scene-top"><span>ACT {index+1}</span></div><h3>{act.name}</h3><p>{act.summary}</p><ul className="deliverables">{act.beats.map(beat => <li key={beat}>{beat}</li>)}</ul></article>)}</div><h3>Script draft</h3><textarea className="image-prompt" value={storyResult.script} onChange={e => setStoryResult(current => current ? { ...current, script: e.target.value } : current)} aria-label="Editable story script" rows={14}/><div className="image-actions"><span>{storyResult.mode === "setup" ? "Starter scaffold · AI provider not configured" : "AI-generated draft · review before production"}</span><button onClick={() => void saveStoryDocument()} disabled={storySaveBusy || !selectedProjectId}>{storySaveBusy ? "Saving…" : "Save to selected project"}</button><button onClick={() => void loadLatestStoryDocument()} disabled={storyLoadBusy || !selectedProjectId}>{storyLoadBusy ? "Loading…" : "Load latest saved story"}</button><button onClick={() => { const brief = [storyResult.title, "LOGLINE: " + storyResult.logline, "SYNOPSIS: " + storyResult.synopsis, "SCRIPT DRAFT: " + storyResult.script.slice(0,1600), "CHARACTERS: " + storyResult.characters.map(character => character.name + " (" + character.role + "): " + character.description).join(" | "), ...storyResult.acts.map(act => act.name + ": " + act.summary + " " + act.beats.join(" "))].join("\n\n").slice(0,3900); setStoryBrief(brief); setActive("Storyboard Studio"); setNotice("Story structure transferred to Storyboard Studio. Generate scenes when ready."); }}>Create storyboard from story ↗</button></div></section>}
        {active === "Storyboard Studio" && <section className="idea-panel"><div className="panel-top"><div><span className="eyebrow">STORYBOARD STUDIO</span><h2>Turn your idea into scenes.</h2><p>Generate a six-scene outline with narration, shot suggestions and production handoffs. {characterReference || worldReference ? "Saved creative references will guide scene continuity." : "Build Character or World references first to reuse them here."}</p></div><div className="sparkle-icon"><Clapperboard size={21}/></div></div><textarea className="image-prompt" value={storyBrief} onChange={e => setStoryBrief(e.target.value)} placeholder="A short animated story about an explorer discovering a hidden city..." aria-label="Storyboard story brief"/><div className="image-actions"><span>6 scenes · planning outline</span><button onClick={() => void generateStoryboard()} disabled={storyBusy}><Sparkles size={16}/>{storyBusy ? "Building scenes…" : "Generate storyboard"}</button></div></section>}
        {storyboard && active === "Storyboard Studio" && <section className="plan-panel"><div className="section-heading"><div><span className="eyebrow">STORYBOARD · {storyboard.provider}</span><h2>{storyboard.title}</h2></div></div><p className="subhead">{storyboard.summary}</p><div className="story-scene-grid">{storyboard.scenes.map(scene => <article className="story-scene" key={scene.scene_number}><div className="story-scene-top"><span>SCENE {String(scene.scene_number).padStart(2,"0")}</span><span>{scene.shot}</span></div><h3>{scene.title}</h3><p>{scene.visual}</p><div className="scene-narration"><strong>NARRATION</strong><p>{scene.narration}</p></div><span className="scene-studio">{scene.studio}</span><div className="storyboard-frame-actions"><button className="copy-prompt" onClick={() => void generateStoryboardSceneImage(scene)} disabled={Boolean(sceneImageBusy[scene.scene_number])}>{sceneImageBusy[scene.scene_number] ? "Generating frame…" : scene.image_url ? "Regenerate frame" : "Generate scene frame"}</button></div>{scene.image_url && <img className="storyboard-frame-preview" src={scene.image_url} alt={`Generated storyboard frame for scene ${scene.scene_number}: ${scene.title}`} loading="lazy"/>}</article>)}</div></section>}

        {active === "Animation Studio" && <section className="idea-panel"><div className="panel-top"><div><span className="eyebrow">ANIMATION STUDIO</span><h2>Turn storyboard scenes into motion.</h2><p>Create camera, character-motion, duration and transition directions with reusable prompts for your connected video providers.</p></div><div className="sparkle-icon"><WandSparkles size={21}/></div></div><textarea className="image-prompt" value={animationBrief} onChange={e => setAnimationBrief(e.target.value)} placeholder="Describe the animation style, motion and pacing, or leave blank to use your story brief…" aria-label="Animation production brief"/><div className="image-actions"><span>{storyboard ? `${storyboard.scenes.length} storyboard scenes connected` : "No storyboard connected yet"}</span><button onClick={() => void generateAnimationPlan()} disabled={animationBusy}><Sparkles size={16}/>{animationBusy ? "Planning motion…" : "Create animation plan"}</button></div></section>}
        {animationPlan && active === "Animation Studio" && <section className="plan-panel"><div className="section-heading"><div><span className="eyebrow">ANIMATION BLUEPRINT · {animationPlan.provider}</span><h2>{animationPlan.title}</h2></div></div><p className="subhead">{animationPlan.summary}</p><div className="animation-summary"><strong>{animationPlan.shots.length} shots</strong><strong>{animationPlan.estimated_duration_seconds}s estimated runtime</strong></div><div className="audio-segment-list">{animationPlan.shots.map(shot => <article className="audio-segment" key={shot.scene_number}><div className="story-scene-top"><span>SHOT {String(shot.scene_number).padStart(2,"0")}</span><span>{shot.duration_seconds}s · {shot.shot}</span></div><h3>{shot.title}</h3><p>{shot.visual}</p><div className="audio-detail"><strong>CAMERA MOVEMENT</strong><p>{shot.camera_movement}</p></div><div className="audio-detail"><strong>CHARACTER / ENVIRONMENT MOTION</strong><p>{shot.character_motion}</p></div><div className="audio-detail"><strong>TRANSITION</strong><p>{shot.transition}</p></div><div className="audio-detail"><strong>PROVIDER-READY ANIMATION PROMPT</strong><p>{shot.animation_prompt}</p></div><div className="audio-detail"><strong>CONTINUITY CHECK</strong><p>{shot.continuity_checklist.join(" · ")}</p></div><button className="copy-prompt" onClick={() => { void navigator.clipboard?.writeText(shot.animation_prompt); setNotice("Animation prompt copied."); }}>Copy animation prompt</button></article>)}</div><div className="video-generation-panel"><div className="story-scene-top"><span>VIDEO GENERATION</span><span>{videoProviderReady ? "RUNWAY API CONFIGURED" : "PROVIDER SETUP REQUIRED"}</span></div><p>{videoProviderReady ? "Generate a real clip from a selected animation shot." : "The Runway Developer API key is not configured on the server yet. The ChatGPT Runway connection is separate."}</p><textarea className="image-prompt video-prompt-editor" value={videoPromptOverride || animationPlan.shots.find(shot => shot.scene_number === selectedShotNumber)?.animation_prompt || ""} onChange={e => setVideoPromptOverride(e.target.value)} aria-label="Editable video generation prompt" rows={4}/><div className="video-controls"><select className="profile-style" value={selectedShotNumber} onChange={e => {setSelectedShotNumber(Number(e.target.value));setVideoPromptOverride("");}}>{animationPlan.shots.map(shot => <option key={shot.scene_number} value={shot.scene_number}>Shot {shot.scene_number}: {shot.title}</option>)}</select><select className="profile-style" value={videoRatio} onChange={e => setVideoRatio(e.target.value)}><option value="1280:720">Landscape 16:9</option><option value="720:1280">Portrait 9:16</option></select><button onClick={() => void generateVideoClip()} disabled={!videoProviderReady || videoBusy}>{videoBusy ? "Working…" : "Generate selected clip"}</button></div>{videoTask && <div className="video-task-status"><strong>Task {videoTask.task_id}</strong><span>Status: {videoTask.status}</span>{videoTask.model && <span>Model: {videoTask.model}</span>}{videoTask.estimated_cost?.credits != null && <span>Estimated cost: {videoTask.estimated_cost.credits} credits</span>}{videoTask.failure && <p>{videoTask.failure}</p>}{videoTask.output_url && <a href={videoTask.output_url} target="_blank" rel="noreferrer">Open generated clip</a>}{videoTask.status === "SUCCEEDED" && <button className="copy-prompt" onClick={() => void archiveVideoTask()} disabled={videoBusy || !storageReady}>{videoBusy ? "Archiving…" : storageReady ? "Archive permanently to My Assets" : "Configure private storage to archive"}</button>}<button className="copy-prompt" onClick={() => void saveAsset("video", `Animation shot ${selectedShotNumber}`, videoTask.output_url || "", "runway", animationPlan?.shots.find(shot => shot.scene_number === selectedShotNumber)?.animation_prompt || "", { task_id: videoTask.task_id, temporary_source: true })} disabled={savingAsset}>{savingAsset ? "Saving…" : "Save reference to My Assets"}</button><button className="copy-prompt" onClick={() => void refreshVideoTask()} disabled={videoBusy}>Refresh task status</button></div>}</div><h3>Production notes</h3><ul className="deliverables">{animationPlan.production_notes.map(note => <li key={note}>{note}</li>)}</ul></section>}
        {active === "Video Studio" && <section className="idea-panel"><div className="panel-top"><div><span className="eyebrow">VIDEO STUDIO</span><h2>Generate and manage video clips.</h2><p>Start with a standalone prompt or send a selected animation shot from Animation Studio. Runway task status, output preview and private archival are available here.</p></div><div className="sparkle-icon"><Clapperboard size={21}/></div></div><div className="image-provider-row"><span className="module-status">{videoProviderReady ? "RUNWAY PROVIDER READY" : "RUNWAY SETUP REQUIRED"}</span><span className="module-status">{storageReady ? "PRIVATE ARCHIVE READY" : "TEMPORARY PROVIDER OUTPUT"}</span></div><textarea className="image-prompt video-prompt-editor" value={videoPromptOverride} onChange={e => setVideoPromptOverride(e.target.value)} placeholder="Describe subject, setting, action, camera movement, lighting and visual style…" aria-label="Video generation prompt" rows={5}/><div className="video-controls"><select className="profile-style" value={videoRatio} onChange={e => setVideoRatio(e.target.value)}><option value="1280:720">Landscape 16:9</option><option value="720:1280">Portrait 9:16</option></select><button onClick={() => void generateVideoFromPrompt()} disabled={!videoProviderReady || videoBusy}>{videoBusy ? "Submitting…" : "Generate video clip"}</button></div>{!videoProviderReady && <p className="plan-footnote">Configure RUNWAYML_API_SECRET on the API server. This is separate from ChatGPT&apos;s Runway connection. Generation may use paid provider credits.</p>}{videoTask && <div className="video-task-status"><strong>Task {videoTask.task_id}</strong><span>Status: {videoTask.status}</span>{videoTask.model && <span>Model: {videoTask.model}</span>}{videoTask.estimated_cost?.credits != null && <span>Estimated cost: {videoTask.estimated_cost.credits} credits</span>}{videoTask.failure && <p>{videoTask.failure}</p>}{videoTask.output_url && <><video controls src={videoTask.output_url} preload="metadata" className="video-output-preview"/><a href={videoTask.output_url} target="_blank" rel="noreferrer">Open generated clip</a></>}{videoTask.status === "SUCCEEDED" && <button className="copy-prompt" onClick={() => void archiveVideoTask()} disabled={videoBusy || !storageReady}>{videoBusy ? "Archiving…" : storageReady ? "Archive permanently to My Assets" : "Configure private storage to archive"}</button>}<button className="copy-prompt" onClick={() => void refreshVideoTask()} disabled={videoBusy}>Refresh task status</button></div>}</section>}



        {active === "Clipping Studio" && <section className="idea-panel">
          <div className="panel-top"><div><span className="eyebrow">CLIPPING STUDIO</span><h2>Turn a source video into a short clip.</h2><p>Select a privately archived video, set the exact start and duration, and render a real H.264 MP4. Finished clips are saved to My Assets.</p></div><div className="sparkle-icon"><Scissors size={21}/></div></div>
          <div className="image-provider-row"><span className="module-status">{storageReady ? "PRIVATE STORAGE READY" : "PRIVATE STORAGE REQUIRED"}</span><span className="module-status">FFMPEG MP4 EXPORT</span></div>
          <label className="field-label" htmlFor="clip-source">Source video from My Assets</label>
          <select id="clip-source" className="studio-select" value={clipSourceAssetId} onChange={event => setClipSourceAssetId(event.target.value)}>
            <option value="">Choose a privately archived video…</option>
            {assets.filter(asset => asset.asset_type === "video" && typeof asset.metadata.storage_key === "string").map(asset => <option key={asset.id} value={asset.id}>{asset.name}</option>)}
          </select>
          <div className="form-grid">
            <label className="field-label">Start time (seconds)<input type="number" min="0" max="86400" step="0.1" value={clipStartSeconds} onChange={event => setClipStartSeconds(event.target.value)}/></label>
            <label className="field-label">Clip duration (seconds)<input type="number" min="1" max="180" step="0.1" value={clipDurationSeconds} onChange={event => setClipDurationSeconds(event.target.value)}/></label>
          </div>
          <p className="plan-footnote">Current export limit: 1–180 seconds per clip. The source must be an owned MP4-compatible video archived in private storage.</p>
          <button className="primary-button" onClick={() => void createClip()} disabled={clipBusy || !storageReady || !clipSourceAssetId || !Number.isFinite(Number(clipStartSeconds)) || !Number.isFinite(Number(clipDurationSeconds)) || Number(clipStartSeconds) < 0 || Number(clipDurationSeconds) < 1 || Number(clipDurationSeconds) > 180}>{clipBusy ? "Rendering MP4…" : "Create and save clip"}</button>
          {clipResult && <div className="result-card"><div className="section-heading"><h3>Clip exported</h3><span className="module-status">SAVED TO MY ASSETS</span></div><AssetThumbnail asset={clipResult}/><p>{clipResult.name}</p><button className="copy-prompt" onClick={() => setActive("My Assets")}>Open My Assets</button></div>}
        </section>}
        {active === "Audio Studio" && <section className="idea-panel"><div className="panel-top"><div><span className="eyebrow">AUDIO STUDIO</span><h2>Plan narration, music and sound.</h2><p>Build a scene-by-scene sound blueprint, synthesize narration with a configured text-to-speech provider, and export editable subtitle files.</p></div><div className="sparkle-icon"><AudioLines size={21}/></div></div><textarea className="image-prompt" value={audioBrief} onChange={e => setAudioBrief(e.target.value)} placeholder="Describe the tone, audience and audio direction, or leave blank to use your story brief…" aria-label="Audio production brief"/><div className="image-actions"><span>{storyboard ? `${storyboard.scenes.length} storyboard scenes connected` : "No storyboard connected yet"}</span><button onClick={() => void generateAudioPlan()} disabled={audioBusy}><Sparkles size={16}/>{audioBusy ? "Planning audio…" : "Create audio plan"}</button></div><div className="audio-production-controls"><div className="audio-provider-line"><span className="module-status">{audioProviderReady ? "TEXT-TO-SPEECH READY" : "TTS PROVIDER SETUP REQUIRED"}</span><span className="module-status">{storageReady ? "PRIVATE STORAGE READY" : "SESSION PLAYBACK ONLY"}</span></div><div className="audio-control-grid"><label>Voice<select className="profile-style" value={audioVoice} onChange={e => setAudioVoice(e.target.value)}><option value="alloy">Alloy</option><option value="ash">Ash</option><option value="coral">Coral</option><option value="echo">Echo</option><option value="fable">Fable</option><option value="onyx">Onyx</option><option value="nova">Nova</option><option value="sage">Sage</option><option value="shimmer">Shimmer</option></select></label><label>Audio format<select className="profile-style" value={audioFormat} onChange={e => setAudioFormat(e.target.value)}><option value="mp3">MP3</option><option value="wav">WAV</option><option value="opus">Opus</option><option value="aac">AAC</option><option value="flac">FLAC</option></select></label></div><div className="audio-action-row"><button onClick={() => void generateAudioSubtitles()} disabled={audioSubtitleBusy}>{audioSubtitleBusy ? "Preparing subtitles…" : "Create SRT subtitles"}</button><button onClick={() => void synthesizeNarration()} disabled={!audioProviderReady || audioSynthesisBusy}>{audioSynthesisBusy ? "Generating narration…" : "Generate narration audio"}</button></div>{!audioProviderReady && <p className="plan-footnote">Configure AUDIO_API_BASE_URL, AUDIO_API_KEY and AUDIO_TTS_MODEL on the API server to enable text-to-speech.</p>}{audioOutputUrl && <div className="audio-player-wrap"><strong>Generated narration</strong><audio controls src={audioOutputUrl} preload="metadata"/></div>}{audioSrt && <div className="subtitle-export"><div className="story-scene-top"><strong>SUBTITLE PREVIEW · SRT</strong><a href={`data:text/plain;charset=utf-8,${encodeURIComponent(audioSrt)}`} download="narration-subtitles.srt">Download .srt</a></div><textarea className="image-prompt" value={audioSrt} onChange={e => setAudioSrt(e.target.value)} aria-label="Editable SRT subtitle content" rows={8}/><p className="plan-footnote">Timing is estimated from text, not aligned to the final audio waveform. Review and adjust before publishing.</p></div>}</div></section>}
        {audioPlan && active === "Audio Studio" && <section className="plan-panel"><div className="section-heading"><div><span className="eyebrow">AUDIO BLUEPRINT · {audioPlan.provider}</span><h2>{audioPlan.title}</h2></div></div><p className="subhead">{audioPlan.summary}</p><div className="audio-segment-list">{audioPlan.segments.map(segment => <article className="audio-segment" key={segment.scene_number}><div className="story-scene-top"><span>SCENE {String(segment.scene_number).padStart(2,"0")}</span><span>{segment.delivery}</span></div><h3>{segment.title}</h3><div className="audio-detail"><strong>NARRATION</strong><p>{segment.narration}</p></div><div className="audio-detail"><strong>MUSIC DIRECTION</strong><p>{segment.music}</p></div><div className="audio-detail"><strong>SOUND EFFECTS</strong><p>{segment.sound_effects.join(" · ")}</p></div><div className="audio-detail"><strong>MIX NOTES</strong><p>{segment.mix_notes}</p></div></article>)}</div><h3>Production checklist</h3><ul className="deliverables">{audioPlan.production_notes.map(note => <li key={note}>{note}</li>)}</ul></section>}
        {(active === "Character Studio" || active === "World Studio") && <section className="idea-panel"><div className="panel-top"><div><span className="eyebrow">{active.toUpperCase()}</span><h2>{active === "Character Studio" ? "Create a reusable character reference." : "Define a consistent story world."}</h2><p>{active === "Character Studio" ? "Capture a character brief, visual direction, personality notes and continuity rules." : "Capture the setting, atmosphere, environment layers and continuity rules."}</p></div><div className="sparkle-icon">{active === "Character Studio" ? <UserRound size={21}/> : <Globe2 size={21}/>}</div></div><textarea className="image-prompt" value={profileBrief} onChange={e => setProfileBrief(e.target.value)} placeholder={active === "Character Studio" ? "A curious young explorer with a brass compass, practical travel clothes and a hopeful personality..." : "A floating city above a misty ocean, connected by bridges and illuminated by warm lanterns..."} aria-label="Profile brief"/><div className="image-actions"><select className="profile-style" value={profileStyle} onChange={e => setProfileStyle(e.target.value)} aria-label="Visual style"><option>Cinematic</option><option>Illustrated</option><option>Painterly</option><option>Stylized 3D</option><option>Minimal</option></select><button onClick={() => void buildStudioProfile(active === "Character Studio" ? "character" : "world")} disabled={profileBusy}><Sparkles size={16}/>{profileBusy ? "Building profile…" : "Build reference profile"}</button></div></section>}
        {studioProfile && (active === "Character Studio" || active === "World Studio") && <section className="plan-panel"><div className="section-heading"><div><span className="eyebrow">REFERENCE PROFILE · PROFILE BUILDER</span><h2>{studioProfile.name}</h2></div></div><p className="subhead">{studioProfile.brief}</p><div className="profile-reference-grid">{Object.entries(studioProfile).filter(([key]) => !["name","brief","style"].includes(key)).map(([key,value]) => <article className="profile-reference-card" key={key}><strong>{key.replaceAll("_"," ").toUpperCase()}</strong><p>{Array.isArray(value) ? value.join(" · ") : String(value)}</p></article>)}</div><div className="project-reference-save"><button className="copy-prompt" onClick={() => void generateProfileReferenceImage()} disabled={profileImageBusy}>{profileImageBusy ? "Generating reference image…" : active === "Character Studio" ? "Generate character reference image" : "Generate environment reference image"}</button><select className="profile-style" value={selectedProjectId} onChange={e => setSelectedProjectId(e.target.value)} aria-label="Choose project to save reference"><option value="">Choose a project to save this reference…</option>{projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select><button onClick={() => void saveReferenceToProject()} disabled={savingReference || !studioProfile || !selectedProjectId}>{savingReference ? "Saving…" : "Save reference to project"}</button></div><p className="plan-footnote">This is an editable planning reference, not a generated image or finished asset. {active === "Character Studio" ? "This character reference is now available to Storyboard and Image Studio." : "This world reference is now available to Storyboard and Image Studio."}</p></section>}
        {(active === "Image Studio" || active === "Design Studio") && <section className="idea-panel image-studio-panel"><div className="panel-top"><div><span className="eyebrow">{active === "Design Studio" ? "DESIGN STUDIO" : "IMAGE STUDIO"}</span><h2>{active === "Design Studio" ? "Create a visual design direction." : "Bring a visual idea to life."}</h2><p>Choose a design format and art direction, then generate through your configured image provider. Provider credentials stay on the API server. {characterReference || worldReference ? "Your saved creative references will be included." : "Build Character or World references to guide the image."}</p></div><div className="sparkle-icon"><Image size={21}/></div></div><div className="image-provider-row"><span className="module-status">{imageProviderReady ? "IMAGE PROVIDER READY" : "PROVIDER SETUP REQUIRED"}</span><span className="subhead">Generated images are added to My Assets. Provider-hosted links may expire; private archival requires storage setup.</span></div>{active === "Design Studio" && <div className="design-preset-grid"><button type="button" onClick={() => {setImagePrompt("Create a polished square social campaign visual with a clear focal subject, balanced composition, and generous space for a short headline added later.");setImageSize("1024x1024");setImageStyle("editorial");setActive("Image Studio");}}> <strong>Social campaign</strong><span>Square editorial visual</span></button><button type="button" onClick={() => {setImagePrompt("Create a vertical poster concept with a strong central subject, dramatic hierarchy, and clean space for event details to be added later.");setImageSize("1024x1536");setImageStyle("cinematic");setActive("Image Studio");}}><strong>Poster concept</strong><span>Portrait visual direction</span></button><button type="button" onClick={() => {setImagePrompt("Create a wide landscape cover visual with an expressive focal scene, clean composition, and reserved negative space for title treatment.");setImageSize("1536x1024");setImageStyle("illustration");setActive("Image Studio");}}><strong>Landscape cover</strong><span>Wide illustrated concept</span></button></div>}<textarea className="image-prompt" value={imagePrompt} onChange={e => setImagePrompt(e.target.value)} placeholder="Describe the subject, environment, composition, lighting, palette and intended use…" aria-label="Image generation prompt"/><div className="image-options"><label>Art direction<select className="profile-style" value={imageStyle} onChange={e => setImageStyle(e.target.value)}><option value="cinematic">Cinematic</option><option value="editorial">Editorial</option><option value="illustration">Illustration</option><option value="photorealistic">Photorealistic</option><option value="3d">3D render</option><option value="minimal">Minimal</option></select></label><label>Canvas format<select className="profile-style" value={imageSize} onChange={e => setImageSize(e.target.value)}><option value="1024x1024">Square · 1024 × 1024</option><option value="1024x1536">Portrait · 1024 × 1536</option><option value="1536x1024">Landscape · 1536 × 1024</option></select></label></div><div className="image-actions"><span>{imageSize.replace("x"," × ")} · {imageStyle}</span><button onClick={() => void generateImage()} disabled={imageBusy || !imageProviderReady}><Sparkles size={16}/>{imageBusy ? "Generating…" : "Generate image"}</button></div>{!imageProviderReady && <p className="plan-footnote">Image generation is not active until IMAGE_API_BASE_URL, IMAGE_API_KEY and IMAGE_MODEL are configured on the API server.</p>}{generatedImage && <div className="generated-image-wrap"><img src={generatedImage.image_url} alt="Image generated from your prompt"/><p>Generated with {generatedImage.provider}</p>{generatedImage.stored ? <p>Saved permanently in private project storage.</p> : generatedImage.asset ? <p>Added to My Assets as a provider-hosted reference. The provider may expire its URL.</p> : generatedImage.image_url.startsWith("data:") ? <p>Temporary image response only. Configure private storage to preserve it in My Assets.</p> : <button className="copy-prompt" onClick={() => void saveAsset("image", imagePrompt.trim().slice(0, 80) || "Generated image", generatedImage.image_url, generatedImage.provider, imagePrompt)} disabled={savingAsset}>{savingAsset ? "Saving…" : "Save reference to My Assets"}</button>}</div>}</section>}
        {active === "My Assets" && <section className="plan-panel">
          <div className="section-heading"><div><span className="eyebrow">PROJECT ASSET LIBRARY</span><h2>Your creative library</h2></div><span className="module-status">{assets.length} ITEMS · {storageReady ? "PRIVATE STORAGE READY" : "LINK STORAGE ONLY"}</span></div>
          <p className="subhead">Organize saved media, keep reusable references close, and manage assets without deleting the underlying files when you remove a folder.</p>
          <div className="asset-stats-grid">
            <article><span>ASSETS</span><strong>{assets.length}</strong></article>
            <article><span>ESTIMATED STORED SIZE</span><strong>{(estimatedAssetBytes / (1024 * 1024)).toFixed(2) + " MB"}</strong></article>
            <article><span>DETECTED DUPLICATE GROUPS</span><strong>{duplicateGroupCount}</strong></article>
            <article><span>FOLDERS</span><strong>{assetFolders.length}</strong></article>
          </div>
          <div className="asset-folder-create">
            <input value={newFolderName} onChange={e => setNewFolderName(e.target.value)} placeholder="New folder name…" maxLength={60} aria-label="New folder name"/>
            <button onClick={() => void createAssetFolder()} disabled={folderBusy || !newFolderName.trim()}>{folderBusy ? "Working…" : "Create folder"}</button>
          </div>
          {assetFolders.length > 0 && <div className="asset-folder-list"><strong>YOUR FOLDERS</strong>{assetFolders.map(folder => <div className="asset-folder-chip" key={folder.id}><span><FolderOpen size={14}/>{folder.name} <small>{assets.filter(asset => asset.folder_id === folder.id).length}</small></span><button onClick={() => void renameAssetFolder(folder)} disabled={folderBusy}>Rename</button><button onClick={() => void removeAssetFolder(folder)} disabled={folderBusy}>Delete</button></div>)}</div>}
          <div className="asset-toolbar">
            <input value={assetSearch} onChange={e => setAssetSearch(e.target.value)} placeholder="Search names, prompts, providers or tags…" aria-label="Search assets"/>
            <select className="profile-style" value={assetTypeFilter} onChange={e => setAssetTypeFilter(e.target.value)} aria-label="Filter by asset type"><option value="all">All types</option><option value="image">Images</option><option value="video">Videos</option><option value="audio">Audio</option><option value="document">Documents</option><option value="other">Other</option></select>
            <select className="profile-style" value={assetProjectFilter} onChange={e => setAssetProjectFilter(e.target.value)} aria-label="Filter by project"><option value="all">All projects</option><option value="unassigned">Unassigned project</option>{projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select>
            <select className="profile-style" value={assetFolderFilter} onChange={e => setAssetFolderFilter(e.target.value)} aria-label="Filter by folder"><option value="all">All folders</option><option value="unfiled">Unfiled</option>{assetFolders.map(folder => <option key={folder.id} value={folder.id}>{folder.name}</option>)}</select>
            <select className="profile-style" value={assetFavoriteFilter} onChange={e => setAssetFavoriteFilter(e.target.value)} aria-label="Filter favorites"><option value="all">All assets</option><option value="favorites">Favorites</option><option value="regular">Not favorites</option></select>
            <select className="profile-style" value={assetSort} onChange={e => setAssetSort(e.target.value)} aria-label="Sort assets"><option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="name">Name A–Z</option><option value="largest">Largest first</option></select>
          </div>
          <div className="asset-bulk-toolbar">
            <label><input type="checkbox" checked={visibleAssets.length > 0 && visibleAssets.every(asset => selectedAssetIds.includes(asset.id))} onChange={e => setSelectedAssetIds(e.target.checked ? visibleAssets.map(asset => asset.id) : [])}/> Select visible ({selectedAssetIds.length} selected)</label>
            <select className="profile-style" value={bulkFolderId} onChange={e => setBulkFolderId(e.target.value)} aria-label="Bulk folder"><option value="">Move selected to folder…</option><option value="__unfiled">Unfiled</option>{assetFolders.map(folder => <option key={folder.id} value={folder.id}>{folder.name}</option>)}</select>
            <button onClick={() => void updateSelectedAssets({ folder_id: bulkFolderId === "__unfiled" ? null : bulkFolderId })} disabled={!selectedAssetIds.length || !bulkFolderId || assetBusy}>Move</button>
            <select className="profile-style" value={bulkProjectId} onChange={e => setBulkProjectId(e.target.value)} aria-label="Bulk project"><option value="">Assign selected to project…</option><option value="__unassigned">Unassigned</option>{projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select>
            <button onClick={() => void updateSelectedAssets({ project_id: bulkProjectId === "__unassigned" ? null : bulkProjectId })} disabled={!selectedAssetIds.length || !bulkProjectId || assetBusy}>Assign</button>
            <button onClick={() => void updateSelectedAssets({ is_favorite: true })} disabled={!selectedAssetIds.length || assetBusy}>Favorite</button>
            <button onClick={() => void updateSelectedAssets({ is_favorite: false })} disabled={!selectedAssetIds.length || assetBusy}>Unfavorite</button>
            {bulkDeleteConfirm ? <><button onClick={() => void deleteSelectedAssets()} disabled={!selectedAssetIds.length || assetBusy}>Confirm delete {selectedAssetIds.length}</button><button className="text-button" onClick={() => setBulkDeleteConfirm(false)}>Cancel</button></> : <button className="danger-text-button" onClick={() => setBulkDeleteConfirm(true)} disabled={!selectedAssetIds.length || assetBusy}>Delete selected</button>}
          </div>
          {visibleAssets.length ? <div className="asset-library-grid">
            {visibleAssets.map(asset => <article className="asset-library-card" key={asset.id}>
              <div className="asset-card-top"><label><input type="checkbox" checked={selectedAssetIds.includes(asset.id)} onChange={e => setSelectedAssetIds(current => e.target.checked ? [...current, asset.id] : current.filter(id => id !== asset.id))}/> Select</label><button className={asset.is_favorite ? "favorite-button is-favorite" : "favorite-button"} onClick={() => void updateAssetDetails(asset.id, { is_favorite: !asset.is_favorite })} aria-label={asset.is_favorite ? "Remove from favorites" : "Add to favorites"}>{asset.is_favorite ? "★" : "☆"}</button></div>
              <AssetThumbnail asset={asset}/>
              <div className="module-status">{asset.asset_type.toUpperCase()} · {asset.provider.toUpperCase()} · {Number(asset.metadata.size_bytes || 0) ? (Number(asset.metadata.size_bytes) / 1024).toFixed(0) + " KB" : "SIZE UNKNOWN"}</div>
              {editingAssetId === asset.id ? <div className="asset-edit-row"><input value={assetNameDraft} onChange={e => setAssetNameDraft(e.target.value)} aria-label="Asset name"/><button onClick={() => void updateAssetDetails(asset.id, { name: assetNameDraft })} disabled={assetBusy || !assetNameDraft.trim()}>Save</button><button className="text-button" onClick={() => setEditingAssetId(null)}>Cancel</button></div> : <div className="asset-title-row"><h3>{asset.name}</h3><button className="text-button" onClick={() => { setEditingAssetId(asset.id); setAssetNameDraft(asset.name); }}>Rename</button></div>}
              <p>{asset.prompt || "No prompt saved."}</p>
              <label className="asset-project-label">Project<select className="profile-style" value={asset.project_id || ""} onChange={e => void updateAssetDetails(asset.id, { project_id: e.target.value || null })} disabled={assetBusy}><option value="">Unassigned</option>{projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>
              <label className="asset-project-label">Folder<select className="profile-style" value={asset.folder_id || ""} onChange={e => void updateAssetDetails(asset.id, { folder_id: e.target.value || null })} disabled={assetBusy}><option value="">Unfiled</option>{assetFolders.map(folder => <option key={folder.id} value={folder.id}>{folder.name}</option>)}</select></label>
              <div className="asset-tag-editor"><input value={assetTagsDraft[asset.id] ?? (asset.tags || []).join(", ")} onChange={e => setAssetTagsDraft(current => ({ ...current, [asset.id]: e.target.value }))} placeholder="Tags, separated by commas" aria-label="Asset tags"/><button onClick={() => void updateAssetDetails(asset.id, { tags: (assetTagsDraft[asset.id] ?? (asset.tags || []).join(", ")).split(",").map(tag => tag.trim()).filter(Boolean) })} disabled={assetBusy}>Save tags</button></div>
              {(asset.tags || []).length > 0 && <div className="asset-tag-list">{asset.tags.map(tag => <span key={tag}>#{tag}</span>)}</div>}
              {assets.some(other => other.id !== asset.id && (other.source_url === asset.source_url || (other.metadata.storage_key && other.metadata.storage_key === asset.metadata.storage_key))) && <span className="duplicate-hint">Possible duplicate source</span>}
              <a className="card-link" href={asset.metadata.storage_key ? API + "/api/assets/" + asset.id + "/download" : asset.source_url} target="_blank" rel="noreferrer">Open {asset.metadata.storage_key ? "stored file" : "source"} ↗</a>
              {confirmDeleteAssetId === asset.id ? <div className="asset-edit-row"><span>{asset.metadata.storage_key ? "Permanently delete this asset and its private file?" : "Delete this saved asset reference?"}</span><button onClick={() => void deleteAsset(asset.id)} disabled={assetBusy}>Confirm delete</button><button className="text-button" onClick={() => setConfirmDeleteAssetId(null)}>Keep asset</button></div> : <button className="text-button" onClick={() => setConfirmDeleteAssetId(asset.id)}>Delete asset</button>}
              <span className="card-link">{new Date(asset.created_at).toLocaleString()}</span>
            </article>)}
          </div> : <p className="subhead">{assets.length ? "No assets match these filters." : "No assets saved yet. Generate an image or video and use its Save to My Assets action."}</p>}
        </section>}
        {plan && <section className="plan-panel"><div className="section-heading"><div><span className="eyebrow">DIRECTOR&apos;S BLUEPRINT · {planSource}</span><h2>{plan.project_title}</h2></div><div className="sparkle-icon"><ListChecks size={20}/></div></div><p className="subhead">{plan.summary}</p><p className="plan-audience"><strong>Audience:</strong> {plan.audience}</p><h3>Creative directions</h3><div className="direction-grid">{plan.creative_directions.map((direction,index) => <article className="direction-card" key={index}><span>0{index+1}</span><p>{direction}</p></article>)}</div><h3>Production workflow</h3><div className="workflow-list">{plan.workflow.map((step,index) => <article className="workflow-step" key={index}><div className="workflow-number">{index+1}</div><div><strong>{step.step}</strong><span>{step.studio}</span><p>{step.action}</p></div></article>)}</div><h3>Deliverables</h3><ul className="deliverables">{plan.deliverables.map(item => <li key={item}>{item}</li>)}</ul><p className="plan-footnote">{planSource === "starter-planner" ? "Starter planning mode: add an OpenAI-compatible provider configuration to enable model-generated plans." : "AI-generated plan. Review and adjust before production."}</p></section>}
        <div className="section-heading"><div><span className="eyebrow">YOUR TOOLKIT</span><h2>{active === "My Projects" ? "Your projects" : "Creative studios"}</h2></div><button className="text-button" onClick={() => setActive("Studios")}>Explore studios <span>↗</span></button></div>
        {active === "My Projects" ? <div className="module-grid">{projects.length ? projects.map(project => <article className="module-card" key={project.id}><div className="module-status">SAVED PROJECT · {project.status.toUpperCase()}</div>{editingProjectId === project.id ? <div className="asset-edit-row"><input value={projectNameDraft} onChange={e => setProjectNameDraft(e.target.value)} aria-label="Project name"/><textarea value={projectBriefDraft} onChange={e => setProjectBriefDraft(e.target.value)} aria-label="Project brief"/><button onClick={() => void updateProjectDetails(project.id)} disabled={projectBusy || !projectNameDraft.trim() || projectBriefDraft.trim().length < 3}>Save changes</button><button className="text-button" onClick={() => setEditingProjectId(null)}>Cancel</button></div> : <><h3>{project.name}</h3><p>{project.brief}</p></>}<div className="project-reference-tags">{project.id === selectedProjectId ? "SELECTED FOR REFERENCES" : ""}</div><button className="card-link" onClick={() => void selectProjectForReferences(project.id)}>Use for creative references ↗</button>{editingProjectId !== project.id && <button className="text-button" onClick={() => { setEditingProjectId(project.id); setProjectNameDraft(project.name); setProjectBriefDraft(project.brief); setConfirmDeleteProjectId(null); }}>Edit project</button>}{confirmDeleteProjectId === project.id ? <div className="asset-edit-row"><span>Delete this project? Saved assets will be preserved.</span><button onClick={() => void deleteProject(project.id)} disabled={projectBusy}>Confirm delete</button><button className="text-button" onClick={() => setConfirmDeleteProjectId(null)}>Keep project</button></div> : <button className="text-button" onClick={() => { setConfirmDeleteProjectId(project.id); setEditingProjectId(null); }}>Delete project</button>}<span className="card-link">{new Date(project.created_at).toLocaleString()}</span></article>) : <p className="subhead">No projects yet. Add an idea above to create your first project.</p>}</div> : <div className="module-grid">{modules.map((module,index) => <article className="module-card" key={module.name}><div className={`module-icon tone-${index+1}`}><module.icon size={20}/></div><div className="module-status">{module.status}</div><h3>{module.name}</h3><p>{module.detail}</p><button className="card-link" onClick={() => { if (module.name === "Story Studio" || module.name === "Image Studio" || module.name === "Character Studio" || module.name === "World Studio" || module.name === "Audio Studio" || module.name === "Animation Studio") setActive(module.name); else setNotice(`${module.name} will be connected in a future milestone.`); }}>Open workspace <span>↗</span></button></article>)}</div>}
        </>}
        <footer><span>AI FACELESS STUDIO</span><span>Built for ideas without limits.</span></footer>
      </div>
    </section>
  </main>;
}
