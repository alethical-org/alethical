from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path

SETTINGS_PATH = Path(__file__).resolve().parents[1] / "check_hosted_service_settings.py"
SPEC = importlib.util.spec_from_file_location(
    "check_hosted_service_settings", SETTINGS_PATH
)
assert SPEC is not None and SPEC.loader is not None
settings = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = settings
SPEC.loader.exec_module(settings)


class FakeFetch:
    def __init__(self, responses: dict[str, settings.HttpResponse]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, str, dict[str, str], object | None]] = []

    def __call__(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: object | None,
    ) -> settings.HttpResponse:
        self.calls.append((method, url, dict(headers), body))
        for marker, response in self.responses.items():
            if marker in url:
                return response
        raise AssertionError(f"unexpected request: {method} {url}")


class HostedSettingsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rows = settings.parse_doc(settings.DOC.read_text())

    def test_tracked_sources_hold_the_intended_values(self) -> None:
        self.assertGreater(len(self.rows), 70)
        self.assertEqual(
            self.rows[("GitHub Actions secrets", "REPO_SETTINGS_TOKEN")].intended
            if ("GitHub Actions secrets", "REPO_SETTINGS_TOKEN") in self.rows
            else "absent by design",
            "absent by design",
        )
        self.assertEqual(
            self.rows[("Vercel environment variables", "EXPO_PUBLIC_API_URL")].intended,
            "Preview, Production",
        )
        confirmation_template = settings.EMAIL_CONFIRMATION_TEMPLATE.read_text(
            encoding="utf-8"
        )
        magic_link_template = settings.MAGIC_LINK_TEMPLATE.read_text(encoding="utf-8")
        self.assertTrue(
            settings._is_signup_or_code_template(
                confirmation_template, legacy_confirmation=True
            )
        )
        self.assertTrue(
            settings._is_signup_or_code_template(
                magic_link_template, legacy_confirmation=False
            )
        )
        self.assertEqual(
            settings._codes(
                self.rows[("Supabase sign-in", "Email confirmation template")].intended
            )[0],
            "Your Alethical account",
        )
        self.assertTrue(all(row.automation for row in self.rows.values()))

    def test_magic_link_template_supports_signup_links_and_legacy_codes(self) -> None:
        template = settings.MAGIC_LINK_TEMPLATE.read_text(encoding="utf-8")
        self.assertTrue(
            settings._is_signup_or_code_template(template, legacy_confirmation=False)
        )
        for invalid in (
            template.replace("{{ .Token }}", "12345678"),
            template + '<a href="https://wrong.example">Open</a>',
            template + "{{.ConfirmationURL}}",
            template + "{{ .TokenHash}}",
            template + "{{.RedirectTo }}",
            template + "{{ .SiteURL }}",
            template + "{{ .Token }}",
            template.replace("{{ else }}", "{{ .Token }}{{ else }}"),
        ):
            with self.subTest(invalid=invalid[-40:]):
                self.assertFalse(
                    settings._is_signup_or_code_template(
                        invalid, legacy_confirmation=False
                    )
                )

    def test_confirmation_template_requires_code_and_exact_safe_link(self) -> None:
        template = settings.EMAIL_CONFIRMATION_TEMPLATE.read_text(encoding="utf-8")
        self.assertTrue(
            settings._is_signup_or_code_template(template, legacy_confirmation=True)
        )
        for invalid in (
            template.replace("{{ .Token }}", "12345678"),
            template.replace("&amp;type=email", "&amp;type=magiclink"),
            template.replace("{{ .TokenHash }}", "PRIVATE"),
            template + '<a href="https://wrong.example">Open</a>',
            template + "{{ .ConfirmationURL }}",
        ):
            with self.subTest(invalid=invalid[-40:]):
                self.assertFalse(
                    settings._is_signup_or_code_template(
                        invalid, legacy_confirmation=True
                    )
                )

    def test_workflow_reads_both_tracked_email_bodies(self) -> None:
        workflow = (
            settings.ROOT / ".github/workflows/hosted-service-settings.yml"
        ).read_text(encoding="utf-8")
        for path in (
            "supabase/templates/email-confirmation.html",
            "supabase/templates/account-code.html",
        ):
            self.assertEqual(workflow.count(path), 4)

    def test_markdown_cleanup_preserves_setting_underscores(self) -> None:
        self.assertEqual(
            settings._plain("Live with `REPO_SETTINGS_TOKEN`; #1557"),
            "Live with REPO_SETTINGS_TOKEN; #1557",
        )
        self.assertEqual(
            settings._plain("`SUPABASE_PROJECT_URL`"), "SUPABASE_PROJECT_URL"
        )

    def test_missing_required_provider_credentials_fail(self) -> None:
        fetch = FakeFetch(
            {
                "/repos/alethical-org/alethical": settings.HttpResponse(
                    200,
                    {
                        "visibility": "public",
                        "allow_squash_merge": True,
                        "allow_merge_commit": False,
                        "allow_rebase_merge": False,
                        "delete_branch_on_merge": True,
                    },
                )
            }
        )
        results = settings.Checker(
            self.rows,
            env={"GITHUB_REPOSITORY": "alethical-org/alethical"},
            fetch=fetch,
        ).run()
        self.assertTrue(any(result.state is settings.State.MATCH for result in results))
        self.assertTrue(
            any(
                result.state is settings.State.UNVERIFIED
                and result.provider.startswith("Vercel")
                for result in results
            )
        )
        self.assertTrue(
            any(
                result.state is settings.State.UNVERIFIED
                and result.provider.startswith("Railway")
                for result in results
            )
        )
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(settings.print_results(results), 1)

    def test_unreadable_public_github_row_is_not_drift_or_match(self) -> None:
        fetch = FakeFetch(
            {
                "/repos/alethical-org/alethical": settings.HttpResponse(
                    0, None, "network unavailable"
                )
            }
        )
        checker = settings.Checker(
            self.rows,
            env={"GITHUB_REPOSITORY": "alethical-org/alethical"},
            fetch=fetch,
        )
        checker.check_github()
        base_results = [
            result
            for result in checker.results
            if result.provider == "GitHub repository"
            and result.setting
            in {
                "Visibility",
                "Allow squash merge",
                "Allow merge commits",
                "Allow rebase merge",
                "Automatically delete head branches",
            }
        ]
        self.assertEqual(len(base_results), 1)
        self.assertTrue(
            all(result.state is settings.State.UNVERIFIED for result in base_results)
        )

    def test_production_keys_must_live_only_in_the_main_only_environment(self) -> None:
        rows = {
            key: row
            for key, row in self.rows.items()
            if key[0] == "GitHub Actions secrets"
        }
        names = sorted(name for _, name in rows)
        moved = [name for name in names if name != "VERCEL_TOKEN"]
        fetch = FakeFetch(
            {
                "/environments/production-keys/secrets": settings.HttpResponse(
                    200, {"secrets": [{"name": name} for name in moved]}
                ),
                "/actions/secrets": settings.HttpResponse(
                    200,
                    {"secrets": [{"name": "RAILWAY_TOKEN"}, {"name": "STRAY_KEY"}]},
                ),
            }
        )
        checker = settings.Checker(rows, env={}, fetch=fetch)
        checker._check_github_secrets("alethical-org/alethical", {})
        found = {result.setting: result for result in checker.results}

        self.assertIs(found["SUPABASE_DB_PASSWORD"].state, settings.State.MATCH)
        self.assertIs(found["VERCEL_TOKEN"].state, settings.State.DRIFT)
        self.assertIn("missing from the production-keys", found["VERCEL_TOKEN"].detail)
        self.assertIs(found["RAILWAY_TOKEN"].state, settings.State.DRIFT)
        self.assertIn("repository copy", found["RAILWAY_TOKEN"].detail)
        self.assertEqual(found["Undocumented names"].detail, "STRAY_KEY")

    def test_unreadable_environment_secret_list_is_not_a_match(self) -> None:
        rows = {
            key: row
            for key, row in self.rows.items()
            if key[0] == "GitHub Actions secrets"
        }
        fetch = FakeFetch(
            {
                "/environments/production-keys/secrets": settings.HttpResponse(
                    403, None
                ),
                "/actions/secrets": settings.HttpResponse(200, {"secrets": []}),
            }
        )
        checker = settings.Checker(rows, env={}, fetch=fetch)
        checker._check_github_secrets("alethical-org/alethical", {})

        self.assertTrue(checker.results)
        self.assertFalse(
            any(result.state is settings.State.MATCH for result in checker.results)
        )

    def test_email_comparison_ignores_the_final_line_break_supabase_drops(self) -> None:
        self.assertTrue(settings._same_email_text("<p>Hi</p>", "<p>Hi</p>\n"))
        self.assertFalse(settings._same_email_text("<p>Hi</p>", "<p>Hey</p>\n"))
        self.assertFalse(settings._same_email_text(None, "<p>Hi</p>\n"))

    def test_email_drift_names_the_part_and_position_without_quoting(self) -> None:
        detail = settings._template_difference(
            "magic-link body", "<p>Enter code</p>", "<p>Enter code</p>\n"
        )
        self.assertEqual(
            detail,
            "magic-link body first differs at character 17 "
            "(live 17 characters, tracked 18)",
        )
        self.assertNotIn("Enter", detail)
        self.assertEqual(
            settings._template_difference("confirmation subject", None, "Hi"),
            "confirmation subject is missing",
        )

    def test_github_admin_rows_stay_unchecked_without_admin_token(self) -> None:
        fetch = FakeFetch(
            {
                "/repos/alethical-org/alethical": settings.HttpResponse(
                    200, {"visibility": "public"}
                )
            }
        )
        results = settings.Checker(
            self.rows,
            env={
                "GITHUB_REPOSITORY": "alethical-org/alethical",
                "GITHUB_READ_TOKEN": "test-read-token",
            },
            fetch=fetch,
        ).run()
        merge_settings = {
            "CodeQL code scanning",
            "Allow squash merge",
            "Allow merge commits",
            "Allow rebase merge",
            "Automatically delete head branches",
        }
        admin_results = [
            result
            for result in results
            if result.provider == "GitHub repository"
            and result.setting in merge_settings
        ]
        self.assertEqual(len(admin_results), 5)
        self.assertTrue(
            all(result.state is settings.State.UNCHECKED for result in admin_results)
        )
        self.assertFalse(any("code-scanning" in call[1] for call in fetch.calls))

    def test_codeql_default_setup_reads_state_coverage_and_schedule(self) -> None:
        configured = {
            "state": "configured",
            "languages": ["python", "javascript-typescript", "actions"],
            "schedule": "weekly",
        }
        cases = [
            (configured, settings.State.MATCH),
            (
                {
                    **configured,
                    "languages": [
                        "actions",
                        "javascript",
                        "javascript-typescript",
                        "python",
                        "typescript",
                    ],
                },
                settings.State.MATCH,
            ),
            ({"state": "not-configured"}, settings.State.DRIFT),
            ({**configured, "languages": ["python"]}, settings.State.DRIFT),
            ({**configured, "languages": []}, settings.State.DRIFT),
            ({**configured, "schedule": None}, settings.State.DRIFT),
            ({**configured, "schedule": "monthly"}, settings.State.DRIFT),
            ({**configured, "state": "pending"}, settings.State.UNVERIFIED),
            ({**configured, "state": {}}, settings.State.UNVERIFIED),
            ({**configured, "languages": "python"}, settings.State.UNVERIFIED),
            ({**configured, "languages": [{}]}, settings.State.UNVERIFIED),
            ({**configured, "schedule": {}}, settings.State.UNVERIFIED),
            ({}, settings.State.UNVERIFIED),
            ([], settings.State.UNVERIFIED),
            *[
                (
                    {key: value for key, value in configured.items() if key != field},
                    settings.State.UNVERIFIED,
                )
                for field in configured
            ],
        ]
        responses = [
            (settings.HttpResponse(200, value), expected) for value, expected in cases
        ] + [
            (settings.HttpResponse(status, None), settings.State.UNVERIFIED)
            for status in (0, 403, 404, 503)
        ]
        for response, expected in responses:
            with self.subTest(response=response):
                fetch = FakeFetch(
                    {
                        "/code-scanning/default-setup": response,
                        "/repos/alethical-org/alethical": settings.HttpResponse(
                            200, {"visibility": "public"}
                        ),
                        "/orgs/alethical-org": settings.HttpResponse(403, None),
                    }
                )
                checker = settings.Checker(
                    self.rows,
                    env={"REPO_SETTINGS_TOKEN": "test-admin-token"},
                    fetch=fetch,
                )
                checker.check_github()
                checker.classify_non_live_rows()
                results = [
                    result
                    for result in checker.results
                    if result.setting == "CodeQL code scanning"
                ]
                self.assertEqual(len(results), 1)
                self.assertIs(results[0].state, expected)
                calls = [call for call in fetch.calls if "code-scanning" in call[1]]
                self.assertEqual(
                    calls,
                    [
                        (
                            "GET",
                            f"{settings.GITHUB_API}/repos/alethical-org/alethical/"
                            "code-scanning/default-setup",
                            {
                                "Authorization": "Bearer test-admin-token",
                                "Accept": "application/vnd.github+json",
                            },
                            None,
                        )
                    ],
                )
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(
                        settings.print_results(results),
                        0 if expected is settings.State.MATCH else 1,
                    )

    def test_vercel_reads_names_and_targets_without_values(self) -> None:
        expected_env = [
            {
                "key": row.setting,
                "target": [
                    settings._plain(part).lower() for part in row.intended.split(",")
                ],
            }
            for row in self.rows.values()
            if row.section == "Vercel environment variables"
        ]
        fetch = FakeFetch(
            {
                "/v9/projects/project-id?": settings.HttpResponse(
                    200,
                    {
                        "name": "alethical-web",
                        "rootDirectory": None,
                        "link": {
                            "org": "alethical-org",
                            "repo": "alethical",
                            "productionBranch": "main",
                        },
                        "gitProviderOptions": {"createDeployments": "enabled"},
                        "ssoProtection": {
                            "deploymentType": "all_except_custom_domains"
                        },
                        "protectionBypass": {
                            "id": {
                                "scope": "automation-bypass",
                                "isEnvVar": True,
                            }
                        },
                    },
                ),
                "/domains?": settings.HttpResponse(
                    200,
                    {
                        "domains": [
                            {"name": "www.alethical.com"},
                            {
                                "name": "alethical.com",
                                "redirect": "www.alethical.com",
                                "redirectStatusCode": 308,
                            },
                        ]
                    },
                ),
                "/env?": settings.HttpResponse(200, {"envs": expected_env}),
            }
        )
        checker = settings.Checker(
            self.rows,
            env={
                "VERCEL_TOKEN": "test-token",
                "VERCEL_ORG_ID": "team-id",
                "VERCEL_PROJECT_ID": "project-id",
            },
            fetch=fetch,
        )
        checker.check_vercel()
        self.assertTrue(checker.results)
        self.assertTrue(
            all(result.state is settings.State.MATCH for result in checker.results)
        )
        self.assertTrue(all("decrypt" not in url for _, url, _, _ in fetch.calls))
        self.assertTrue(all(body is None for _, _, _, body in fetch.calls))

    def test_railway_asks_for_masked_variable_names_only(self) -> None:
        variable_names = {
            row.setting: {"isSealed": True}
            for row in self.rows.values()
            if row.section == "Railway environment variables"
            and settings._plain(row.intended).lower().startswith("present")
        }
        fetch = FakeFetch(
            {
                "graphql/v2": settings.HttpResponse(
                    200,
                    {
                        "data": {
                            "projectToken": {
                                "project": {"id": "project-id", "name": "alethical"},
                                "environment": {
                                    "id": "environment-id",
                                    "name": "production",
                                },
                            }
                        }
                    },
                )
            }
        )
        checker = settings.Checker(
            self.rows,
            env={"RAILWAY_TOKEN": "test-token"},
            fetch=fetch,
        )

        responses = iter(
            [
                fetch.responses["graphql/v2"],
                settings.HttpResponse(
                    200,
                    {
                        "data": {
                            "project": {
                                "services": {
                                    "edges": [
                                        {
                                            "node": {
                                                "id": "service-id",
                                                "name": "alethical-api",
                                            }
                                        }
                                    ]
                                }
                            },
                            "environment": {
                                "config": {
                                    "services": {
                                        "service-id": {
                                            "source": {
                                                "repo": "alethical-org/alethical",
                                                "branch": "main",
                                                "checkSuites": False,
                                            },
                                            "deploy": {
                                                "preDeployCommand": None,
                                                "healthcheckPath": "/healthz",
                                            },
                                            "variables": variable_names,
                                        }
                                    }
                                }
                            },
                        }
                    },
                ),
                settings.HttpResponse(
                    200,
                    {
                        "data": {
                            "serviceInstance": {"railwayConfigFile": None},
                        }
                    },
                ),
                settings.HttpResponse(
                    200,
                    {
                        "data": {
                            "domains": {
                                "serviceDomains": [
                                    {
                                        "domain": "alethical-api-production.up.railway.app"
                                    }
                                ],
                                "customDomains": [],
                            }
                        }
                    },
                ),
            ]
        )

        def railway_fetch(method, url, headers, body):
            fetch.calls.append((method, url, dict(headers), body))
            return next(responses)

        checker.fetch = railway_fetch
        checker.check_railway()
        self.assertTrue(checker.results)
        self.assertTrue(
            all(result.state is settings.State.MATCH for result in checker.results)
        )
        config_file = next(
            result
            for result in checker.results
            if result.provider == "Railway project"
            and result.setting == "Configuration file"
        )
        self.assertIs(config_file.state, settings.State.MATCH)
        self.assertEqual(len(fetch.calls), 4)
        config_body = str(fetch.calls[1][3])
        self.assertIn("decryptVariables: false", config_body)
        self.assertNotIn("test-token", config_body)
        config_file_body = fetch.calls[2][3]
        self.assertIsInstance(config_file_body, dict)
        self.assertIn("railwayConfigFile", str(config_file_body))
        self.assertEqual(
            config_file_body["variables"],
            {"environmentId": "environment-id", "serviceId": "service-id"},
        )

    def test_railway_default_config_file_matches_root_railway_json(self) -> None:
        fetch = FakeFetch(
            {
                "graphql/v2": settings.HttpResponse(
                    200,
                    {"data": {"serviceInstance": {"railwayConfigFile": None}}},
                )
            }
        )
        checker = settings.Checker(self.rows, env={}, fetch=fetch)

        checker._check_railway_config_file(
            "environment-id", "service-id", {"project-access-token": "test-token"}
        )

        result = next(
            result
            for result in checker.results
            if result.setting == "Configuration file"
        )
        self.assertIs(result.state, settings.State.MATCH)
        body = fetch.calls[0][3]
        self.assertIsInstance(body, dict)
        self.assertIn("railwayConfigFile", str(body))
        self.assertEqual(
            body["variables"],
            {"environmentId": "environment-id", "serviceId": "service-id"},
        )

    def test_railway_config_file_uses_trusted_checker(self) -> None:
        row = self.rows[("Railway project", "Configuration file")]
        self.assertTrue(settings._plain(row.automation).startswith("Live"))

    def test_railway_custom_config_file_is_reported_as_drift(self) -> None:
        fetch = FakeFetch(
            {
                "graphql/v2": settings.HttpResponse(
                    200,
                    {
                        "data": {
                            "serviceInstance": {
                                "railwayConfigFile": "/backend/railway.toml"
                            }
                        }
                    },
                )
            }
        )
        checker = settings.Checker(self.rows, env={}, fetch=fetch)

        checker._check_railway_config_file(
            "environment-id", "service-id", {"project-access-token": "test-token"}
        )

        result = next(
            result
            for result in checker.results
            if result.setting == "Configuration file"
        )
        self.assertIs(result.state, settings.State.DRIFT)
        self.assertIn("backend/railway.toml", result.detail)

    def test_railway_code_settings_name_the_exact_unchecked_read(self) -> None:
        settings_from_code = {
            "Build command",
            "Before-deploy command",
            "Start command",
            "Healthcheck path",
            "Healthcheck timeout",
            "Restart policy",
        }
        rows = {
            row.setting: row
            for row in self.rows.values()
            if row.section == "Railway project" and row.setting in settings_from_code
        }
        self.assertEqual(set(rows), settings_from_code)
        self.assertTrue(
            all(
                "typed effective-deployment fields" in row.automation
                and "RAILWAY_TOKEN" in row.automation
                for row in rows.values()
            )
        )

        checker = settings.Checker(self.rows, env={}, fetch=FakeFetch({}))
        checker.classify_non_live_rows()
        results = {
            result.setting: result
            for result in checker.results
            if result.provider == "Railway project"
            and result.setting in settings_from_code
        }
        self.assertEqual(set(results), settings_from_code)
        self.assertTrue(
            all(result.state is settings.State.UNCHECKED for result in results.values())
        )

    def test_railway_absent_variable_is_checked_both_ways(self) -> None:
        present_names = {
            settings._plain(row.setting): {"isSealed": True}
            for row in self.rows.values()
            if row.section == "Railway environment variables"
            and settings._plain(row.intended).lower().startswith("present")
        }
        checker = settings.Checker(self.rows, env={}, fetch=FakeFetch({}))
        checker._check_railway_variables({"variables": present_names})
        internal = next(
            result
            for result in checker.results
            if result.setting == "INTERNAL_API_TOKEN"
        )
        self.assertIs(internal.state, settings.State.MATCH)

        checker = settings.Checker(self.rows, env={}, fetch=FakeFetch({}))
        checker._check_railway_variables(
            {"variables": {**present_names, "INTERNAL_API_TOKEN": {"isSealed": True}}}
        )
        internal = next(
            result
            for result in checker.results
            if result.setting == "INTERNAL_API_TOKEN"
        )
        self.assertIs(internal.state, settings.State.DRIFT)
        self.assertIn("documented as absent", internal.detail)

    def test_supabase_refreshes_read_only_oauth_and_compares_auth_config(self) -> None:
        confirmation_template = settings.EMAIL_CONFIRMATION_TEMPLATE.read_text(
            encoding="utf-8"
        )
        magic_link_template = settings.MAGIC_LINK_TEMPLATE.read_text(encoding="utf-8")
        fetch = FakeFetch(
            {
                "/v1/oauth/token": settings.HttpResponse(
                    200,
                    {
                        "access_token": "short-lived-access-token",
                        "refresh_token": "next-refresh-token",
                        "expires_in": 3600,
                        "token_type": "Bearer",
                    },
                ),
                "/config/auth": settings.HttpResponse(
                    200,
                    {
                        "site_url": "https://www.alethical.com",
                        "uri_allow_list": ",".join(
                            [
                                "https://www.alethical.com/**",
                                "https://alethical.ai/**",
                                "https://alethicalfinance.com/**",
                                "https://finance.alethical.com/**",
                                "http://localhost:8081/**",
                                "http://127.0.0.1:8081/**",
                                "http://localhost:19006/**",
                                "http://127.0.0.1:19006/**",
                                "alethical://auth/callback",
                            ]
                        ),
                        "external_email_enabled": True,
                        "external_google_enabled": True,
                        "mailer_autoconfirm": False,
                        "security_manual_linking_enabled": False,
                        "password_min_length": 8,
                        "password_required_characters": "",
                        "password_hibp_enabled": False,
                        "security_update_password_require_reauthentication": False,
                        "security_captcha_enabled": False,
                        "mailer_subjects_confirmation": "Your Alethical account",
                        "mailer_templates_confirmation_content": confirmation_template,
                        "mailer_subjects_magic_link": "Your Alethical account",
                        "mailer_templates_magic_link_content": magic_link_template,
                        "mailer_templates_recovery_content": (
                            '<a href="{{ .RedirectTo }}&amp;token_hash={{ .TokenHash }}'
                            '&amp;type=recovery">Reset</a>'
                        ),
                        "mailer_notifications_password_changed_enabled": True,
                        "smtp_host": "smtp.resend.com",
                        "smtp_admin_email": "ask@alethical.com",
                        "smtp_pass": "private-smtp-password",
                        "mailer_otp_exp": 3600,
                        "mailer_otp_length": 8,
                        "rate_limit_email_sent": 30,
                        "rate_limit_otp": 30,
                    },
                ),
            }
        )
        with tempfile.TemporaryDirectory() as directory:
            refresh_path = Path(directory) / "refresh-token"
            next_refresh_path = Path(directory) / "next-refresh-token"
            refresh_path.write_text("refresh-token")
            checker = settings.Checker(
                self.rows,
                env={
                    "SUPABASE_OAUTH_REQUIRED": "true",
                    "SUPABASE_OAUTH_STATE_REQUIRED": "true",
                    "SUPABASE_OAUTH_CLIENT_ID": "client-id",
                    "SUPABASE_OAUTH_CLIENT_SECRET": "client-secret",
                    "SUPABASE_OAUTH_REFRESH_TOKEN_FILE": str(refresh_path),
                    "SUPABASE_OAUTH_NEXT_REFRESH_TOKEN_FILE": str(next_refresh_path),
                    "SUPABASE_PROJECT_REF": "naakzorbkqqgbsreulqi",
                },
                fetch=fetch,
            )

            checker.check_supabase()
            checker.classify_non_live_rows()
            self.assertEqual(next_refresh_path.read_text(), "next-refresh-token")
            self.assertEqual(next_refresh_path.stat().st_mode & 0o777, 0o600)

        supabase_results = [
            result
            for result in checker.results
            if result.provider == "Supabase sign-in"
        ]
        self.assertEqual(len(supabase_results), 19)
        self.assertEqual(
            sum(result.state is settings.State.MATCH for result in supabase_results), 18
        )
        unsupported = next(
            result
            for result in supabase_results
            if result.setting == "Sign-up and sign-in limit"
        )
        self.assertIs(unsupported.state, settings.State.UNCHECKED)
        self.assertEqual([call[0] for call in fetch.calls], ["POST", "GET"])
        self.assertEqual(
            fetch.calls[0][3],
            {"grant_type": "refresh_token", "refresh_token": "refresh-token"},
        )
        self.assertIn("Basic ", fetch.calls[0][2]["Authorization"])
        self.assertEqual(fetch.calls[1][3], None)
        self.assertTrue(all(call[0] != "PATCH" for call in fetch.calls))

    def test_supabase_checker_accepts_the_old_confirmation_contract_between_prs(
        self,
    ) -> None:
        legacy_rows = dict(self.rows)
        for setting in ("Email code lifetime", "Email code length"):
            legacy_rows.pop(("Supabase sign-in", setting))
        confirmation_key = ("Supabase sign-in", "Email confirmation template")
        confirmation_row = legacy_rows[confirmation_key]
        legacy_rows[confirmation_key] = settings.DocRow(
            section=confirmation_row.section,
            setting=confirmation_row.setting,
            intended=(
                "Supabase `RedirectTo` followed by `TokenHash`; the app supplies "
                "Alethical `/confirm` with its private values after `#`"
            ),
            automation=confirmation_row.automation,
        )
        fetch = FakeFetch(
            {
                "/v1/oauth/token": settings.HttpResponse(
                    200,
                    {"access_token": "short-lived", "token_type": "Bearer"},
                ),
                "/config/auth": settings.HttpResponse(
                    200,
                    {
                        "site_url": "https://www.alethical.com",
                        "uri_allow_list": ",".join(
                            [
                                "https://www.alethical.com/**",
                                "https://alethical.ai/**",
                                "https://alethicalfinance.com/**",
                                "https://finance.alethical.com/**",
                                "http://localhost:8081/**",
                                "http://127.0.0.1:8081/**",
                                "http://localhost:19006/**",
                                "http://127.0.0.1:19006/**",
                                "alethical://auth/callback",
                            ]
                        ),
                        "mailer_templates_confirmation_content": (
                            '<a href="{{ .RedirectTo }}&amp;token_hash={{ .TokenHash }}'
                            '&amp;type=email">Confirm</a>'
                        ),
                    },
                ),
            }
        )
        checker = settings.Checker(
            legacy_rows,
            env={
                "SUPABASE_OAUTH_REQUIRED": "true",
                "SUPABASE_OAUTH_CLIENT_ID": "client-id",
                "SUPABASE_OAUTH_CLIENT_SECRET": "client-secret",
                "SUPABASE_OAUTH_REFRESH_TOKEN": "refresh-token",
                "SUPABASE_PROJECT_REF": "naakzorbkqqgbsreulqi",
            },
            fetch=fetch,
        )
        checker.check_supabase()
        checker.classify_non_live_rows()
        confirmation_result = next(
            result
            for result in checker.results
            if result.setting == "Email confirmation template"
        )
        self.assertIs(confirmation_result.state, settings.State.MATCH)
        self.assertFalse(
            any(
                "no checker owns the row" in result.detail
                for result in checker.results
                if result.provider == "Supabase sign-in"
            )
        )

    def test_missing_or_expired_supabase_grant_fails_as_unreadable(self) -> None:
        checker = settings.Checker(
            self.rows,
            env={
                "SUPABASE_OAUTH_REQUIRED": "true",
                "SUPABASE_PROJECT_REF": "naakzorbkqqgbsreulqi",
            },
            fetch=FakeFetch({}),
        )
        checker.check_supabase()
        missing_results = [
            result
            for result in checker.results
            if result.provider == "Supabase sign-in"
        ]
        self.assertEqual(len(missing_results), 18)
        self.assertTrue(
            all(result.state is settings.State.UNVERIFIED for result in missing_results)
        )

        fetch = FakeFetch(
            {"/v1/oauth/token": settings.HttpResponse(401, None, "HTTP 401")}
        )
        checker = settings.Checker(
            self.rows,
            env={
                "SUPABASE_OAUTH_REQUIRED": "true",
                "SUPABASE_OAUTH_CLIENT_ID": "client-id",
                "SUPABASE_OAUTH_CLIENT_SECRET": "client-secret",
                "SUPABASE_OAUTH_REFRESH_TOKEN": "expired-refresh-token",
                "SUPABASE_PROJECT_REF": "naakzorbkqqgbsreulqi",
            },
            fetch=fetch,
        )
        checker.check_supabase()
        expired_results = [
            result
            for result in checker.results
            if result.provider == "Supabase sign-in"
        ]
        self.assertTrue(
            all(result.state is settings.State.UNVERIFIED for result in expired_results)
        )
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(settings.print_results(expired_results), 1)

    def test_supabase_failures_identify_the_stage_without_exposing_secrets(
        self,
    ) -> None:
        for stage in ("renewal", "settings read"):
            for status in (0, 401, 404, 429, 503, 200):
                with (
                    self.subTest(stage=stage, status=status),
                    tempfile.TemporaryDirectory() as directory,
                ):
                    output = Path(directory) / "next-refresh-token"
                    # Even a malformed success must remain unreadable, not matched.
                    failure = settings.HttpResponse(
                        status, {"secret": "private-response"}, "private-error"
                    )
                    responses = {"/v1/oauth/token": failure}
                    if stage == "settings read":
                        responses = {
                            "/v1/oauth/token": settings.HttpResponse(
                                200,
                                {
                                    "access_token": "private-access",
                                    "refresh_token": "private-refresh",
                                    "token_type": "bearer",
                                },
                            ),
                            "/config/auth": settings.HttpResponse(
                                status, ["private-response"], "private-error"
                            ),
                        }
                    fetch = FakeFetch(responses)
                    checker = settings.Checker(
                        self.rows,
                        env={
                            "SUPABASE_OAUTH_REQUIRED": "true",
                            "SUPABASE_OAUTH_STATE_REQUIRED": "true",
                            "SUPABASE_OAUTH_CLIENT_ID": "client-id",
                            "SUPABASE_OAUTH_CLIENT_SECRET": "private-client",
                            "SUPABASE_OAUTH_REFRESH_TOKEN": "private-old-refresh",
                            "SUPABASE_OAUTH_NEXT_REFRESH_TOKEN_FILE": str(output),
                            "SUPABASE_PROJECT_REF": "test-project",
                        },
                        fetch=fetch,
                    )
                    checker.check_supabase()
                    self.assertEqual(len(checker.results), 18)
                    self.assertTrue(
                        all(
                            result.state is settings.State.UNVERIFIED
                            for result in checker.results
                        )
                    )
                    expected = (
                        "Supabase OAuth renewal failed"
                        if stage == "renewal"
                        else "Supabase sign-in settings read failed"
                    )
                    reason = (
                        f"HTTP {status}"
                        if status not in {0, 200}
                        else "request failed"
                        if status == 0
                        else "invalid token response"
                        if stage == "renewal"
                        else "invalid settings response"
                    )
                    expected += f": {reason}"
                    if stage == "renewal":
                        expected += "; sign-in settings were not read"
                    self.assertTrue(
                        all(expected == row.detail for row in checker.results)
                    )
                    self.assertEqual(len(fetch.calls), 1 if stage == "renewal" else 2)
                    self.assertEqual(output.exists(), stage == "settings read")
                    if output.exists():
                        self.assertEqual(output.read_text(), "private-refresh")
                        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
                    stream = io.StringIO()
                    with contextlib.redirect_stdout(stream):
                        self.assertEqual(settings.print_results(checker.results), 1)
                    self.assertNotIn("private-", stream.getvalue())

    def test_supabase_template_drift_never_prints_template_contents(self) -> None:
        confirmation_template = settings.EMAIL_CONFIRMATION_TEMPLATE.read_text(
            encoding="utf-8"
        )
        magic_link_template = settings.MAGIC_LINK_TEMPLATE.read_text(encoding="utf-8")
        expected = {
            "mailer_subjects_confirmation": "Your Alethical account",
            "mailer_templates_confirmation_content": confirmation_template,
            "mailer_subjects_magic_link": "Your Alethical account",
            "mailer_templates_magic_link_content": magic_link_template,
        }
        cases = (
            "mailer_subjects_confirmation",
            "mailer_templates_confirmation_content",
            "mailer_subjects_magic_link",
            "mailer_templates_magic_link_content",
        )
        for field in cases:
            with self.subTest(field=field):
                private_value = f"PRIVATE-{field}"
                fetch = FakeFetch(
                    {
                        "/v1/oauth/token": settings.HttpResponse(
                            200,
                            {"access_token": "short-lived", "token_type": "Bearer"},
                        ),
                        "/config/auth": settings.HttpResponse(
                            200,
                            {**expected, field: private_value},
                        ),
                    }
                )
                checker = settings.Checker(
                    self.rows,
                    env={
                        "SUPABASE_OAUTH_REQUIRED": "true",
                        "SUPABASE_OAUTH_CLIENT_ID": "client-id",
                        "SUPABASE_OAUTH_CLIENT_SECRET": "client-secret",
                        "SUPABASE_OAUTH_REFRESH_TOKEN": "refresh-token",
                        "SUPABASE_PROJECT_REF": "naakzorbkqqgbsreulqi",
                    },
                    fetch=fetch,
                )
                checker.check_supabase()
                template_result = next(
                    result
                    for result in checker.results
                    if result.setting == "Email confirmation template"
                )
                self.assertIs(template_result.state, settings.State.DRIFT)
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    settings.print_results(checker.results)
                self.assertNotIn(private_value, output.getvalue())
                self.assertNotIn(confirmation_template, output.getvalue())
                self.assertNotIn(magic_link_template, output.getvalue())

    def test_supabase_does_not_consume_state_without_a_safe_output_file(self) -> None:
        fetch = FakeFetch({})
        checker = settings.Checker(
            self.rows,
            env={
                "SUPABASE_OAUTH_REQUIRED": "true",
                "SUPABASE_OAUTH_STATE_REQUIRED": "true",
                "SUPABASE_OAUTH_CLIENT_ID": "client-id",
                "SUPABASE_OAUTH_CLIENT_SECRET": "client-secret",
                "SUPABASE_OAUTH_REFRESH_TOKEN": "refresh-token",
                "SUPABASE_PROJECT_REF": "naakzorbkqqgbsreulqi",
            },
            fetch=fetch,
        )

        checker.check_supabase()

        self.assertEqual(fetch.calls, [])
        self.assertTrue(
            all(result.state is settings.State.UNVERIFIED for result in checker.results)
        )

    def test_supabase_does_not_refresh_when_the_state_file_is_missing(self) -> None:
        fetch = FakeFetch({})
        checker = settings.Checker(
            self.rows,
            env={
                "SUPABASE_OAUTH_REQUIRED": "true",
                "SUPABASE_OAUTH_STATE_REQUIRED": "true",
                "SUPABASE_OAUTH_CLIENT_ID": "client-id",
                "SUPABASE_OAUTH_CLIENT_SECRET": "client-secret",
                "SUPABASE_OAUTH_REFRESH_TOKEN_FILE": "/missing/refresh-token",
                "SUPABASE_OAUTH_NEXT_REFRESH_TOKEN_FILE": "/tmp/next-refresh-token",
                "SUPABASE_PROJECT_REF": "naakzorbkqqgbsreulqi",
            },
            fetch=fetch,
        )

        checker.check_supabase()

        self.assertEqual(fetch.calls, [])
        self.assertTrue(
            all(result.state is settings.State.UNVERIFIED for result in checker.results)
        )

    def test_explicit_access_gaps_are_visible_but_not_matches(self) -> None:
        gap = settings.Result(
            settings.State.UNCHECKED,
            "Supabase sign-in",
            "Email provider",
            "Supabase OAuth auth:read grant; #1558",
        )
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = settings.print_results([gap])
        self.assertEqual(exit_code, 0)
        self.assertIn("0 matched", output.getvalue())
        self.assertIn("not counted as passing", output.getvalue())


if __name__ == "__main__":
    unittest.main()
