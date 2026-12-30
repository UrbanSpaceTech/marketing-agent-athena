import type { Query } from "../../hooks/useApi";
import type { AgentDef, ListResponse, SkillDef } from "../../types";

/** The agents and skills Settings lists. The rest belong to features that are not on any
 *  screen; they stay in the database, so showing one again is just a change here. */
const AGENTS = ["home_summary", "competitor_summary", "chat_summary"];
/** Built-in skills that none of those agents use. One you attach shows up again. */
const UNUSED_SKILLS = ["tone-of-voice", "content-rules", "visual-style"];

function only<T>(query: Query<ListResponse<T>>, keep: (item: T) => boolean): Query<ListResponse<T>> {
  if (!query.data) return query;
  const items = query.data.items.filter(keep);
  return { ...query, data: { items, count: items.length } };
}

export const shownAgents = (agents: Query<ListResponse<AgentDef>>) =>
  only(agents, (a) => AGENTS.includes(a.key));

export function shownSkills(skills: Query<ListResponse<SkillDef>>, agents: Query<ListResponse<AgentDef>>) {
  const used = new Set((agents.data?.items ?? []).flatMap((a) => a.skill_keys));
  return only(skills, (s) => !UNUSED_SKILLS.includes(s.key) || used.has(s.key));
}
