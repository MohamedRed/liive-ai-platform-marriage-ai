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

    def test_phone_auth_checks_the_firebase_provider_and_verified_claim(self):
        client = read("src/auth/context/firebase/auth-provider.tsx")
        guard = read("functions-nodejs/src/domains/users/contact.ts")
        self.assertIn("session.signInProvider === 'phone'", client)
        self.assertIn("session.claims.phone_number === user.phoneNumber", client)
        self.assertIn('sign_in_provider === "phone"', guard)
        self.assertIn('user.phoneNumber !== auth.token.phone_number', guard)
        self.assertIn('initializeRegistration(getFirestore(), user)', guard)
        for name in ("interview-access", "confirmed-answers", "answer-review"):
            handler = read(f"functions-nodejs/src/domains/marriage/{name}.ts")
            self.assertIn("verifiedContact(request.auth?.token)", handler)

    def test_python_livekit_callable_requires_both_current_approvals_and_isolation(self):
        source = read("functions-python/main.py")
        guard = read("functions-python/video_authorization.py")
        token = read("functions-python/video_token.py")
        self.assertIn("if req.auth is None", source)
        self.assertIn("FunctionsErrorCode.UNAUTHENTICATED", source)
        self.assertIn("parse_supervised_video_request(req.data)", source)
        self.assertLess(source.index("authorization = authorize_supervised_video_room"),
                        source.index("return admission(authorization"))
        self.assertIn('"accessToken": sign_admission(authorization', token)
        for term in ("MATCH_DECISIONS", "acceptedBy", "approvedBy", "member_stamp", "MATCH_EXCLUSIONS"):
            self.assertIn(term, guard)
        self.assertNotIn("MATCHES", guard + source)
        for term in ("max_participants=2", "room=authorization.room", "can_publish_data=False",
                     "can_update_own_metadata=False", "RoomAgentDispatch", "timedelta(seconds=60)"):
            self.assertIn(term, token)
        self.assertNotIn("OPENAI_API_KEY", source + token)

    def test_root_toast_hook_has_self_contained_build_types(self):
        source = read("src/hooks/use-toast.ts")

        self.assertNotIn("src/components/ui/toast", source)
        self.assertIn("type ToastActionElement = React.ReactElement", source)
        self.assertIn("onOpenChange?: (open: boolean) => void", source)
        self.assertIn("onOpenChange: (open: boolean) =>", source)

    def test_phone_number_verification_uses_firebase_challenge_and_no_global_code_storage(self):
        source = read("src/sections/auth/firebase/registration/phone.tsx")
        self.assertIn("VITE_JM_PHONE_AUTH === 'sandbox'", source)
        self.assertIn("new RecaptchaVerifier(AUTH", source)
        self.assertIn("signInWithPhoneNumber(AUTH, number, guard)", source)
        self.assertIn("challenge.current.confirm(code)", source)
        self.assertIn("verifier.current?.clear()", source)
        self.assertIn("count ? referral : undefined", source)
        for term in ("window.", "Storage", "console.", "appVerificationDisabledForTesting"):
            self.assertNotIn(term, source)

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
