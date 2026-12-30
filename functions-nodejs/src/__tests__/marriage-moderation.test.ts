import { HttpsError } from "firebase-functions/v2/https";
import {
  buildMarriageSafetyReportReviewWrite,
  parseReviewMarriageReportPayload,
  requireMarriageSafetyModerator,
} from "../domains/marriage/safety";

describe("moderator review", () => {
  const timestamp = { seconds: 123, nanoseconds: 456 };

  it("rejects nested report references and invalid suspension targets", () => {
    expect(() => parseReviewMarriageReportPayload({ reportId: "a/b/c" })).toThrow(HttpsError);
    expect(() => buildMarriageSafetyReportReviewWrite({
      moderatorUserId: "mod", existingReport: { targetUserId: "a/b/c" },
      payload: { reportId: "a", status: "resolved", resolution: "profile_suspended" }, timestamp,
    })).toThrow(HttpsError);
  });

  it("requires moderator or admin claims for report review", () => {
    expect(requireMarriageSafetyModerator({ uid: " moderator-1 ", token: { marriageModerator: true } })).toBe("moderator-1");
    expect(requireMarriageSafetyModerator({ uid: "admin-1", token: { roles: ["user", "admin"] } })).toBe("admin-1");
    expect(() => requireMarriageSafetyModerator({ uid: "user-1", token: { roles: ["user"] } })).toThrow(HttpsError);
    expect(() => requireMarriageSafetyModerator(undefined)).toThrow(HttpsError);
  });

  it("parses report-review payloads with bounded moderator notes", () => {
    expect(parseReviewMarriageReportPayload({
      reportId: " report-1 ",
      status: " resolved ",
      resolution: " user_warned ",
      moderatorNote: "  Reviewed evidence  ",
      idempotencyKey: " review-1 ",
    })).toEqual({
      reportId: "report-1",
      status: "resolved",
      resolution: "user_warned",
      moderatorNote: "Reviewed evidence",
      idempotencyKey: "review-1",
    });
  });

  it("rejects malformed report-review payloads", () => {
    for (const payload of [
      undefined,
      null,
      {},
      { reportId: "" },
      { reportId: "report-1", status: "unsupported" },
      { reportId: "report-1", status: "resolved", resolution: "unsupported" },
      { reportId: "report-1", status: "dismissed", resolution: "profile_suspended" },
      { reportId: "report-1", status: "under_review", resolution: "user_warned" },
      { reportId: "report-1", status: "resolved", moderatorNote: "x".repeat(2001) },
      { reportId: "report-1", status: "resolved", idempotencyKey: "x".repeat(129) },
    ]) {
      expect(() => parseReviewMarriageReportPayload(payload)).toThrow(HttpsError);
    }
  });

  it("builds report review updates without leaking moderator notes to audit logs", () => {
    const write = buildMarriageSafetyReportReviewWrite({
      moderatorUserId: " moderator-1 ",
      payload: {
        reportId: "report-1",
        status: "resolved",
        resolution: "user_warned",
        moderatorNote: "Sensitive moderation note",
        idempotencyKey: "review-1",
      },
      existingReport: {
        reporterUserId: "actor-user",
        targetUserId: "target-user",
        category: "safety_concern",
      },
      timestamp,
    });

    expect(write.reportUpdate).toMatchObject({
      status: "resolved",
      resolution: "user_warned",
      moderatorNote: "Sensitive moderation note",
      reviewedBy: "moderator-1",
      reviewedAt: timestamp,
      updatedAt: timestamp,
      idempotencyKey: "review-1",
    });
    expect(write.auditEvent).toMatchObject({
      type: "marriage_report_reviewed",
      moderatorUserId: "moderator-1",
      reportId: "report-1",
      reporterUserId: "actor-user",
      targetUserId: "target-user",
      category: "safety_concern",
      status: "resolved",
      resolution: "user_warned",
      createdAt: timestamp,
    });
    expect(write.auditEvent).not.toHaveProperty("idempotencyKey");
    expect(write.auditEvent).not.toHaveProperty("moderatorNote");
    expect(write.targetUserUpdate).toBeUndefined();
    expect(write.warningRecord).toMatchObject({
      reportId: "report-1",
      reporterUserId: "actor-user",
      targetUserId: "target-user",
      category: "safety_concern",
      status: "active",
      warningType: "report_resolution",
      warnedBy: "moderator-1",
      createdAt: timestamp,
      updatedAt: timestamp,
      idempotencyKey: "review-1",
    });
    expect(write.warningRecord).not.toHaveProperty("moderatorNote");
  });

  it("builds a target-user suspension update for profile-suspension resolutions", () => {
    const write = buildMarriageSafetyReportReviewWrite({
      moderatorUserId: " moderator-1 ",
      payload: {
        reportId: "report-1",
        status: "resolved",
        resolution: "profile_suspended",
        moderatorNote: "Sensitive moderation note",
        idempotencyKey: "review-1",
      },
      existingReport: {
        reporterUserId: "actor-user",
        targetUserId: "target-user",
        category: "safety_concern",
      },
      timestamp,
    });

    expect(write.targetUserId).toBe("target-user");
    expect(write.targetUserUpdate).toMatchObject({
      status: "suspended",
      accountStatus: "suspended",
      updatedAt: timestamp,
      safety: {
        moderationStatus: "suspended",
        suspendedBy: "moderator-1",
        suspensionReportId: "report-1",
        suspendedAt: timestamp,
      },
    });
    expect(write.auditEvent).toMatchObject({
      type: "marriage_report_reviewed",
      resolution: "profile_suspended",
      targetUserId: "target-user",
    });
    expect(write.auditEvent).not.toHaveProperty("idempotencyKey");
    expect(write.auditEvent).not.toHaveProperty("moderatorNote");
  });

  it("builds a server-owned escalation record for escalated report reviews", () => {
    const write = buildMarriageSafetyReportReviewWrite({
      moderatorUserId: " moderator-1 ",
      payload: {
        reportId: "report-1",
        status: "escalated",
        resolution: "escalated",
        moderatorNote: "Sensitive escalation note",
        idempotencyKey: "review-1",
      },
      existingReport: {
        reporterUserId: "actor-user",
        targetUserId: "target-user",
        category: "safety_concern",
      },
      timestamp,
    });

    expect(write.escalationRecord).toMatchObject({
      reportId: "report-1",
      reporterUserId: "actor-user",
      targetUserId: "target-user",
      category: "safety_concern",
      status: "open",
      priority: "high",
      escalatedBy: "moderator-1",
      createdAt: timestamp,
      updatedAt: timestamp,
      idempotencyKey: "review-1",
    });
    expect(write.escalationRecord).not.toHaveProperty("moderatorNote");
    expect(write.auditEvent).toMatchObject({
      type: "marriage_report_reviewed",
      status: "escalated",
      resolution: "escalated",
    });
    expect(write.auditEvent).not.toHaveProperty("idempotencyKey");
    expect(write.auditEvent).not.toHaveProperty("moderatorNote");
  });
});
