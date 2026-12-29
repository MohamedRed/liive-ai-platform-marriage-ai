import { HttpsError } from "firebase-functions/v2/https";
import {
  buildMarriageSafetyEscalationResolutionWrite,
  buildMarriageSafetyWarningAcknowledgementWrite,
  parseAcknowledgeMarriageWarningPayload,
  parseResolveMarriageEscalationPayload,
} from "../domains/marriage/safety";

describe("escalations and warnings", () => {
  const timestamp = { seconds: 123, nanoseconds: 456 };

  it("parses escalation resolution payloads with bounded moderator notes", () => {
    expect(parseResolveMarriageEscalationPayload({
      escalationId: " escalation-1 ",
      status: " resolved ",
      resolution: "  duplicate_report  ",
      moderatorNote: "  Already handled through report-2  ",
      idempotencyKey: " escalation-resolution-1 ",
    })).toEqual({
      escalationId: "escalation-1",
      status: "resolved",
      resolution: "duplicate_report",
      moderatorNote: "Already handled through report-2",
      idempotencyKey: "escalation-resolution-1",
    });
  });

  it("rejects malformed escalation resolution payloads", () => {
    for (const payload of [
      undefined,
      null,
      {},
      { escalationId: "" },
      { escalationId: "escalation-1", status: "open" },
      { escalationId: "escalation-1", status: "resolved", resolution: "" },
      { escalationId: "escalation-1", status: "resolved", moderatorNote: "x".repeat(2001) },
      { escalationId: "escalation-1", status: "resolved", idempotencyKey: "x".repeat(129) },
    ]) {
      expect(() => parseResolveMarriageEscalationPayload(payload)).toThrow(HttpsError);
    }
  });

  it("builds escalation resolution updates without leaking moderator notes to audit logs", () => {
    const write = buildMarriageSafetyEscalationResolutionWrite({
      moderatorUserId: " moderator-1 ",
      payload: {
        escalationId: "escalation-1",
        status: "resolved",
        resolution: "duplicate_report",
        moderatorNote: "Sensitive closure note",
        idempotencyKey: "escalation-resolution-1",
      },
      existingEscalation: {
        reportId: "report-1",
        targetUserId: "target-user",
        category: "safety_concern",
      },
      timestamp,
    });

    expect(write.escalationUpdate).toMatchObject({
      status: "resolved",
      resolution: "duplicate_report",
      moderatorNote: "Sensitive closure note",
      resolvedBy: "moderator-1",
      resolvedAt: timestamp,
      updatedAt: timestamp,
      idempotencyKey: "escalation-resolution-1",
    });
    expect(write.auditEvent).toMatchObject({
      type: "marriage_escalation_resolved",
      moderatorUserId: "moderator-1",
      escalationId: "escalation-1",
      reportId: "report-1",
      targetUserId: "target-user",
      category: "safety_concern",
      status: "resolved",
      createdAt: timestamp,
    });
    expect(write.auditEvent).not.toHaveProperty("idempotencyKey");
    expect(write.auditEvent).not.toHaveProperty("moderatorNote");
    expect(write.auditEvent).not.toHaveProperty("resolution");
  });

  it("parses warning acknowledgement payloads", () => {
    expect(parseAcknowledgeMarriageWarningPayload({
      warningId: " warning-1 ",
      idempotencyKey: " warning-ack-1 ",
    })).toEqual({
      warningId: "warning-1",
      idempotencyKey: "warning-ack-1",
    });
  });

  it("rejects malformed warning acknowledgement payloads", () => {
    for (const payload of [
      undefined,
      null,
      {},
      { warningId: "" },
      { warningId: "warning-1", idempotencyKey: "x".repeat(129) },
    ]) {
      expect(() => parseAcknowledgeMarriageWarningPayload(payload)).toThrow(HttpsError);
    }
  });

  it("builds user-scoped warning acknowledgement updates and audit logs", () => {
    const write = buildMarriageSafetyWarningAcknowledgementWrite({
      actorUserId: " target-user ",
      payload: {
        warningId: "warning-1",
        idempotencyKey: "warning-ack-1",
      },
      existingWarning: {
        reportId: "report-1",
        targetUserId: "target-user",
        category: "safety_concern",
      },
      timestamp,
    });

    expect(write.warningUpdate).toMatchObject({
      status: "acknowledged",
      acknowledgedBy: "target-user",
      acknowledgedAt: timestamp,
      updatedAt: timestamp,
      idempotencyKey: "warning-ack-1",
    });
    expect(write.auditEvent).toMatchObject({
      type: "marriage_warning_acknowledged",
      actorUserId: "target-user",
      warningId: "warning-1",
      reportId: "report-1",
      targetUserId: "target-user",
      category: "safety_concern",
      createdAt: timestamp,
    });
    expect(write.auditEvent).not.toHaveProperty("idempotencyKey");
  });

  it("rejects warning acknowledgement by anyone except the warned user", () => {
    expect(() => buildMarriageSafetyWarningAcknowledgementWrite({
      actorUserId: "other-user",
      payload: { warningId: "warning-1" },
      existingWarning: { targetUserId: "target-user" },
      timestamp,
    })).toThrow(HttpsError);
  });
});
