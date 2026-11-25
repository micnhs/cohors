"""Tests for scripts/preflight.py with fakes only: no real commands, network or port access.

Run from the repository root:
    python -m unittest discover -s scripts -p "test_*.py" -v
    python scripts/test_preflight.py
"""

import contextlib
import io
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import preflight  # noqa: E402
from preflight import GREEN, RED, YELLOW, CmdResult, Context, fill  # noqa: E402

SUB = "11111111-2222-3333-4444-555555555555"
OTHER_SUB = "66666666-7777-8888-9999-000000000000"
OBJ = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
APP = "12345678-1234-1234-1234-123456789abc"
TENANT = "99999999-8888-7777-6666-555555555555"
USER = "someone@example.com"
SUB_NAME = "Example Subscription"
CUSTOM_INDEX = "https://192.0.2.10/simple/"
SUBNET = "192.0.2.0/27"
MISSING_DOTENV = HERE / "no-such-dir" / ".env"
MASKED_SUB = "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxx5555"
GUID_IN_TEXT = re.compile(preflight.GUID_PATTERN)
ENV_KEYS = (
    "AZURE_LOCATION", "PIP_INDEX_URL", "NPM_CONFIG_REGISTRY", "NO_COLOR", "FORCE_COLOR", "PYTHON_COLORS", "ENTRA_SKIP",
    "ALERT_EMAIL", "FABRIC_GATEWAY_SUBNET_PREFIX", "PE_SUBNET_NSG_ID", "FABRIC_GATEWAY_SUBNET_NSG_ID", "ENABLE_APPGW_SCHEDULE",
)
CORE_IDS = [
    "azd", "az", "hook-shell", "python", "git", "sqlcmd", "az-login", "azd-login", "roles", "providers", "quota", "policy",
    "entra", "alert-email",
]
EXPECTED_IDS = {
    "L": ["python", "git", "arch", "docker", "compose", "ports", "registries"],
    "C": CORE_IDS,
    "F": CORE_IDS + ["fabric-subnet", "fabric-tenant"],
}
RESULT_RE = re.compile(r"^\[(GREEN |YELLOW|RED   )\] ([a-z-]+)  (\S.*)$")
FIX_RE = re.compile(r"^ {9}fix: (\S.*)$")
SUMMARY_RE = re.compile(r"^Summary: (\d+) green, (\d+) yellow, (\d+) red\.$")


def expected_ids(profile, windows=os.name == "nt"):
    ids = list(EXPECTED_IDS[profile])
    if profile != "L" and not windows:
        ids.insert(ids.index("hook-shell") + 1, "openssl")
    return ids


def cmd(key, **values):
    return " ".join(fill(key, **values))


def account(user_type="user", name=USER, subscription=SUB):
    return json.dumps(
        {"id": subscription, "name": SUB_NAME, "tenantId": TENANT, "user": {"name": name, "type": user_type}}
    )


def roles(*names):
    return json.dumps([{"roleDefinitionName": name, "principalId": OBJ, "scope": f"/subscriptions/{SUB}"} for name in names])


def providers(overrides=None):
    """All namespaces Registered; overrides map a namespace to another state, or to None to drop it."""
    namespaces = preflight.PROVIDERS_C + preflight.PROVIDERS_F + (preflight.POWERPLATFORM, "Microsoft.Compute")
    states = {namespace: "Registered" for namespace in namespaces}
    for namespace, state in (overrides or {}).items():
        if state is None:
            states.pop(namespace, None)
        else:
            states[namespace] = state
    return json.dumps([{"namespace": namespace, "state": state} for namespace, state in states.items()])


def usage(free=None, drop=(), lower=False):
    """Usage items with 10 units more than required, unless free maps a model to another free capacity."""
    items = [{"name": {"value": "OpenAI.GlobalStandard.gpt-4o"}, "currentValue": 0.0, "limit": 450.0}]
    for model, sku, required in preflight.REQUIRED_MODELS:
        if model in drop:
            continue
        name = f"OpenAI.{sku}.{model}"
        available = (free or {}).get(model, required + 10)
        items.append({"name": {"value": name.lower() if lower else name}, "currentValue": 20.0, "limit": 20.0 + available})
    return json.dumps(items)


def azd_values(**values):
    """Output of azd env get-values; a value of None drops the key."""
    data = {
        "AZURE_ENV_NAME": "cohors-test",
        "AZURE_SUBSCRIPTION_ID": SUB,
        "AZURE_LOCATION": "swedencentral",
        "ALERT_EMAIL": USER,
        "FABRIC_GATEWAY_SUBNET_PREFIX": SUBNET,
    }
    data.update(values)
    return "".join(f'{key}="{value}"\n' for key, value in data.items() if value is not None)


def assignment(display_name, parameters=None, enforcement="Default"):
    item = {
        "name": "assignment-1",
        "displayName": display_name,
        "description": "",
        "policyDefinitionId": f"/providers/Microsoft.Authorization/policyDefinitions/{APP}",
        "enforcementMode": enforcement,
    }
    if parameters is not None:
        item["parameters"] = parameters
    return item


ALLOWED_POLICY = (0, json.dumps({"id": "authorizationPolicy", "defaultUserRolePermissions": {"allowedToCreateApps": True}}), "")
DENIED_POLICY = (0, json.dumps({"id": "authorizationPolicy", "defaultUserRolePermissions": {"allowedToCreateApps": False}}), "")
NO_AZD_ENV = (1, "", "ERROR: no default environment set")


def happy(extra=None):
    """Responses of a ready environment keyed by command line; in extra, None removes a command."""
    responses = {
        cmd("azd_version"): (0, "azd version 1.11.0 (commit 0123456789abcdef0123456789abcdef01234567)\n", ""),
        cmd("az_version"): (0, json.dumps({"azure-cli": "2.67.0", "azure-cli-core": "2.67.0", "extensions": {}}), ""),
        cmd("pwsh_version"): (0, "PowerShell 7.4.6\n", ""),
        cmd("jq_version"): (0, "jq-1.7.1\n", ""),
        cmd("openssl_version"): (0, "OpenSSL 3.0.13 30 Jan 2024 (Library: OpenSSL 3.0.13 30 Jan 2024)\n", ""),
        cmd("git_version"): (0, "git version 2.47.1.windows.1\n", ""),
        cmd("sqlcmd_version"): (0, "sqlcmd: 1.8.0\n", ""),
        cmd("docker_version"): (0, "27.3.1\n", ""),
        cmd("compose_version"): (0, "v2.29.7-desktop.1\n", ""),
        cmd("account_show"): (0, account(), ""),
        cmd("azd_login"): (0, f"Logged in to Azure as {USER}\n", ""),
        cmd("user_id"): (0, OBJ + "\n", ""),
        cmd("role_list", OBJECT_ID=OBJ, SUBSCRIPTION_ID=SUB): (0, roles("Owner"), ""),
        cmd("provider_list"): (0, providers(), ""),
        cmd("usage_list", LOCATION="swedencentral"): (0, usage(), ""),
        cmd("policy_list", SUBSCRIPTION_ID=SUB): (0, "[]", ""),
        cmd("graph_auth_policy"): ALLOWED_POLICY,
        cmd("graph_roles"): (0, json.dumps({"value": []}), ""),
        cmd("azd_env"): (0, azd_values(), ""),
    }
    for key, value in (extra or {}).items():
        if value is None:
            responses.pop(key, None)
        else:
            responses[key] = value
    return responses


class FakeRunner:
    def __init__(self, responses=None):
        self.responses = happy() if responses is None else responses
        self.calls = []
        self.violations = []

    def __call__(self, argv):
        self.calls.append(list(argv))
        if not preflight.is_allowed(argv):
            self.violations.append(list(argv))
        return CmdResult(*self.responses.get(" ".join(argv), (127, "", "not found")))

    def count(self, key):
        return self.calls.count(fill(key))


class FakeHttp:
    def __init__(self, unreachable=(), detail="name not resolved"):
        self.unreachable = set(unreachable)
        self.detail = detail
        self.urls = []

    def __call__(self, url, timeout=5):
        self.urls.append(url)
        return (False, self.detail) if url in self.unreachable else (True, "HTTP 200")


