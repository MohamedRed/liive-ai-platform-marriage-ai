from __future__ import annotations

import importlib
import json

from .support import REPO_ROOT, read


class PackagingChecks:
    def test_collection_definitions_import_without_generated_types_package(self):
        definitions = importlib.import_module("dataflow.pipelines.streaming.common.definitions")

        self.assertEqual(definitions.COLLECTIONS["USERS"]["USER_INFO"], "USER_INFO")
        self.assertEqual(definitions.COLLECTIONS["MARRIAGE"]["QAS"], "QAS")
        self.assertEqual(definitions.COLLECTIONS["MARRIAGE"]["QA_EDIT_LOGS"], "QA_EDIT_LOGS")

    def test_root_frontend_uses_local_database_types_package(self):
        package_json = json.loads(read("package.json"))

        self.assertEqual(
            package_json["dependencies"].get("@livve-1/database-types"),
            "file:./packages/database-types",
        )
        self.assertNotIn("@nanostores/react", package_json["dependencies"])
        self.assertFalse((REPO_ROOT / "package-lock.json").exists())

    def test_root_typescript_config_targets_local_sources_only(self):
        tsconfig = json.loads(read("tsconfig.json"))
        paths = tsconfig["compilerOptions"].get("paths", {})
        excludes = set(tsconfig.get("exclude", []))

        self.assertEqual(paths.get("@livve-1/database-types"), ["./packages/database-types/src"])
        self.assertEqual(paths.get("@liive-marriage-ai/database-types"), ["./packages/database-types/src"])
        self.assertIn("src/**/*.test.ts", excludes)
        self.assertIn("src/**/*.test.tsx", excludes)
        self.assertIn("src/**/__tests__/**", excludes)

    def test_functions_node_lockfile_includes_date_fns_peer_dependency(self):
        """Firebase Functions must be reproducibly installable with npm ci."""
        lockfile = json.loads(read("functions-nodejs/package-lock.json"))
        packages = lockfile.get("packages", {})

        self.assertIn("date-fns-tz", packages.get("", {}).get("dependencies", {}))
        self.assertIn(
            "node_modules/date-fns",
            packages,
            "functions-nodejs/package-lock.json must include date-fns because date-fns-tz declares it as a peer; otherwise npm ci fails before backend build/tests can run.",
        )

    def test_functions_node_declares_database_type_runtime_dependencies(self):
        """Function builds must not depend on undeclared shared-package deps."""
        package_json = json.loads(read("functions-nodejs/package.json"))
        dependencies = package_json.get("dependencies", {})

        for package_name in ["@firebase/firestore-types", "dayjs", "zod"]:
            self.assertIn(
                package_name,
                dependencies,
                f"functions-nodejs/package.json must declare {package_name}; the bundled database-types package imports it at build/test/runtime.",
            )

    def test_functions_node_uses_bundled_database_types_not_parent_workspace_sources(self):
        """Firebase Functions deploys from functions-nodejs, so it must use its local file dependency."""
        package_json = json.loads(read("functions-nodejs/package.json"))
        bundled_package_json = json.loads(read("functions-nodejs/modules/@livve-1/database-types/package.json"))
        tsconfig = json.loads(read("functions-nodejs/tsconfig.json"))
        paths = tsconfig.get("compilerOptions", {}).get("paths", {})

        self.assertNotIn("workspaces", package_json)
        self.assertEqual("file:./modules/@livve-1/database-types", package_json["dependencies"].get("@livve-1/database-types"))
        self.assertNotIn("prepare", bundled_package_json.get("scripts", {}))
        self.assertNotIn("@livve-1/database-types", paths)
        self.assertNotIn("@liive-marriage-ai/database-types", paths)

    def test_firebase_phone_auth_helper_uses_modular_verifier_contract(self):
        source = read("src/auth/context/firebase/action.ts")

        self.assertIn("ApplicationVerifier", source)
        self.assertIn("PhoneAuthProvider", source)
        self.assertIn("appVerifier: ApplicationVerifier", source)
        self.assertIn("_signInWithPhoneNumber(auth, phoneNumber, appVerifier)", source)
        self.assertIn("PhoneAuthProvider.credential(verificationId, verificationCode)", source)
        self.assertNotIn("auth.PhoneAuthProvider", source)
        self.assertNotIn("const userCredential =", source)

    def test_python_livekit_callable_requires_auth_and_only_reads_livekit_secrets(self):
        source = read("functions-python/main.py")
        auth_source = read("functions-python/video_authorization.py")

        self.assertIn("if req.auth is None:", source)
        self.assertIn("https_fn.HttpsError", source)
        self.assertIn("FunctionsErrorCode.UNAUTHENTICATED", source)
        self.assertLess(source.index("if req.auth is None:"), source.index("uid = req.auth.uid"))
        self.assertIn("parse_supervised_video_request(req.data)", source)
        self.assertIn("firestore_client = firestore.client()", source)
        self.assertIn("firestore_client.collection(MATCHES_COLLECTION).document(uid).get()", source)
        self.assertIn("resolve_supervised_video_counterpart(uid, match_id, match_document)", source)
        self.assertIn("firestore_client.collection(MATCHES_COLLECTION).document(counterpart.matched_user_id).get()", source)
        self.assertIn("authorize_supervised_video_room(uid, match_id, match_document, matched_user_document)", source)
        self.assertLess(source.index("authorize_supervised_video_room"), source.index("secretmanager.SecretManagerServiceClient()"))
        self.assertIn("room_name = authorization.room", source)
        self.assertNotIn("room_name = f\"room_{uid}\"", source)
        self.assertIn('"matchId": authorization.match_id', source)
        self.assertIn('"matchedUserId": authorization.matched_user_id', source)
        self.assertIn('"waliId": authorization.wali_id', source)
        self.assertIn('"matchedUserWaliId": authorization.matched_user_wali_id', source)
        self.assertIn("LIVEKIT_API_KEY", source)
        self.assertIn("LIVEKIT_API_SECRET", source)
        self.assertIn("LIVEKIT_WEBSOCKET_URL", source)
        self.assertNotIn("OPENAI_API_KEY", source)
        self.assertNotIn("openai_api_key", source)
        self.assertIn("class MatchVideoAuthorizationError", auth_source)
        self.assertIn("def resolve_supervised_video_counterpart", auth_source)
        self.assertIn("def authorize_supervised_video_room", auth_source)
        self.assertIn("Reciprocal match document is unavailable", auth_source)
        self.assertIn("Missing reciprocal accepted match", auth_source)
        self.assertIn("Missing reciprocal wali authorization", auth_source)
        self.assertIn("Match must be accepted before supervised video starts", auth_source)
        self.assertIn("Accepted match is missing wali authorization", auth_source)

    def test_root_toast_hook_has_self_contained_build_types(self):
        source = read("src/hooks/use-toast.ts")

        self.assertNotIn("src/components/ui/toast", source)
        self.assertIn("type ToastActionElement = React.ReactElement", source)
        self.assertIn("onOpenChange?: (open: boolean) => void", source)
        self.assertIn("onOpenChange: (open: boolean) =>", source)

    def test_phone_number_verification_has_typed_window_and_error_guards(self):
        source = read("src/sections/assistant/phone-number-verification.tsx")

        self.assertIn("interface Window", source)
        self.assertIn("recaptchaVerifier?: RecaptchaVerifier", source)
        self.assertIn("function getAuthErrorCode(error: unknown): string | undefined", source)
        self.assertIn("getAuthErrorCode(error)", source)
        self.assertIn("if (!confirmationResult)", source)
        self.assertNotIn("error?.code", source)
        self.assertNotIn("console.log(\"Logged in user:\", userCredential.user)", source)
        self.assertIn('<Field.Code name="code" />', source)
        self.assertNotIn('<Field.Code name="code" label=', source)

    def test_hook_form_autocomplete_wrappers_avoid_controller_props_and_unused_events(self):
        country_source = read("src/components/hook-form/rhf-country-select.tsx")
        autocomplete_source = read("src/components/hook-form/rhf-autocomplete.tsx")

        self.assertNotIn("<Controller\n      sx=", country_source)
        self.assertIn("onChange={(_event, newValue)", country_source)
        self.assertIn("onChange={(_event, newValue)", autocomplete_source)
        self.assertNotIn("onChange={(event, newValue)", country_source)
        self.assertNotIn("onChange={(event, newValue)", autocomplete_source)

    def test_strict_ui_callbacks_mark_intentionally_unused_events(self):
        rating_source = read("src/components/hook-form/rhf-rating.tsx")
        table_source = read("src/components/table/use-table.ts")

        self.assertIn("onChange={(_event, newValue)", rating_source)
        self.assertIn("onChangePage = useCallback((_event: unknown, newPage: number)", table_source)
        self.assertNotIn("onChange={(event, newValue)", rating_source)
        self.assertNotIn("onChangePage = useCallback((event: unknown, newPage: number)", table_source)
