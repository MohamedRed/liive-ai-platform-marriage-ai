import { readFileSync } from "node:fs";
import { join } from "node:path";
import ts from "typescript";

const root = join(__dirname, "../../..");

function diagnostics(path: string) {
  const code = readFileSync(join(root, path), "utf8");
  const file = ts.createSourceFile(path, code, ts.ScriptTarget.Latest, true);
  const violations: number[] = [];
  function inspect(node: ts.Node) {
    if (ts.isCallExpression(node) && ts.isPropertyAccessExpression(node.expression) &&
        ["console", "logger"].includes(node.expression.expression.getText(file))) {
      if (node.arguments.length !== 1 || !ts.isStringLiteral(node.arguments[0])) {
        violations.push(file.getLineAndCharacterOfPosition(node.getStart(file)).line + 1);
      }
    }
    ts.forEachChild(node, inspect);
  }
  inspect(file);
  return violations;
}

describe("account and interview diagnostics", () => {
  test.each([
    ...["users/index", "marriage/account-handlers", "marriage/device-handlers", "marriage/safety-handlers",
      "marriage/wali-handlers", "marriage/confirmed-answers", "identity-verification/index"]
      .map(name => "functions-nodejs/src/domains/" + name + ".ts"),
    ...["interview/answer-review", "proposals/conversation", "chat-nav-item", "user-settings", "chat-video",
      "wali-create-view", "livekit-room-content", "view/assistant-view", "user-profile", "match-making", "account-home"]
      .map(name => "src/sections/assistant/" + name + ".tsx"),
    "src/sections/auth/firebase/registration/phone.tsx",
    "src/sections/auth/firebase/firebase-reset-password-view.tsx",
    "src/sections/auth/firebase/firebase-sign-in-view.tsx",
    "src/notifications/device.ts",
    "src/utils/axios.ts",
    "src/sections/assistant/interview/api.ts",
    "src/sections/assistant/interview/review-channel.ts",
    "src/sections/assistant/proposals/service.ts",
    "src/sections/assistant/proposals/video-session.ts",
    "public/jm-alerts/worker.js",
    "functions-nodejs/src/domains/marriage/review-alerts.ts",
    "src/auth/context/firebase/action.ts",
    "src/auth/context/firebase/registration.ts",
  ])("%s keeps account data and exceptions out of diagnostics", path => {
    expect(diagnostics(path)).toEqual([]);
  });
});
