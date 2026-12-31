export type PlanningEntry = { name: string; notes: string };
export type GamePlan = {
  title: string; brief: string; genre: string; platform: string; visual_direction: string;
  design_document: string; mechanics: string; progression: string;
  levels: PlanningEntry[]; scenes: PlanningEntry[]; asset_plan: PlanningEntry[];
  asset_ids: string[]; project_id: string | null;
};
export type GameDocument = { id: string; plan: GamePlan; created_at: string; updated_at: string };
export type GameHandoff = "Character Studio" | "World Studio" | "Story Studio" | "Storyboard Studio" | "Image Studio" | "My Assets";

export function emptyGamePlan(): GamePlan {
  return { title: "", brief: "", genre: "Adventure", platform: "Web", visual_direction: "Stylized illustration",
    design_document: "", mechanics: "", progression: "", levels: [], scenes: [], asset_plan: [], asset_ids: [], project_id: null };
}

export function createGameScaffold(plan: GamePlan): GamePlan {
  const subject = plan.title.trim() || plan.brief.trim().split(/[\n.!?]/)[0].slice(0, 80);
  return { ...plan, title: subject,
    design_document: `Premise\n${plan.brief.trim()}\n\nPlayer experience\nDefine the role the player takes and the feeling of success.\n\nCore goal\nDescribe the main objective and the choices that make it interesting.\n\nScope\nA small ${plan.genre.toLowerCase()} prototype for ${plan.platform}.`,
    mechanics: "Core loop\nExplore the environment, make a choice, receive feedback and decide what to do next.\n\nControls\nDefine the actions and input methods for the target platform.",
    progression: "Introduction: teach the core interaction.\nDevelopment: combine familiar interactions in new ways.\nResolution: let the player apply what they learned.",
    levels: [
      { name: "Introduction", notes: "Environment: establish the setting. Objective: teach the first interaction." },
      { name: "Exploration", notes: "Environment: introduce a new route or landmark. Objective: combine learned interactions." },
      { name: "Resolution", notes: "Environment: revisit a familiar space with a new purpose. Objective: complete the core goal." },
    ],
    scenes: [{ name: "Opening scene", notes: `Introduce ${subject} and establish the ${plan.visual_direction.toLowerCase()} direction.` }],
    asset_plan: [{ name: "Environment concept", notes: "Plan a reference image for the opening location and its key landmarks." },
      { name: "Character reference", notes: "Define the player character's silhouette, role and visual continuity." }],
  };
}

export function handoffBrief(plan: GamePlan): string {
  return [plan.title, plan.brief, `Genre: ${plan.genre} · Platform: ${plan.platform}`,
    `Visual direction: ${plan.visual_direction}`, plan.design_document, plan.levels.map(level => `${level.name}: ${level.notes}`).join("\n")]
    .filter(Boolean).join("\n\n").slice(0, 2000);
}
