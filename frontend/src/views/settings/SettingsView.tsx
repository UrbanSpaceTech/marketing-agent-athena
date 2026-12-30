import { useApi } from "../../hooks/useApi";
import { api } from "../../lib/api";
import { AgentsSection } from "./AgentsSection";
import { CompetitorsSection } from "./CompetitorsSection";
import { ConfidenceGuideSection } from "./ConfidenceGuideSection";
import { DataSourcesSection } from "./DataSourcesSection";
import { SkillsSection } from "./SkillsSection";
import { shownAgents, shownSkills } from "./shown";

export function SettingsView() {
  // Agents and skills share one pair of queries: skill mutations change agent
  // skill_keys server-side, so both sections must read (and reload) the same data.
  const allAgents = useApi(api.listAgents);
  const allSkills = useApi(api.listSkills);
  // Only what a screen actually uses is listed; see ./shown.
  const agents = shownAgents(allAgents);
  const skills = shownSkills(allSkills, agents);
  return (
    <div className="pgwrap">
      <div>
        <div className="pg-title" style={{ fontSize: 34 }}>Settings</div>
        <div className="pg-sub">Tracked competitors, data sources and the instructions behind the AI summaries.</div>
      </div>
      <DataSourcesSection />
      <CompetitorsSection />
      <AgentsSection agents={agents} skills={skills} />
      <SkillsSection skills={skills} agents={agents} />
      <ConfidenceGuideSection />
    </div>
  );
}
