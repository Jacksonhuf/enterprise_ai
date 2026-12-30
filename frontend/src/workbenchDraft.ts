const domainToken = /^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$/;

export interface ExperienceBody {
  definition: string;
  summary: string;
  aliases: string[];
  background: unknown[];
  insights: unknown[];
  applicability: unknown[];
  limitations: unknown[];
  sources: unknown[];
}

export function experienceBody(definition: string, aliases: string[]): ExperienceBody {
  return {
    definition: definition.trim(),
    summary: "",
    aliases: aliases.map((item) => item.trim()).filter(Boolean).slice(0, 12),
    background: [],
    insights: [],
    applicability: [],
    limitations: [],
    sources: [],
  };
}

export function experienceCreate(name: string, domainId: string, definition: string, aliases: string[]) {
  if (!domainToken.test(domainId)) return null;
  const body: Record<string, unknown> = { name: name.trim(), domain_id: domainId, kind: "B31_EXPERIENCE" };
  if (definition.trim() || aliases.some((item) => item.trim())) body.content = experienceBody(definition, aliases);
  return body;
}

export function experienceSave(draftId: string, revision: number, name: string, domainId: string, definition: string, aliases: string[]) {
  if (!domainToken.test(domainId)) return null;
  return {
    draft_id: draftId,
    expected_draft_revision: revision,
    name: name.trim(),
    domain_id: domainId,
    kind: "B31_EXPERIENCE",
    content: experienceBody(definition, aliases),
    references: [],
  };
}

export function publishBody(draftId: string, revision: number) {
  return { draft_id: draftId, expected_draft_revision: revision };
}

export const professionalDraftNotice = "该类型的专业工作稿接口尚未接入当前网关，本次没有提交。";
export const experienceDomainNotice = "业务经验的业务域须使用工作台域标识，当前选择不能提交。";