class Guard:
    """Fails the test when called."""

    def __init__(self):
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append(args)
        raise AssertionError("called during --dry-run")


class FakeStream(io.StringIO):
    def __init__(self, tty=False):
        super().__init__()
        self.tty = tty

    def isatty(self):
        return self.tty


def context(responses=None, profile="C", location="swedencentral", subscription=None, environ=None, windows=True,
            http=None, ports=None, machine="AMD64", python=(3, 12, 4)):
    return Context(
        profile=profile,
        location=location,
        runner=FakeRunner(responses),
        http_probe=http or FakeHttp(),
        port_probe=ports or (lambda port: False),
        subscription=subscription,
        environ={} if environ is None else environ,
        is_windows=windows,
        machine=machine,
        python_version=python,
        dotenv_path=MISSING_DOTENV,
    )


def signed_in(responses=None, **kwargs):
    ctx = context(responses, **kwargs)
    preflight.check_az_login(ctx)
    return ctx


class IsolatedTestCase(unittest.TestCase):
    """Clears the environment variables that affect the output and hides a real .env and CPU architecture."""

    def setUp(self):
        for patcher in (
            mock.patch.dict(os.environ),
            mock.patch.object(preflight, "DOTENV_PATH", MISSING_DOTENV),
            mock.patch("platform.machine", return_value="AMD64"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        for key in ENV_KEYS:
            os.environ.pop(key, None)

    def run_main(self, args, responses=None, http=None, ports=None, stream=None):
        runner = FakeRunner(responses)
        stream = stream or FakeStream()
        code = preflight.main(
            args, runner=runner, http_probe=http or FakeHttp(), port_probe=ports or (lambda port: False), stdout=stream
        )
        return code, stream.getvalue(), runner

    def report(self, text, profile="C", location="swedencentral"):
        """Check the format of a text report and return its results by check id."""
        lines = text.splitlines()
        self.assertEqual(lines[0], f"Cohors preflight: profile {profile}, location {location}")
        summary = SUMMARY_RE.match(lines[-1])
        self.assertIsNotNone(summary, lines[-1])
        results, last = {}, None
        for line in lines[1:-1]:
            fix = FIX_RE.match(line)
            if fix:
                self.assertTrue(last is not None and last["status"] != GREEN and last["fix"] is None, line)
                last["fix"] = fix.group(1)
                continue
            match = RESULT_RE.match(line)
            self.assertIsNotNone(match, line)
            last = {"status": match.group(1).strip(), "summary": match.group(3), "fix": None}
            results[match.group(2)] = last
        for check_id, result in results.items():
            if result["status"] != GREEN:
                self.assertTrue(result["fix"], check_id)
        counts = [sum(1 for result in results.values() if result["status"] == status) for status in (GREEN, YELLOW, RED)]
        self.assertEqual([int(number) for number in summary.groups()], counts)
        return results


class VersionTests(unittest.TestCase):
    def grade(self, check, key, response, **kwargs):
        return check(context(happy({cmd(key): response}), **kwargs))

    def test_parse_version_variants(self):
        cases = {
            "azd version 1.11.0 (commit 0123abc)": (1, 11, 0),
            "v2.24.4-desktop.1": (2, 24, 4),
            "2.29.7": (2, 29, 7),
            "PowerShell 7.4.6": (7, 4, 6),
            "jq-1.6": (1, 6, 0),
            "": None,
            "no version": None,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(preflight.parse_version(text), expected)

    def test_az_cli_version_reads_the_azure_cli_key(self):
        self.assertEqual(preflight.az_cli_version(json.dumps({"azure-cli-core": "2.10.0", "azure-cli": "2.67.0"})), (2, 67, 0))
        self.assertIsNone(preflight.az_cli_version("azure-cli 2.67.0"))
        self.assertIsNone(preflight.az_cli_version(json.dumps({"extensions": {}})))

    def test_azd(self):
        cases = [
            ((0, "azd version 1.10.0 (commit abc)\n", ""), GREEN),
            ((0, "azd version 1.9.6 (commit abc)\n", ""), RED),
            ((127, "", "not found"), RED),
        ]
        for response, status in cases:
            with self.subTest(response=response):
                result = self.grade(preflight.check_azd, "azd_version", response)
                self.assertEqual(result.status, status)
                if status == RED:
                    self.assertIn("1.10.0", result.remedy)

    def test_az(self):
        cases = [
            ((0, json.dumps({"azure-cli": "2.60.0"}), ""), GREEN),
            ((0, json.dumps({"azure-cli": "2.59.0"}), ""), RED),
            ((127, "", "not found"), RED),
        ]
        for response, status in cases:
            with self.subTest(response=response):
                self.assertEqual(self.grade(preflight.check_az, "az_version", response).status, status)

    def test_compose(self):
        cases = [
            ("v2.29.7-desktop.1", GREEN),
            ("2.24.4", GREEN),
            ("v2.24.3-desktop.1", YELLOW),
            ("1.29.2", RED),
        ]
        for version, status in cases:
            with self.subTest(version=version):
                result = self.grade(preflight.check_compose, "compose_version", (0, version + "\n", ""))
                self.assertEqual(result.status, status)
                if status == YELLOW:
                    self.assertIn("!override and !reset", result.remedy)
        for response in ((127, "", "not found"), (1, "", "docker: 'compose' is not a docker command.")):
            with self.subTest(response=response):
                result = self.grade(preflight.check_compose, "compose_version", response)
                self.assertEqual(result.status, RED)
                self.assertIn("Docker Compose v2 is required", result.remedy)

    def test_pwsh_on_windows(self):
        cases = [((0, "PowerShell 7.4.6\n", ""), GREEN), ((0, "PowerShell 6.2.7\n", ""), RED), ((127, "", "not found"), RED)]
        for response, status in cases:
            with self.subTest(response=response):
                result = self.grade(preflight.check_hook_shell, "pwsh_version", response, windows=True)
                self.assertEqual(result.status, status)
                if status == RED:
                    self.assertIn("PowerShell 7", result.remedy)

    def test_jq_and_openssl_outside_windows(self):
        result = self.grade(preflight.check_hook_shell, "jq_version", (127, "", "not found"), windows=False)
        self.assertEqual(result.status, RED)
        self.assertIn("infra/scripts/entra-app.sh", result.remedy)
        self.assertEqual(self.grade(preflight.check_hook_shell, "jq_version", (0, "jq-1.7.1\n", ""), windows=False).status, GREEN)
        result = self.grade(preflight.check_openssl, "openssl_version", (127, "", "not found"), windows=False)
        self.assertEqual(result.status, YELLOW)
        self.assertIn("appgw-cert.sh", result.remedy)

    def test_openssl_is_checked_outside_windows_only(self):
        self.assertIn("openssl", [check.id for check in preflight.build_checks("C", False, "swedencentral")])
        self.assertNotIn("openssl", [check.id for check in preflight.build_checks("C", True, "swedencentral")])

    def test_sqlcmd(self):
        self.assertEqual(self.grade(preflight.check_sqlcmd, "sqlcmd_version", (0, "sqlcmd: 1.8.0\n", "")).status, GREEN)
        for response in ((127, "", "not found"), (1, "", "Sqlcmd: '--version': Unknown Option.")):
            with self.subTest(response=response):
                result = self.grade(preflight.check_sqlcmd, "sqlcmd_version", response)
                self.assertEqual(result.status, YELLOW)
                self.assertIn("go-sqlcmd", result.remedy)


class MaskingTests(unittest.TestCase):
    def test_guid_keeps_last_four_characters(self):
        self.assertEqual(preflight.mask(f"subscription {SUB}."), f"subscription {MASKED_SUB}.")

    def test_email(self):
        self.assertEqual(preflight.mask(f"signed in as {USER}"), "signed in as s***@***")

    def test_custom_url(self):
        self.assertEqual(preflight.mask(f"index {CUSTOM_INDEX} failed"), "index <custom URL> failed")

    def test_public_url_is_kept(self):
        url = "https://graph.microsoft.com/v1.0/policies/authorizationPolicy"
        self.assertEqual(preflight.mask(url), url)

    def test_url_with_credentials_is_masked_even_on_a_public_host(self):
        self.assertEqual(preflight.mask("https://token@localhost/simple/"), "<custom URL>")

    def test_tenant_domain(self):
        domain = ".".join(["example", "onmicrosoft", "com"])
        self.assertEqual(preflight.mask(f"tenant {domain}"), "tenant <tenant domain>")

    def test_excerpt_masks_guid_and_email_in_stderr(self):
        text = preflight.excerpt(CmdResult(1, "", f"ERROR: AADSTS50076 for {USER}\n  in tenant {TENANT}"))
        self.assertEqual(text, f"ERROR: AADSTS50076 for s***@*** in tenant {MASKED_SUB}")

    def test_excerpt_truncates_and_falls_back(self):
        text = preflight.excerpt(CmdResult(1, "", "x" * 500))
        self.assertLessEqual(len(text), 200)
        self.assertTrue(text.endswith("..."))
        self.assertEqual(preflight.excerpt(CmdResult(1, "only stdout", "")), "only stdout")
        self.assertEqual(preflight.excerpt(CmdResult(3, "", " ")), "exit code 3")

    def test_mask_is_idempotent(self):
        once = preflight.mask(f"{SUB} {USER} {CUSTOM_INDEX}")
        self.assertEqual(preflight.mask(once), once)


class RolesTests(unittest.TestCase):
    RBAC_ADMIN = (0, roles("Contributor", "Role Based Access Control Administrator"), "")

    def roles_result(self, response, environ=None):
        ctx = signed_in(happy({cmd("role_list", OBJECT_ID=OBJ, SUBSCRIPTION_ID=SUB): response}), environ=environ)
        return preflight.check_roles(ctx)

    def test_grades(self):
        cases = [
            (roles("Owner"), GREEN, ""),
            (roles("Contributor", "User Access Administrator"), GREEN, ""),
            (roles("Contributor", "Role Based Access Control Administrator", "User Access Administrator"), GREEN, ""),
            (roles("Contributor", "Role Based Access Control Administrator"), YELLOW, preflight.ROLES_RBAC_ADMIN),
            (roles("Contributor", "Reader"), RED, preflight.ROLES_CONTRIBUTOR_ONLY),
            (roles("Reader"), RED, preflight.ROLES_NONE),
            ("[]", RED, preflight.ROLES_NONE),
        ]
        for output, status, remedy in cases:
            with self.subTest(output=output):
                result = self.roles_result((0, output, ""))
                self.assertEqual((result.status, result.remedy), (status, remedy))

    def test_appgw_schedule_switch(self):
        for value in ("false", "FALSE", " False "):
            with self.subTest(value=value):
                environ = {"ENABLE_APPGW_SCHEDULE": value}
                self.assertEqual(self.roles_result(self.RBAC_ADMIN, environ).status, GREEN)
                result = self.roles_result((0, roles("Contributor"), ""), environ)
                self.assertEqual((result.status, result.remedy), (RED, preflight.ROLES_CONTRIBUTOR_ONLY_NO_SCHEDULE))
        for value in ("true", "TRUE", ""):
            with self.subTest(value=value):
                self.assertEqual(self.roles_result(self.RBAC_ADMIN, {"ENABLE_APPGW_SCHEDULE": value}).status, YELLOW)

    def test_command_failure_is_yellow(self):
        result = self.roles_result((1, "", "ERROR: The client does not have authorization"))
        self.assertEqual(result.status, YELLOW)
        self.assertTrue(result.remedy)

    def test_service_principal_object_id_comes_from_the_app_id(self):
        responses = happy({
            cmd("account_show"): (0, account("servicePrincipal", APP), ""),
            cmd("sp_id", APP_ID=APP): (0, OBJ + "\n", ""),
        })
        ctx = signed_in(responses)
        self.assertEqual(preflight.check_roles(ctx).status, GREEN)
        self.assertIn(fill("sp_id", APP_ID=APP), ctx.runner.calls)
        self.assertNotIn(fill("user_id"), ctx.runner.calls)

    def test_service_principal_without_app_id_is_yellow(self):
        ctx = signed_in(happy({cmd("account_show"): (0, account("servicePrincipal", "systemAssignedIdentity"), "")}))
        result = preflight.check_roles(ctx)
        self.assertEqual(result.status, YELLOW)
        self.assertFalse(any(call[:3] == ["az", "ad", "sp"] for call in ctx.runner.calls))


class ProviderTests(unittest.TestCase):
    def providers_result(self, overrides=None, profile="C", response=None):
        ctx = signed_in(happy({cmd("provider_list"): response or (0, providers(overrides), "")}), profile=profile)
        return preflight.check_providers(ctx)

    def test_all_registered(self):
        self.assertEqual(self.providers_result().summary, "all 12 required resource providers registered")
        self.assertEqual(self.providers_result(profile="F").summary, "all 14 required resource providers registered")

    def test_declared_provider_not_registered_is_yellow(self):
        result = self.providers_result({"Microsoft.Sql": "NotRegistered"})
        self.assertEqual(result.status, YELLOW)
        self.assertIn("Microsoft.Sql (NotRegistered)", result.summary)
        self.assertIn("az provider register --namespace Microsoft.Sql", result.remedy)
        self.assertIn("register/action", result.remedy)

    def test_profile_c_ignores_powerplatform(self):
        self.assertEqual(self.providers_result({preflight.POWERPLATFORM: "NotRegistered"}).status, GREEN)

    def test_profile_c_includes_logic_for_the_app_gateway_schedule(self):
        result = self.providers_result({"Microsoft.Logic": "NotRegistered"})
        self.assertEqual(result.status, YELLOW)
        self.assertIn("Microsoft.Logic (NotRegistered)", result.summary)

    def test_profile_f_adds_fabric(self):
        self.assertEqual(self.providers_result({"Microsoft.Fabric": "NotRegistered"}).status, GREEN)
        result = self.providers_result({"Microsoft.Fabric": "NotRegistered", "Microsoft.Logic": "Registering"}, profile="F")
        self.assertEqual(result.status, YELLOW)
        self.assertIn("Microsoft.Logic (Registering), Microsoft.Fabric (NotRegistered)", result.summary)
        self.assertIn("for each namespace", result.remedy)

    def test_powerplatform_not_registered_is_red_in_profile_f(self):
        for state in ("NotRegistered", None):
            with self.subTest(state=state):
                result = self.providers_result({preflight.POWERPLATFORM: state, "Microsoft.Sql": "NotRegistered"}, profile="F")
                self.assertEqual(result.status, RED)
                self.assertIn("az provider register --namespace Microsoft.PowerPlatform", result.remedy)
                self.assertIn("vnetaccesslinks", result.remedy)
                self.assertIn("Microsoft.Sql (NotRegistered)", result.summary)

    def test_powerplatform_registering_is_yellow(self):
        self.assertEqual(self.providers_result({preflight.POWERPLATFORM: "Registering"}, profile="F").status, YELLOW)

    def test_comparison_is_case_insensitive(self):
        output = json.dumps([{"namespace": namespace.lower(), "state": "registered"} for namespace in preflight.PROVIDERS_C])
        self.assertEqual(self.providers_result(response=(0, output, "")).status, GREEN)

    def test_list_failure_is_yellow(self):
        self.assertEqual(self.providers_result(response=(1, "", "ERROR: boom")).status, YELLOW)


class QuotaTests(unittest.TestCase):
    def quota_result(self, response, azd_env=None):
        extra = {cmd("usage_list", LOCATION="swedencentral"): response}
        if azd_env is not None:
            extra[cmd("azd_env")] = azd_env
        return preflight.check_quota(signed_in(happy(extra)))

    def test_enough_quota(self):
        result = self.quota_result((0, usage(), ""))
        self.assertEqual(result.status, GREEN)
        self.assertIn("gpt-6.2-astra DataZoneStandard 60/50", result.summary)

    def test_too_little_quota_is_red(self):
        result = self.quota_result((0, usage(free={"gpt-6.1-sol": 40}), ""))
        self.assertEqual(result.status, RED)
        self.assertIn("gpt-6.1-sol DataZoneStandard 40/100", result.summary)
        self.assertIn("request more quota for gpt-6.1-sol (DataZoneStandard) in swedencentral", result.remedy)

    def test_missing_model_is_yellow(self):
        result = self.quota_result((0, usage(drop=("text-embedding-3-large",)), ""))
        self.assertEqual(result.status, YELLOW)
        self.assertIn("text-embedding-3-large Standard missing/50", result.summary)
        self.assertIn("not offered or not visible in swedencentral", result.remedy)

    def test_names_are_case_insensitive(self):
        self.assertEqual(self.quota_result((0, usage(lower=True), "")).status, GREEN)

    def test_failure_is_yellow(self):
        self.assertEqual(self.quota_result((1, "", "ERROR: boom")).status, YELLOW)

    def test_azd_environment_in_another_location(self):
        result = self.quota_result((0, usage(), ""), azd_env=(0, azd_values(AZURE_LOCATION="westeurope"), ""))
        self.assertEqual(result.status, YELLOW)
        self.assertIn("--location", result.remedy)
        self.assertNotIn("westeurope", result.summary + result.remedy)

    def test_required_models_match_the_bicep_defaults(self):
        bicep = (HERE.parent / "infra" / "modules" / "ai-foundry.bicep").read_text(encoding="utf-8")
        block = re.search(r"^param\s+(?:deployments|modelDeployments)\s+array\s*=\s*\[(.*?)^\]", bicep, re.S | re.M)
        self.assertIsNotNone(block, "param deployments not found in infra/modules/ai-foundry.bicep")
        found = []
        for item in re.findall(r"\{(.*?)\}", block.group(1), re.S):
            fields = dict(re.findall(r"^\s*(\w+):\s*'?([^'\n]+?)'?\s*$", item, re.M))
            found.append((fields["model"], fields["sku"], int(fields["capacity"])))
        self.assertEqual(sorted(found), sorted(preflight.REQUIRED_MODELS))


class PolicyTests(unittest.TestCase):
    def policy_result(self, items, azd_env=None):
        extra = {cmd("policy_list", SUBSCRIPTION_ID=SUB): (0, json.dumps(items), "")}
        if azd_env is not None:
            extra[cmd("azd_env")] = azd_env
        return preflight.check_policy(signed_in(happy(extra)))

    def test_nsg_hint(self):
        result = self.policy_result([assignment("Subnets should be associated with a Network Security Group")])
        self.assertEqual(result.status, YELLOW)
        self.assertIn("Subnets should be associated with a Network Security Group", result.summary)
        self.assertIn("PE_SUBNET_NSG_ID and FABRIC_GATEWAY_SUBNET_NSG_ID", result.remedy)
        self.assertIn("(now: PE_SUBNET_NSG_ID not set, FABRIC_GATEWAY_SUBNET_NSG_ID not set)", result.remedy)

    def test_nsg_hint_says_set_without_the_value(self):
        nsg_id = f"/subscriptions/{SUB}/resourceGroups/rg-network/providers/Microsoft.Network/networkSecurityGroups/nsg-pe"
        result = self.policy_result([assignment("Deploy NSG to subnets")], azd_env=(0, azd_values(PE_SUBNET_NSG_ID=nsg_id), ""))
        self.assertIn("PE_SUBNET_NSG_ID set, FABRIC_GATEWAY_SUBNET_NSG_ID not set", result.remedy)
        self.assertNotIn("nsg-pe", result.remedy)

    def test_allowed_locations_without_the_location_is_red(self):
        parameters = {"listOfAllowedLocations": {"value": ["westeurope", "North Europe"]}}
        result = self.policy_result([assignment("Allowed locations", parameters)])
        self.assertEqual(result.status, RED)
        self.assertIn("swedencentral is not an allowed location", result.remedy)

    def test_allowed_locations_with_the_location_or_not_enforced_is_yellow(self):
        cases = [
            assignment("Allowed locations", {"listOfAllowedLocations": {"value": ["swedencentral"]}}),
            assignment("EU only", {"listOfAllowedLocations": {"value": ["westeurope"]}}, enforcement="DoNotEnforce"),
        ]
        for item in cases:
            with self.subTest(item=item["displayName"]):
                result = self.policy_result([item])
                self.assertEqual(result.status, YELLOW)
                self.assertIn("check that swedencentral is allowed", result.remedy)

    def test_required_tags_is_yellow(self):
        result = self.policy_result([assignment("Require a tag and its value on resource groups")])
        self.assertEqual(result.status, YELLOW)
        self.assertEqual(result.remedy, preflight.TAG_REMEDY)

    def test_no_match_is_green(self):
        self.assertEqual(self.policy_result([assignment("Audit virtual machines without disaster recovery")]).status, GREEN)
        self.assertEqual(self.policy_result([]).status, GREEN)

    def test_failure_is_yellow(self):
        result = preflight.check_policy(signed_in(happy({cmd("policy_list", SUBSCRIPTION_ID=SUB): (1, "", "ERROR: boom")})))
        self.assertEqual(result.status, YELLOW)


class EntraTests(unittest.TestCase):
    NOT_ALLOWED = {cmd("graph_auth_policy"): DENIED_POLICY}

    def entra_result(self, extra=None, environ=None, windows=True):
        return preflight.check_entra(signed_in(happy(extra), environ=environ, windows=windows))

    def test_users_may_register_apps(self):
        self.assertEqual(self.entra_result().status, GREEN)

    def test_directory_role(self):
        roles_output = json.dumps({"value": [{"displayName": "Application Developer"}]})
        result = self.entra_result({**self.NOT_ALLOWED, cmd("graph_roles"): (0, roles_output, "")})
        self.assertEqual(result.status, GREEN)
        self.assertIn("Application Developer", result.summary)

    def test_no_rights(self):
        result = self.entra_result(self.NOT_ALLOWED)
        self.assertEqual((result.status, result.remedy), (RED, preflight.ENTRA_DENIED))

    def test_no_rights_with_entra_skip_in_the_azd_environment(self):
        result = self.entra_result({**self.NOT_ALLOWED, cmd("azd_env"): (0, azd_values(ENTRA_SKIP="true"), "")})
        self.assertEqual((result.status, result.remedy), (YELLOW, preflight.ENTRA_SKIP_NOTE))

    def test_no_rights_with_entra_skip_in_the_process_environment(self):
        result = self.entra_result({**self.NOT_ALLOWED, cmd("azd_env"): NO_AZD_ENV}, environ={"ENTRA_SKIP": "true"})
        self.assertEqual(result.status, YELLOW)

    def test_entra_skip_capitalised_counts_only_for_the_powershell_hook(self):
        extra = {**self.NOT_ALLOWED, cmd("azd_env"): (0, azd_values(ENTRA_SKIP="True"), "")}
        self.assertEqual(self.entra_result(extra, windows=True).status, YELLOW)
        self.assertEqual(self.entra_result(extra, windows=False).status, RED)

    def test_rights_and_entra_skip(self):
        result = self.entra_result({cmd("azd_env"): (0, azd_values(ENTRA_SKIP="true"), "")})
        self.assertEqual(result.status, GREEN)
        self.assertIn("demo sign-in", result.summary)

    def test_service_principal(self):
        ctx = signed_in(happy({cmd("account_show"): (0, account("servicePrincipal", APP), "")}))
        result = preflight.check_entra(ctx)
        self.assertEqual((result.status, result.remedy), (YELLOW, preflight.ENTRA_SP))
        self.assertNotIn(fill("graph_auth_policy"), ctx.runner.calls)

    def test_graph_failure_is_yellow(self):
        failure = (1, "", "ERROR: Forbidden")
        result = self.entra_result({cmd("graph_auth_policy"): failure, cmd("graph_roles"): failure})
        self.assertEqual(result.status, YELLOW)


class AzdEnvironmentTests(unittest.TestCase):
    def test_alert_email(self):
        cases = [
            ((0, azd_values(), ""), GREEN, ""),
            ((0, azd_values(ALERT_EMAIL=""), ""), YELLOW, preflight.ALERT_REMEDY),
            (NO_AZD_ENV, YELLOW, preflight.AZD_ENV_REMEDY),
        ]
        for response, status, remedy in cases:
            with self.subTest(response=response):
                result = preflight.check_alert_email(context(happy({cmd("azd_env"): response})))
                self.assertEqual((result.status, result.remedy), (status, remedy))
                self.assertNotIn(USER, result.summary)

    def test_fabric_subnet(self):
        cases = [
            ((0, azd_values(), ""), GREEN),
            ((0, azd_values(FABRIC_GATEWAY_SUBNET_PREFIX=""), ""), RED),
            (NO_AZD_ENV, YELLOW),
        ]
        for response, status in cases:
            with self.subTest(response=response):
                result = preflight.check_fabric_subnet(context(happy({cmd("azd_env"): response}), profile="F"))
                self.assertEqual(result.status, status)
                self.assertNotIn(SUBNET, result.summary + result.remedy)
                if status == RED:
                    self.assertEqual(result.remedy, preflight.FABRIC_SUBNET_REMEDY)

    def test_azd_value_wins_over_the_process_environment(self):
        ctx = context(happy({cmd("azd_env"): (0, azd_values(ALERT_EMAIL=""), "")}), environ={"ALERT_EMAIL": USER})
        self.assertEqual(preflight.check_alert_email(ctx).status, YELLOW)
        ctx = context(happy({cmd("azd_env"): (0, azd_values(ALERT_EMAIL=None), "")}), environ={"ALERT_EMAIL": USER})
        self.assertEqual(preflight.check_alert_email(ctx).status, GREEN)

    def test_azd_environment_is_read_once(self):
        ctx = signed_in(happy({cmd("policy_list", SUBSCRIPTION_ID=SUB): (0, json.dumps([assignment("Deploy NSG")]), "")}))
        for check in (preflight.check_quota, preflight.check_policy, preflight.check_alert_email, preflight.check_fabric_subnet):
            check(ctx)
        self.assertEqual(ctx.runner.count("azd_env"), 1)

class LoginTests(IsolatedTestCase):
    AZURE_IDS = ("roles", "providers", "quota", "policy", "entra")

    def test_not_signed_in(self):
        responses = happy({cmd("account_show"): (1, "", "ERROR: Please run 'az login' to setup account.")})
        code, text, runner = self.run_main(["--profile", "F"], responses)
        results = self.report(text, "F")
        self.assertEqual(code, 1)
        self.assertEqual((results["az-login"]["status"], results["az-login"]["fix"]), (RED, preflight.LOGIN_REMEDY))
        for check_id in self.AZURE_IDS:
            self.assertEqual(
                results[check_id], {"status": YELLOW, "summary": "skipped: needs az login", "fix": preflight.LOGIN_REMEDY}
            )
        self.assertNotIn("unexpectedly", text)
        local = {
            cmd(key) for key in (
                "azd_version", "az_version", "pwsh_version", "jq_version", "openssl_version", "git_version",
                "sqlcmd_version", "account_show", "azd_login", "azd_env",
            )
        }
        self.assertLessEqual({" ".join(call) for call in runner.calls}, local)

    def test_az_missing(self):
        code, text, _ = self.run_main(["--profile", "F"], responses={})
        results = self.report(text, "F")
        self.assertEqual(code, 1)
        self.assertEqual(results["az-login"]["summary"], "Azure CLI not found")
        for check_id in self.AZURE_IDS:
            self.assertEqual(results[check_id]["summary"], "skipped: needs az login")
        self.assertEqual(results["alert-email"]["fix"], preflight.AZD_ENV_REMEDY)
        self.assertEqual(results["fabric-subnet"]["status"], YELLOW)
        self.assertNotIn("unexpectedly", text)

    def test_azd_check_status_exits_0_when_not_signed_in(self):
        responses = happy({cmd("azd_login"): (0, "Not logged in, run `azd auth login` to login to Azure\n", "")})
        code, text, _ = self.run_main([], responses)
        results = self.report(text)
        self.assertEqual(code, 1)
        self.assertEqual((results["azd-login"]["status"], results["azd-login"]["fix"]), (RED, preflight.AZD_LOGIN_REMEDY))

    def test_other_subscription(self):
        responses = happy({
            cmd("role_list", OBJECT_ID=OBJ, SUBSCRIPTION_ID=OTHER_SUB): (0, roles("Owner"), ""),
            cmd("policy_list", SUBSCRIPTION_ID=OTHER_SUB): (0, "[]", ""),
        })
        code, text, runner = self.run_main(["--subscription", OTHER_SUB], responses)
        results = self.report(text)
        self.assertEqual(code, 0)
        self.assertEqual(results["az-login"]["status"], YELLOW)
        self.assertEqual(results["az-login"]["fix"], "az account set --subscription <SUBSCRIPTION_ID>")
        self.assertEqual((results["roles"]["status"], results["policy"]["status"]), (GREEN, GREEN))
        for check_id in ("providers", "quota"):
            self.assertEqual(results[check_id]["summary"], "skipped: az uses another subscription than --subscription")
        self.assertIn(fill("role_list", OBJECT_ID=OBJ, SUBSCRIPTION_ID=OTHER_SUB), runner.calls)
        self.assertEqual(runner.count("provider_list"), 0)
        self.assertNotIn(OTHER_SUB, text)

    def test_service_principal(self):
        responses = happy({
            cmd("account_show"): (0, account("servicePrincipal", APP), ""),
            cmd("sp_id", APP_ID=APP): (0, OBJ + "\n", ""),
        })
        code, text, _ = self.run_main([], responses)
        results = self.report(text)
        self.assertEqual(code, 0)
        self.assertIn("principal type servicePrincipal", results["az-login"]["summary"])
        self.assertEqual(results["roles"]["status"], GREEN)
        self.assertEqual((results["entra"]["status"], results["entra"]["fix"]), (YELLOW, preflight.ENTRA_SP))
        self.assertNotIn(APP, text)


class MainTests(IsolatedTestCase):
    def test_ready_environment(self):
        for profile in ("L", "C", "F"):
            with self.subTest(profile=profile):
                code, text, runner = self.run_main(["--profile", profile])
                results = self.report(text, profile)
                self.assertEqual(code, 0)
                self.assertEqual(list(results), expected_ids(profile))
                not_green = [check_id for check_id, result in results.items() if result["status"] != GREEN]
                self.assertEqual(not_green, ["fabric-tenant"] if profile == "F" else [])
                self.assertEqual(runner.violations, [])
                for raw in (SUB, TENANT, OBJ, USER, SUB_NAME, SUBNET):
                    self.assertNotIn(raw, text)
                self.assertIsNone(GUID_IN_TEXT.search(text))
                if profile == "L":
                    called = {" ".join(call) for call in runner.calls}
                    self.assertEqual(called, {cmd("git_version"), cmd("docker_version"), cmd("compose_version")})
                else:
                    self.assertIn(MASKED_SUB, results["az-login"]["summary"])
                    self.assertEqual(runner.count("azd_env"), 1)

    def test_red_result_exits_1(self):
        responses = happy({cmd("role_list", OBJECT_ID=OBJ, SUBSCRIPTION_ID=SUB): (0, roles("Contributor"), "")})
        code, text, _ = self.run_main([], responses)
        results = self.report(text)
        self.assertEqual(code, 1)
        self.assertEqual((results["roles"]["status"], results["roles"]["fix"]), (RED, preflight.ROLES_CONTRIBUTOR_ONLY))

    def test_enable_appgw_schedule_azd_environment_first(self):
        cases = {
            "azd env false, process unset": (azd_values(ENABLE_APPGW_SCHEDULE="false"), None, GREEN),
            "azd env FALSE, process unset": (azd_values(ENABLE_APPGW_SCHEDULE=" FALSE "), None, GREEN),
            "azd env true wins over process false": (azd_values(ENABLE_APPGW_SCHEDULE="true"), "false", YELLOW),
            "azd env without the key, process false": (azd_values(), "false", GREEN),
            "azd env get-values fails, process false": (None, "false", GREEN),
        }
        for name, (azd_output, process, status) in cases.items():
            with self.subTest(name):
                azd = NO_AZD_ENV if azd_output is None else (0, azd_output, "")
                responses = happy({
                    cmd("role_list", OBJECT_ID=OBJ, SUBSCRIPTION_ID=SUB): RolesTests.RBAC_ADMIN, cmd("azd_env"): azd,
                })
                os.environ.pop("ENABLE_APPGW_SCHEDULE", None)
                if process is not None:
                    os.environ["ENABLE_APPGW_SCHEDULE"] = process
                code, text, runner = self.run_main([], responses)
                results = self.report(text)
                self.assertEqual((code, results["roles"]["status"]), (0, status))
                if status == YELLOW:
                    self.assertEqual(results["roles"]["fix"], preflight.ROLES_RBAC_ADMIN)
                    self.assertIn("azd env set ENABLE_APPGW_SCHEDULE false", results["roles"]["fix"])
                not_green = [check_id for check_id, result in results.items() if result["status"] != GREEN]
                expected = ["roles"] if status == YELLOW else []
                self.assertEqual(not_green, expected + (["alert-email"] if azd_output is None else []))
                self.assertEqual(runner.count("azd_env"), 1)

    def test_json(self):
        stderr = f"ERROR: principal {OBJ} has no access to subscription {SUB} ({USER})"
        responses = happy({cmd("role_list", OBJECT_ID=OBJ, SUBSCRIPTION_ID=SUB): (1, "", stderr)})
        code, text, _ = self.run_main(["--profile", "F", "--json"], responses)
        document = json.loads(text)
        self.assertEqual(code, 0)
        self.assertEqual((document["profile"], document["location"]), ("F", "swedencentral"))
        self.assertEqual([result["id"] for result in document["results"]], expected_ids("F"))
        self.assertEqual(document["counts"], {GREEN: len(document["results"]) - 2, YELLOW: 2, RED: 0})
        for result in document["results"]:
            self.assertEqual(set(result), {"id", "status", "summary", "remedy"})
            if result["status"] != GREEN:
                self.assertTrue(result["remedy"])
        roles_result = next(result for result in document["results"] if result["id"] == "roles")
        self.assertEqual(roles_result["status"], YELLOW)
        self.assertIn("xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxeeee", roles_result["summary"])
        self.assertIsNone(GUID_IN_TEXT.search(text))
        self.assertNotIn(USER, text)

    def test_unexpected_exception_is_yellow_and_masked(self):
        def broken(argv):
            raise RuntimeError(f"boom for {SUB}")

        stream = FakeStream()
        code = preflight.main([], runner=broken, http_probe=FakeHttp(), port_probe=lambda port: False, stdout=stream)
        results = self.report(stream.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(results["azd"]["summary"], f"check failed unexpectedly: RuntimeError: boom for {MASKED_SUB}")
        self.assertEqual(results["roles"]["summary"], "skipped: needs az login")

    def test_interrupt_exits_130(self):
        def interrupted(argv):
            raise KeyboardInterrupt

        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = preflight.main(
                ["--profile", "L"], runner=interrupted, http_probe=FakeHttp(), port_probe=lambda port: False, stdout=FakeStream()
            )
        self.assertEqual(code, 130)
        self.assertIn("preflight interrupted", stderr.getvalue())


class DryRunTests(IsolatedTestCase):
    def dry_run(self, args):
        runner, http, ports, stream = Guard(), Guard(), Guard(), FakeStream()
        with mock.patch.object(preflight, "read_dotenv", Guard()):
            code = preflight.main(args, runner=runner, http_probe=http, port_probe=ports, stdout=stream)
        self.assertEqual((runner.calls, http.calls, ports.calls), ([], [], []))
        return code, stream.getvalue()

    def test_lists_every_check_and_runs_nothing(self):
        check_line = re.compile(r"^([a-z-]+): ")
        for profile in ("L", "C", "F"):
            with self.subTest(profile=profile):
                code, text = self.dry_run(["--profile", profile, "--dry-run", "--location", "westeurope"])
                lines = text.splitlines()
                self.assertEqual(code, 0)
                self.assertEqual(lines[0], f"Cohors preflight (dry run): profile {profile}, location westeurope")
                self.assertEqual(lines[-1], "Dry run: nothing was executed.")
                self.assertEqual([match.group(1) for match in map(check_line.match, lines) if match], expected_ids(profile))
                self.assertNotIn("<LOCATION>", text)

    def test_azure_commands_with_placeholders(self):
        _, text = self.dry_run(["--profile", "F", "--dry-run", "--location", "westeurope"])
        lines = text.splitlines()
        for expected in (
            "run: az account show -o json",
            "run: azd auth login --check-status",
            "run: az ad sp show --id <APP_ID> --query id -o tsv (service principal)",
            "run: az role assignment list --assignee <OBJECT_ID> --scope /subscriptions/<SUBSCRIPTION_ID> "
            "--include-inherited --include-groups -o json",
            "run: az provider list --query '[].{namespace:namespace,state:registrationState}' -o json",
            "run: az cognitiveservices usage list -l westeurope -o json",
            "run: az policy assignment list --scope /subscriptions/<SUBSCRIPTION_ID> --disable-scope-strict-match -o json",
            "run: az rest --method GET --url https://graph.microsoft.com/v1.0/policies/authorizationPolicy -o json",
            "run: azd env get-values",
            "read: ENABLE_APPGW_SCHEDULE from the azd environment, then the process environment (default true)",
        ):
            self.assertIn("    " + expected, lines)

    def test_local_probes(self):
        _, text = self.dry_run(["--profile", "L", "--dry-run"])
        lines = text.splitlines()
        for expected in (
            "run: docker version --format '{{.Server.Version}}'",
            "run: docker compose version --short",
            "connect: TCP 127.0.0.1:1433 (timeout 0.5 s)",
            "GET https://mcr.microsoft.com/v2/ (timeout 5 s)",
        ):
            self.assertIn("    " + expected, lines)

    def test_default_runner_and_probes_are_never_used(self):
        targets = {
            "subprocess.run": (preflight.subprocess, "run"),
            "shutil.which": (preflight.shutil, "which"),
            "urlopen": (preflight.urllib.request, "urlopen"),
            "create_connection": (preflight.socket, "create_connection"),
            "read_dotenv": (preflight, "read_dotenv"),
        }
        with contextlib.ExitStack() as stack:
            mocks = {
                name: stack.enter_context(mock.patch.object(owner, attribute, side_effect=AssertionError(name)))
                for name, (owner, attribute) in targets.items()
            }
            for profile in ("L", "C", "F"):
                self.assertEqual(preflight.main(["--profile", profile, "--dry-run"], stdout=FakeStream()), 0)
        for name, patched in mocks.items():
            self.assertFalse(patched.called, name)

    def test_json_plan(self):
        code, text = self.dry_run(["--profile", "F", "--dry-run", "--json"])
        document = json.loads(text)
        self.assertEqual(code, 0)
        self.assertTrue(document["dry_run"])
        self.assertEqual([check["id"] for check in document["checks"]], expected_ids("F"))
        probes = [probe for check in document["checks"] for probe in check["probes"]]
        self.assertIn("run: az cognitiveservices usage list -l swedencentral -o json", probes)


class ColourTests(IsolatedTestCase):
    def test_colour_only_on_a_terminal_without_no_color(self):
        cases = [(True, None, True), (True, "1", False), (True, "", True), (False, None, False)]
        for tty, no_color, coloured in cases:
            with self.subTest(tty=tty, no_color=no_color):
                if no_color is None:
                    os.environ.pop("NO_COLOR", None)
                else:
                    os.environ["NO_COLOR"] = no_color
                code, text, _ = self.run_main(["--profile", "L"], stream=FakeStream(tty))
                self.assertEqual(code, 0)
                self.assertEqual("\033[" in text, coloured)
                if coloured:
                    self.assertIn("\033[32m[GREEN ]\033[0m python  Python", text)

    def test_json_is_never_coloured(self):
        code, text, _ = self.run_main(["--profile", "L", "--json"], stream=FakeStream(True))
        self.assertEqual(code, 0)
        self.assertNotIn("\033[", text)
        json.loads(text)


class UsageTests(IsolatedTestCase):
    def main_with_stderr(self, args):
        stderr, stream = io.StringIO(), FakeStream()
        with contextlib.redirect_stderr(stderr):
            code = preflight.main(args, runner=Guard(), http_probe=Guard(), port_probe=Guard(), stdout=stream)
        return code, stderr.getvalue(), stream.getvalue()

    def test_usage_errors_exit_2(self):
        cases = [
            ["--profile", "X"],
            ["--location", "West Europe"],
            ["--location", "westeurope&calc"],
            ["--subscription", "not-a-guid"],
            ["--subscription", SUB + "0"],
            ["--unknown"],
        ]
        for args in cases:
            with self.subTest(args=args):
                code, stderr, _ = self.main_with_stderr(args)
                self.assertEqual(code, 2)
                self.assertIn("usage: python scripts/preflight.py", stderr)

    def test_invalid_subscription_is_not_echoed(self):
        code, stderr, _ = self.main_with_stderr(["--subscription", USER])
        self.assertEqual(code, 2)
        self.assertNotIn(USER, stderr)

    def test_help_exits_0(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = preflight.main(["--help"], runner=Guard(), http_probe=Guard(), port_probe=Guard(), stdout=FakeStream())
        self.assertEqual(code, 0)
        for text in ("--profile {L,C,F}", "--location LOCATION", "--subscription SUBSCRIPTION_ID", "--dry-run", "--json", "Exit codes"):
            self.assertIn(text, stdout.getvalue())

    def test_location_from_flag_environment_or_default(self):
        cases = [
            ("westeurope", [], 0, "westeurope"),
            ("westeurope", ["--location", "northeurope"], 0, "northeurope"),
            ("West Europe", ["--location", "northeurope"], 0, "northeurope"),
            ("", [], 0, "swedencentral"),
            ("West Europe", [], 2, None),
        ]
        for environment, args, expected_code, location in cases:
            with self.subTest(environment=environment, args=args):
                os.environ["AZURE_LOCATION"] = environment
                code, _, text = self.main_with_stderr(["--dry-run"] + args)
                self.assertEqual(code, expected_code)
                if location:
                    self.assertEqual(text.splitlines()[0], f"Cohors preflight (dry run): profile C, location {location}")


class EnvParsingTests(unittest.TestCase):
    def test_parse_env_text(self):
        text = "\n".join([
            "# comment",
            "",
            f'PIP_INDEX_URL="{CUSTOM_INDEX}"',
            "NPM_CONFIG_REGISTRY='https://192.0.2.10/npm/'",
            f"export ALERT_EMAIL={USER}",
            "EMPTY=",
            "SPACED = value with spaces # comment",
            'HASH="value # not a comment"',
            "NO_SEPARATOR",
            "=no key",
        ])
        self.assertEqual(preflight.parse_env_text(text), {
            "PIP_INDEX_URL": CUSTOM_INDEX,
            "NPM_CONFIG_REGISTRY": "https://192.0.2.10/npm/",
            "ALERT_EMAIL": USER,
            "EMPTY": "",
            "SPACED": "value with spaces",
            "HASH": "value # not a comment",
        })

    def test_azd_env_get_values_output(self):
        values = preflight.parse_env_text(azd_values(ENTRA_SKIP="true"))
        self.assertEqual((values["FABRIC_GATEWAY_SUBNET_PREFIX"], values["ENTRA_SKIP"]), (SUBNET, "true"))

    def test_read_dotenv(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            path.write_bytes(f"\ufeffPIP_INDEX_URL={CUSTOM_INDEX}\r\nNO_COLOR=1\r\n".encode("utf-8"))
            self.assertEqual(preflight.read_dotenv(path), {"PIP_INDEX_URL": CUSTOM_INDEX, "NO_COLOR": "1"})
        self.assertEqual(preflight.read_dotenv(MISSING_DOTENV), {})


class HttpProbeTests(unittest.TestCase):
    URL = "https://pypi.org/simple/pip/"

    def probe(self, url=URL, **kwargs):
        with mock.patch.object(preflight.urllib.request, "urlopen", **kwargs) as urlopen:
            return preflight.http_get(url), urlopen

    @staticmethod
    def response(status):
        response = mock.MagicMock()
        response.__enter__.return_value.status = status
        return response

    def test_http_error_counts_as_reachable(self):
        for code in (401, 403, 404):
            with self.subTest(code=code):
                error = urllib.error.HTTPError(self.URL, code, "denied", {}, None)
                self.assertEqual(self.probe(side_effect=error)[0], (True, f"HTTP {code}"))

    def test_network_errors_count_as_unreachable(self):
        cases = [
            (urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed")), "name not resolved"),
            (urllib.error.URLError(ConnectionRefusedError(10061, "refused")), "connection refused"),
            (urllib.error.URLError(TimeoutError()), "timed out"),
            (urllib.error.URLError(ssl.SSLError(1, "handshake failed")), "TLS error"),
            (urllib.error.URLError("proxy says no"), "unreachable"),
            (TimeoutError(), "timed out"),
            (ConnectionResetError(), "connection failed"),
        ]
        for error, detail in cases:
            with self.subTest(error=repr(error)):
                self.assertEqual(self.probe(side_effect=error)[0], (False, detail))

    def test_success(self):
        result, urlopen = self.probe(return_value=self.response(200))
        self.assertEqual(result, (True, "HTTP 200"))
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 5)

    def test_only_http_urls_are_opened(self):
        result, urlopen = self.probe("file:///nothing", side_effect=AssertionError("opened"))
        self.assertEqual(result, (False, "not an http(s) URL"))
        self.assertFalse(urlopen.called)

    def test_credentials_are_not_sent(self):
        _, urlopen = self.probe("https://token:secret@localhost/simple/", return_value=self.response(401))
        self.assertEqual(urlopen.call_args.args[0].full_url, "https://localhost/simple/")


class PortProbeTests(unittest.TestCase):
    def test_port_in_use(self):
        with mock.patch.object(preflight.socket, "create_connection") as connect:
            self.assertTrue(preflight.port_in_use(5173))
        connect.assert_called_once_with(("127.0.0.1", 5173), timeout=0.5)
        for error in (ConnectionRefusedError(), TimeoutError(), OSError()):
            with self.subTest(error=repr(error)), mock.patch.object(preflight.socket, "create_connection", side_effect=error):
                self.assertFalse(preflight.port_in_use(1433))


class RunCommandTests(unittest.TestCase):
    EXECUTABLE = "C:\\tools\\az.cmd"

    def patch_process(self, which=EXECUTABLE, **run_kwargs):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        which_mock = stack.enter_context(mock.patch.object(preflight.shutil, "which", return_value=which))
        run_mock = stack.enter_context(mock.patch.object(preflight.subprocess, "run", **run_kwargs))
        return which_mock, run_mock

    def test_refuses_commands_outside_the_allow_list(self):
        which_mock, run_mock = self.patch_process()
        for argv in (
            ["az", "provider", "register", "--namespace", "Microsoft.Sql"],
            ["azd", "env", "set", "ENTRA_SKIP", "true"],
            ["docker", "run", "hello-world"],
            fill("usage_list", LOCATION="westeurope&calc"),
        ):
            with self.subTest(argv=argv):
                self.assertEqual(preflight.run_command(argv).returncode, 126)
        self.assertFalse(which_mock.called or run_mock.called)

    def test_missing_tool(self):
        _, run_mock = self.patch_process(which=None)
        self.assertEqual(preflight.run_command(fill("azd_version")), CmdResult(127, "", "not found"))
        self.assertFalse(run_mock.called)

    def test_timeout_and_start_failure(self):
        _, run_mock = self.patch_process(side_effect=subprocess.TimeoutExpired(["az"], 120))
        self.assertEqual(preflight.run_command(fill("az_version")).returncode, 124)
        run_mock.side_effect = PermissionError(13, "Access is denied")
        self.assertEqual(preflight.run_command(fill("az_version")).returncode, 127)

    def test_runs_the_resolved_executable(self):
        completed = subprocess.CompletedProcess([], 0, stdout='{"azure-cli": "2.67.0"}', stderr=None)
        which_mock, run_mock = self.patch_process(return_value=completed)
        self.assertEqual(preflight.run_command(fill("az_version")), CmdResult(0, '{"azure-cli": "2.67.0"}', ""))
        which_mock.assert_called_once_with("az")
        args, kwargs = run_mock.call_args
        self.assertEqual(args[0], [self.EXECUTABLE, "version", "-o", "json"])
        expected = {"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace", "timeout": 120}
        self.assertEqual({key: kwargs[key] for key in expected}, expected)
        self.assertNotIn("shell", kwargs)


class AllowListTests(unittest.TestCase):
    VALUES = {"SUBSCRIPTION_ID": SUB, "OBJECT_ID": OBJ, "APP_ID": APP, "LOCATION": "swedencentral"}

    def test_every_filled_command_is_allowed_and_safe_for_cmd_exe(self):
        for key in preflight.COMMANDS:
            with self.subTest(key=key):
                argv = fill(key, **self.VALUES)
                self.assertTrue(preflight.is_allowed(argv))
                self.assertFalse(any(re.search(r"[&|^%<>\"']", arg) for arg in argv))

    def test_rejects_unfilled_or_invalid_values(self):
        cases = [
            fill("sp_id"),
            fill("usage_list", LOCATION="West Europe"),
            fill("role_list", OBJECT_ID="not-a-guid", SUBSCRIPTION_ID=SUB),
            fill("policy_list", SUBSCRIPTION_ID=SUB + "&calc"),
            fill("azd_version") + ["--extra"],
            ["az", "provider", "register", "--namespace", "Microsoft.Sql"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                self.assertFalse(preflight.is_allowed(argv))


class RegistryTests(IsolatedTestCase):
    DEFAULT_URLS = [
        "https://pypi.org/simple/pip/",
        "https://files.pythonhosted.org/",
        "https://registry.npmjs.org/",
        "https://mcr.microsoft.com/v2/",
        "https://registry-1.docker.io/v2/",
    ]

    def test_defaults(self):
        http = FakeHttp()
        result = preflight.check_registries(context(profile="L", http=http))
        self.assertEqual(result.status, GREEN)
        self.assertEqual(http.urls, self.DEFAULT_URLS)

    def test_unreachable_registry_is_yellow(self):
        http = FakeHttp(unreachable={"https://registry-1.docker.io/v2/"})
        result = preflight.check_registries(context(profile="L", http=http))
        self.assertEqual(result.status, YELLOW)
        self.assertEqual(result.summary, "blocked or offline: Docker Hub (name not resolved)")
        self.assertIn("PIP_INDEX_URL and NPM_CONFIG_REGISTRY", result.remedy)

    def test_custom_index_is_never_printed(self):
        os.environ["PIP_INDEX_URL"] = CUSTOM_INDEX
        http = FakeHttp(unreachable={CUSTOM_INDEX}, detail="proxy 192.0.2.10 refused the tunnel")
        code, text, _ = self.run_main(["--profile", "L"], http=http)
        self.assertEqual(code, 0)
        self.assertIn("PyPI custom index (unreachable)", text)
        self.assertNotIn("192.0.2.10", text)
        self.assertEqual(http.urls[0], CUSTOM_INDEX)
        self.assertNotIn("https://pypi.org/simple/pip/", http.urls)

    def test_safe_detail_of_a_custom_index_is_kept(self):
        http = FakeHttp(unreachable={CUSTOM_INDEX}, detail="timed out")
        result = preflight.check_registries(context(profile="L", http=http, environ={"PIP_INDEX_URL": CUSTOM_INDEX}))
        self.assertIn("PyPI custom index (timed out)", result.summary)

    def test_dotenv_and_process_environment(self):
        npm = "https://192.0.2.20/npm/"
        with tempfile.TemporaryDirectory() as folder:
            dotenv = Path(folder) / ".env"
            dotenv.write_text(f'PIP_INDEX_URL={CUSTOM_INDEX}\nNPM_CONFIG_REGISTRY="{npm}"\n', encoding="utf-8")
            for environ, expected in (({}, npm), ({"NPM_CONFIG_REGISTRY": "https://192.0.2.30/npm/"}, "https://192.0.2.30/npm/")):
                with self.subTest(environ=environ):
                    http = FakeHttp()
                    ctx = context(profile="L", http=http, environ=environ)
                    ctx.dotenv_path = dotenv
                    preflight.check_registries(ctx)
                    self.assertEqual(http.urls[:2], [CUSTOM_INDEX, expected])

    def test_default_probe_with_status_codes(self):
        def fake_urlopen(request, timeout):
            if "pypi.org" in request.full_url:
                raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, None)
            if "registry.npmjs.org" in request.full_url:
                raise urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed"))
            return HttpProbeTests.response(200)

        with mock.patch.object(preflight.urllib.request, "urlopen", side_effect=fake_urlopen):
            result = preflight.check_registries(context(profile="L", http=preflight.http_get))
        self.assertEqual(result.status, YELLOW)
        self.assertEqual(result.summary, "blocked or offline: npm (name not resolved)")

    def test_probe_exception_is_unreachable(self):
        def broken(url, timeout=5):
            raise RuntimeError(f"bug near {CUSTOM_INDEX}")

        result = preflight.check_registries(context(profile="L", http=broken, environ={"PIP_INDEX_URL": CUSTOM_INDEX}))
        self.assertEqual(result.status, YELLOW)
        self.assertIn("PyPI custom index (unreachable)", result.summary)
        self.assertNotIn("192.0.2.10", result.summary)


class LocalCheckTests(unittest.TestCase):
    def test_arch(self):
        cases = [("AMD64", GREEN), ("x86_64", GREEN), ("arm64", RED), ("ARM64", RED), ("aarch64", RED), ("ppc64le", YELLOW)]
        for machine, status in cases:
            with self.subTest(machine=machine):
                result = preflight.check_arch(context(profile="L", machine=machine))
                self.assertEqual(result.status, status)
                if status != GREEN:
                    self.assertIn("x86-64 only", result.remedy)

    def test_docker(self):
        cases = [
            ((127, "", "not found"), RED, "install Docker Desktop or Docker Engine"),
            ((1, "", "error during connect: the docker daemon is not running"), RED, "start Docker Desktop or the Docker daemon"),
            ((0, "27.3.1\n", ""), GREEN, ""),
        ]
        for response, status, remedy in cases:
            with self.subTest(response=response):
                result = preflight.check_docker(context(happy({cmd("docker_version"): response}), profile="L"))
                self.assertEqual((result.status, result.remedy), (status, remedy))

    def test_python(self):
        result = preflight.check_python(context(profile="L", python=(3, 9, 18)))
        self.assertEqual(result.status, RED)
        self.assertIn("samples/inject.py", result.summary)
        self.assertIn("postprovision hook", preflight.check_python(context(python=(3, 9, 18))).summary)
        self.assertEqual(preflight.check_python(context(python=(3, 10, 0))).status, GREEN)

    def test_git_missing(self):
        self.assertEqual(preflight.check_git(context(happy({cmd("git_version"): None}))).status, RED)

    def test_ports(self):
        result = preflight.check_ports(context(profile="L", ports=lambda port: port in (8000, 1433)))
        self.assertEqual(result.status, YELLOW)
        self.assertIn("in use: 8000, 1433", result.summary)
        self.assertIn("port override", result.remedy)
        self.assertEqual(preflight.check_ports(context(profile="L")).status, GREEN)


if __name__ == "__main__":
    unittest.main()
