package compaction

const summarizationSystemPrompt = "" +
	"You are a context summarization assistant. Read the conversation and produce " +
	"a structured checkpoint. Do NOT continue the conversation or answer questions " +
	"inside it. Output only the summary."

const summaryFormat = "" +
	"## Goal\n[What the user is ultimately trying to accomplish.]\n\n" +
	"## Constraints & Preferences\n- [Requirements and rejected approaches, or (none)]\n\n" +
	"## Progress\n### Done\n- [x] [Completed work and artifacts]\n\n" +
	"### In Progress\n- [ ] [Current work]\n\n" +
	"### Blocked\n- [Blocking issues, or (none)]\n\n" +
	"## Key Decisions\n- **[Decision]**: [Brief rationale]\n\n" +
	"## Next Steps\n1. [Ordered next actions]\n\n" +
	"## Critical Context\n- [Exact identifiers, numbers, versions, errors and constraints, or (none)]\n\n" +
	"Preserve exact values. Be concise. Write in the conversation's language."

const initialSummarizationInstructions = "" +
	"The messages above are a conversation to summarize. Create a checkpoint another " +
	"model can use to continue the work.\n\nUse this EXACT format:\n\n" + summaryFormat

const updateSummarizationInstructions = "" +
	"The messages above are NEW messages to incorporate into the existing summary " +
	"inside <previous-summary>.\n\n" +
	"PRESERVE facts still needed, ADD new progress and decisions, UPDATE progress and " +
	"next steps, and CONDENSE resolved work. Keep exact identifiers and errors.\n\n" +
	"Use this EXACT format:\n\n" + summaryFormat

const turnPrefixInstructions = "" +
	"This is the discarded PREFIX of a split turn. The recent suffix remains in context. " +
	"Summarize only the original request, early decisions and the context needed to " +
	"understand the retained suffix. Output only the summary."

const splitTurnSeparator = "\n\n---\n\n**Turn Context (split turn):**\n\n"
