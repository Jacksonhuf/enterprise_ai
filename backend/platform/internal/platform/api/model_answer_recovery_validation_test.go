package api

import (
	"testing"

	app "github.com/Tencent/WeKnora/internal/platform/applications"
)

func preparedReadOnlyAnswer(resources []app.ResourceUse) app.Session {
	const (
		sessionID = "session-read-only"
		turnID    = "turn-read-only"
		releaseID = "release-read-only"
		userID    = "message-user"
		answerID  = "message-answer"
	)
	answer := app.Message{
		ID: answerID, SessionID: sessionID, Role: "assistant", Content: "text answer",
		Completed: true, AuthorizationProfile: 1, ReleaseID: releaseID, TurnID: turnID,
		Resources: resources,
	}
	return app.Session{
		ID:           sessionID,
		ActiveTurnID: turnID,
		PendingToolTurn: &app.PendingToolTurn{
			TurnID: turnID, ReleaseID: releaseID, AssistantMessageID: answerID,
			UserMessage: app.Message{
				ID: userID, SessionID: sessionID, Role: "user", Completed: true,
			},
			ReadOnlyEvidence: true,
			PreparedAnswer:   &answer,
		},
	}
}

func TestPreparedModelAnswerValidationAllowsHistoricalServiceDependency(t *testing.T) {
	session := preparedReadOnlyAnswer([]app.ResourceUse{{
		Type: "SERVICE", ID: "replenishment-gap", Action: "service.invoke",
	}})
	if err := validatePreparedModelAnswer(session); err != nil {
		t.Fatalf("historical service dependency rejected: %v", err)
	}
}

func TestPreparedModelAnswerValidationRejectsUnsupportedReadOnlyResources(t *testing.T) {
	for _, resource := range []app.ResourceUse{
		{Type: "SERVICE", ID: "replenishment-gap", Action: "service.read"},
		{Type: "ASSET", ID: "chip-gap-metric", Action: "asset.execute"},
		{Type: "DATABASE", ID: "supply-chain", Action: "service.invoke"},
		{Type: "SERVICE", ID: "", Action: "service.invoke"},
	} {
		session := preparedReadOnlyAnswer([]app.ResourceUse{resource})
		if err := validatePreparedModelAnswer(session); err == nil {
			t.Fatalf("unsupported resource accepted: %+v", resource)
		}
	}
}
