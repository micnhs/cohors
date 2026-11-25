#!/usr/bin/env python3
"""Read-only preflight for deploying Cohors with Docker Compose (Profile L) or azd (Profiles C and F).

Checks tools, sign-ins, Azure role assignments, resource providers, model quota, policy hints,
Entra ID rights and azd environment settings. Prints GREEN, YELLOW or RED per check and a fix
for every YELLOW and RED result.

Run it before `azd up` so that the PMS platform, including the deadline watch that tracks the reporting deadlines of MDR Article 87, is not left half-provisioned.

The script is read-only: it creates, changes, registers or deletes nothing in Azure, Entra ID,
azd environments, Docker or the file system, and only reads .env in the repository root if present.
--dry-run lists the exact commands and probes of every check and runs none of them.

Profiles:
    L  local stack with Docker Compose, no Azure checks
    C  Azure core via azd up (default)
    F  Profile C plus the Fabric extension

Examples:
    python scripts/preflight.py --profile L
    python scripts/preflight.py --profile C --location swedencentral
    python scripts/preflight.py --profile F --subscription <SUBSCRIPTION_ID>
    python scripts/preflight.py --profile C --json
    python scripts/preflight.py --profile F --dry-run

Exit codes: 0 no RED result, 1 at least one RED result, 2 usage error, 130 interrupted.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import socket
import ssl
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

GREEN, YELLOW, RED = "GREEN", "YELLOW", "RED"
STATUSES = (GREEN, YELLOW, RED)

REPO_ROOT = Path(__file__).resolve().parent.parent
DOTENV_PATH = REPO_ROOT / ".env"
GUIDE = "docs/implementation/deployment-guide.md"
GUIDE_L = f"see {GUIDE}, Profile L: local stack"
GUIDE_C = f"see {GUIDE}, Profile C: Azure core"
GUIDE_F = f"see {GUIDE}, Profile F: Fabric extension"

DEFAULT_LOCATION = "swedencentral"
MIN_PYTHON = (3, 10, 0)
MIN_AZD = (1, 10, 0)
MIN_AZ = (2, 60, 0)
MIN_COMPOSE = (2, 0, 0)
COMPOSE_OVERRIDE = (2, 24, 4)
MIN_PWSH = (7, 0, 0)
LOCAL_PORTS = (5173, 8000, 8100, 1433)

# Namespaces of resources declared in infra/: a deployment registers them itself if the caller has <namespace>/register/action.
# Profile C needs Microsoft.Logic for startWorkflow in infra/modules/appgw-schedule.bicep (ENABLE_APPGW_SCHEDULE, default true).
PROVIDERS_C = (
    "Microsoft.App",
    "Microsoft.CognitiveServices",
    "Microsoft.ContainerRegistry",
    "Microsoft.Insights",
    "Microsoft.KeyVault",
    "Microsoft.Logic",
    "Microsoft.ManagedIdentity",
    "Microsoft.Network",
    "Microsoft.OperationalInsights",
    "Microsoft.Search",
    "Microsoft.Sql",
    "Microsoft.Storage",
)
PROVIDERS_F = ("Microsoft.Fabric",)
# Used only as a subnet delegation (Microsoft.PowerPlatform/vnetaccesslinks), so no deployment registers it.
POWERPLATFORM = "Microsoft.PowerPlatform"

# Defaults of param deployments in infra/modules/ai-foundry.bicep: model, SKU, capacity in units of 1,000 tokens per minute.
REQUIRED_MODELS = (
    ("gpt-6.2-astra", "DataZoneStandard", 50),
    ("gpt-6.1-sol", "DataZoneStandard", 100),
    ("gpt-6.1-terra", "DataZoneStandard", 100),
    ("text-embedding-3-large", "Standard", 50),
)
APP_REGISTRATION_ROLES = frozenset(
    {"global administrator", "application administrator", "cloud application administrator", "application developer"}
)
PUBLIC_HOSTS = frozenset(
    {
        "pypi.org",
        "files.pythonhosted.org",
        "registry.npmjs.org",
        "mcr.microsoft.com",
        "registry-1.docker.io",
        "graph.microsoft.com",
        "management.azure.com",
        "learn.microsoft.com",
        "localhost",
        "127.0.0.1",
    }
)

GUID_PATTERN = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
GUID_RE = re.compile(GUID_PATTERN)
LOCATION_RE = re.compile(r"[a-z0-9]+")
URL_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://[^\s\"'<>\\()]+")
EMAIL_RE = re.compile(r"[\w.%+#-]+@[\w-]+(?:\.[\w-]+)+")
TENANT_DOMAIN_RE = re.compile(r"\b[A-Za-z0-9-]+(?:\.mail)?\.onmicrosoft\.com\b", re.IGNORECASE)
VERSION_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")
NSG_RE = re.compile(r"\bnsg\b")
TAG_RE = re.compile(r"\btag")
SAFE_DETAIL_RE = re.compile(
    r"HTTP \d{3}|TLS error(?: [A-Z0-9_]+)?|timed out|name not resolved|connection refused|connection failed|unreachable"
    r"|invalid URL|not an http\(s\) URL"
)
MASKED_GUID = "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxx"

LOGIN_REMEDY = "az login --tenant <TENANT_ID>, then az account set --subscription <SUBSCRIPTION_ID>"
AZD_LOGIN_REMEDY = "azd auth login --tenant-id <TENANT_ID>"
AZD_ENV_REMEDY = "run azd env new <ENV_NAME>, then re-run the preflight"
SQLCMD_REMEDY = (
    "needed only if the SQL server is reachable publicly: the postprovision hook then grants database access with go-sqlcmd. "
    "With private networking the sql-setup job does it. Install go-sqlcmd, for example winget install sqlcmd"
)
OPENSSL_REMEDY = (
    "install openssl: the preprovision hook infra/scripts/appgw-cert.sh creates the self-signed App Gateway certificate "
    "with it and stops azd up without it, unless APP_GATEWAY_CERT_SECRET_ID or APP_GATEWAY_CERT_PFX is set in the azd environment"
)
ROLES_CONTRIBUTOR_ONLY = (
    "infra/main.bicep creates role assignments for the managed identities and infra/modules/appgw-schedule.bicep a custom "
    "role; ask for User Access Administrator on the subscription, or deploy as Owner. Role Based Access Control "
    "Administrator is enough only with ENABLE_APPGW_SCHEDULE=false"
)
ROLES_CONTRIBUTOR_ONLY_NO_SCHEDULE = (
    "infra/main.bicep creates role assignments for the managed identities; ask for User Access Administrator "
    "or Role Based Access Control Administrator on the subscription, or deploy as Owner"
)
ROLES_RBAC_ADMIN = (
    "infra/modules/appgw-schedule.bicep creates a custom role (needs Microsoft.Authorization/roleDefinitions/write): "
    "ask for User Access Administrator or Owner, or run azd env set ENABLE_APPGW_SCHEDULE false if nothing stops your "
    "Application Gateway at night (no Logic App, no custom role)"
)
ROLES_NONE = (
    "needs Owner, or Contributor plus User Access Administrator, at subscription scope: infra/main.bicep deploys at "
    "subscription scope and creates the resource group. With Privileged Identity Management, activate the role first"
)
ROLES_FAILED = f"check Access control (IAM) of the subscription in the Azure portal, {GUIDE_C}"
PROVIDER_REMEDY_ONE = (
    "register now with az provider register --namespace {namespace} (run by you), "
    "or the deployment registers it if your role includes register/action"
)
PROVIDER_REMEDY_MANY = (
    "register now with az provider register --namespace <NAMESPACE> for each namespace above (run by you), "
    "or the deployment registers them if your role includes register/action"
)
POWERPLATFORM_REMEDY = (
    "az provider register --namespace Microsoft.PowerPlatform (run by you or by someone with the right): the Fabric gateway "
    "subnet fabric-gw is only delegated to Microsoft.PowerPlatform/vnetaccesslinks (vnet in infra/modules/network.bicep, "
    "gatewaySubnet in infra/fabric-addon.bicep), so no deployment registers the provider, and the virtual network data "
    "gateway needs it"
)
QUOTA_SHORT = (
    "request more quota for {models} in {location} or free some; the capacities are set in param deployments of "
    "infra/modules/ai-foundry.bicep. A re-deployment of an existing environment already counts in current usage"
)
QUOTA_MISSING = "model or SKU not offered or not visible in {location}: {models}; check model availability for the region"
QUOTA_OTHER_LOCATION = (
    "the selected azd environment deploys to another location; re-run the preflight with --location set to its "
    "AZURE_LOCATION (azd env get-value AZURE_LOCATION)"
)
NSG_REMEDY = (
    "a policy acts on subnets or NSGs. If it attaches NSGs to subnets, set PE_SUBNET_NSG_ID and FABRIC_GATEWAY_SUBNET_NSG_ID "
    "in the azd environment to those NSG resource IDs before azd provision; empty values deploy the subnets without an NSG, "
    "see peSubnetNsgId and fabricGatewaySubnetNsgId in infra/modules/network.bicep"
)
LOCATION_DENIED = "{location} is not an allowed location; choose an allowed one with AZURE_LOCATION and check the model quota there"
TAG_REMEDY = (
    "Cohors sets only the tags azd-env-name, workload and dataClassification (var tags in infra/main.bicep); "
    "add the required tags or request an exemption"
)
ENTRA_SP = (
    "cannot check app-registration rights for a service principal; it needs a Microsoft Graph application permission "
    "to create applications, for example Application.ReadWrite.OwnedBy, or set ENTRA_SKIP=true"
)
ENTRA_SKIP_NOTE = (
    "ENTRA_SKIP=true: the app uses demo sign-in without passwords; use it only with synthetic data, never with real PMS data"
)
ENTRA_DENIED = (
    "you cannot register applications. Ask for the Application Developer role, or for a demo with synthetic data only "
    "set ENTRA_SKIP=true: azd env set ENTRA_SKIP true"
)
ALERT_REMEDY = (
    "alerts, including deadline-watch alerts, have no mail recipient: without it, actionGroup in "
    "infra/modules/alerts.bicep gets no emailReceivers. Set ALERT_EMAIL: azd env set ALERT_EMAIL <EMAIL_ADDRESS>"
)
FABRIC_SUBNET_REMEDY = (
    "set FABRIC_GATEWAY_SUBNET_PREFIX to a free /27 range (<SUBNET_CIDR>) before every azd provision; an empty value "
    "redeploys the virtual network without the Fabric gateway subnet, see fabricGatewaySubnetPrefix in "
    "infra/main.parameters.json and infra/modules/network.bicep"
)
REGISTRY_REMEDY = (
    "behind a corporate proxy or mirror, set PIP_INDEX_URL and NPM_CONFIG_REGISTRY in .env or the shell, " + GUIDE_L
)


class CmdResult(NamedTuple):
    returncode: int
    stdout: str
    stderr: str


@dataclass
class Result:
    id: str
    status: str
    summary: str
    remedy: str = ""


Runner = Callable[[List[str]], CmdResult]
HttpProbe = Callable[..., Tuple[bool, str]]
PortProbe = Callable[[int], bool]

# The complete allow-list. <NAME> placeholders accept only values validated as GUID or location.
COMMANDS: Dict[str, Tuple[str, ...]] = {
    "azd_version": ("azd", "version"),
    "az_version": ("az", "version", "-o", "json"),
    "pwsh_version": ("pwsh", "--version"),
    "git_version": ("git", "--version"),
    "openssl_version": ("openssl", "version"),
    "jq_version": ("jq", "--version"),
    "sqlcmd_version": ("sqlcmd", "--version"),
    "docker_version": ("docker", "version", "--format", "{{.Server.Version}}"),
    "compose_version": ("docker", "compose", "version", "--short"),
    "account_show": ("az", "account", "show", "-o", "json"),
    "azd_login": ("azd", "auth", "login", "--check-status"),
    "user_id": ("az", "ad", "signed-in-user", "show", "--query", "id", "-o", "tsv"),
    "sp_id": ("az", "ad", "sp", "show", "--id", "<APP_ID>", "--query", "id", "-o", "tsv"),
    "role_list": (
        "az", "role", "assignment", "list", "--assignee", "<OBJECT_ID>", "--scope", "/subscriptions/<SUBSCRIPTION_ID>",
        "--include-inherited", "--include-groups", "-o", "json",
    ),
    "provider_list": ("az", "provider", "list", "--query", "[].{namespace:namespace,state:registrationState}", "-o", "json"),
    "usage_list": ("az", "cognitiveservices", "usage", "list", "-l", "<LOCATION>", "-o", "json"),
    "policy_list": (
        "az", "policy", "assignment", "list", "--scope", "/subscriptions/<SUBSCRIPTION_ID>", "--disable-scope-strict-match",
        "-o", "json",
    ),
    "graph_auth_policy": (
        "az", "rest", "--method", "GET", "--url", "https://graph.microsoft.com/v1.0/policies/authorizationPolicy", "-o", "json",
    ),
    "graph_roles": (
        "az", "rest", "--method", "GET", "--url",
        "https://graph.microsoft.com/v1.0/me/memberOf/microsoft.graph.directoryRole", "-o", "json",
    ),
    "azd_env": ("azd", "env", "get-values"),
}
PLACEHOLDER_PATTERNS = {
    "<SUBSCRIPTION_ID>": GUID_PATTERN,
    "<OBJECT_ID>": GUID_PATTERN,
    "<APP_ID>": GUID_PATTERN,
    "<LOCATION>": LOCATION_RE.pattern,
}


def fill(key: str, **values: str) -> List[str]:
    """Return the argv of an allow-listed command with the given placeholders (SUBSCRIPTION_ID=...) filled in."""
    argv = []
    for arg in COMMANDS[key]:
        for name, value in values.items():
            arg = arg.replace(f"<{name}>", value)
        argv.append(arg)
    return argv


def _template_regex(arg: str) -> "re.Pattern[str]":
    pattern = re.escape(arg)
    for placeholder, replacement in PLACEHOLDER_PATTERNS.items():
        pattern = pattern.replace(re.escape(placeholder), replacement)
    return re.compile(pattern)


ALLOWED_TEMPLATES = [tuple(_template_regex(arg) for arg in argv) for argv in COMMANDS.values()]


def is_allowed(argv: Sequence[str]) -> bool:
    """True if argv is one of COMMANDS with every placeholder replaced by a valid GUID or location."""
    for template in ALLOWED_TEMPLATES:
        if len(template) == len(argv) and all(
            isinstance(arg, str) and regex.fullmatch(arg) for regex, arg in zip(template, argv)
        ):
            return True
    return False


def display_command(argv: Sequence[str]) -> str:
    """Command line for copy and paste into PowerShell or sh."""
    return " ".join(f"'{arg}'" if re.search(r"[\s{}\[\]*?$;()]", arg) else arg for arg in argv)


def _mask_url(match: "re.Match[str]") -> str:
    url = match.group(0)
    try:
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return "<custom URL>"
    if host in PUBLIC_HOSTS and "@" not in parts.netloc:
        return url
    return "<custom URL>"


def mask(text: object) -> str:
    """Mask URLs outside the public allow-list, e-mail addresses, tenant domains and GUIDs."""
    value = URL_RE.sub(_mask_url, str(text))
    value = EMAIL_RE.sub(lambda match: match.group(0)[0] + "***@***", value)
    value = TENANT_DOMAIN_RE.sub("<tenant domain>", value)
    return GUID_RE.sub(lambda match: MASKED_GUID + match.group(0)[-4:], value)


def shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def excerpt(result: CmdResult, limit: int = 200) -> str:
    """Masked, single-line and truncated stderr (or stdout) of a failed command."""
    raw = result.stderr if result.stderr.strip() else result.stdout
    text = mask(" ".join(raw.split()))
    return shorten(text, limit) if text else f"exit code {result.returncode}"


def run_command(argv: List[str]) -> CmdResult:
    """Default Runner: run one allow-listed command; a missing tool gives 127, a timeout 124."""
    if not is_allowed(argv):
        return CmdResult(126, "", "refused: not on the preflight allow-list")
    executable = shutil.which(argv[0])
    if executable is None:
        return CmdResult(127, "", "not found")
    try:
        completed = subprocess.run(
            [executable] + list(argv[1:]),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            stdin=subprocess.DEVNULL,
            cwd=str(REPO_ROOT),
        )
    except subprocess.TimeoutExpired:
        return CmdResult(124, "", "timed out after 120 s")
    except OSError as exc:
        return CmdResult(127, "", f"could not start: {exc.strerror or type(exc).__name__}")
    return CmdResult(completed.returncode, completed.stdout or "", completed.stderr or "")


def _network_detail(exc: BaseException) -> str:
    reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    if isinstance(reason, ssl.SSLError):
        return f"TLS error {str(getattr(reason, 'reason', '') or '').upper()}".strip()
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return "timed out"
    if isinstance(reason, socket.gaierror):
        return "name not resolved"
    if isinstance(reason, ConnectionRefusedError):
        return "connection refused"
    if isinstance(reason, OSError):
        return "connection failed"
    return "unreachable"


def http_get(url: str, timeout: float = 5) -> Tuple[bool, str]:
    """Default HttpProbe: any HTTP response, including 401, 403 and 404, means reachable."""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False, "invalid URL"
    if parts.scheme.lower() not in ("http", "https"):
        return False, "not an http(s) URL"
    # Credentials in a mirror URL are not sent; a 401 still proves the mirror is reachable.
    url = urllib.parse.urlunsplit(parts._replace(netloc=parts.netloc.rpartition("@")[2]))
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "cohors-preflight"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return True, f"HTTP {response.status}"
    except urllib.error.HTTPError as exc:
        exc.close()
        return True, f"HTTP {exc.code}"
    except (urllib.error.URLError, ssl.SSLError, TimeoutError, socket.timeout, ConnectionError) as exc:
        return False, _network_detail(exc)
    except ValueError:
        return False, "invalid URL"


def port_in_use(port: int) -> bool:
    """Default PortProbe: True if something accepts TCP connections on 127.0.0.1:port."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def parse_env_text(text: str) -> Dict[str, str]:
    """Parse KEY=VALUE lines as printed by azd env get-values or written in .env files."""
    values = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, separator, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not separator or not key:
            continue
        if value[:1] in ("'", '"'):
            end = value.find(value[0], 1)
            value = value[1:end] if end > 0 else value[1:]
        else:
            value = value.split(" #", 1)[0].rstrip()
        values[key] = value
    return values


def read_dotenv(path: Path) -> Dict[str, str]:
    try:
        return parse_env_text(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError):
        return {}


def parse_version(text: str) -> Optional[Tuple[int, int, int]]:
    """First x.y[.z] in text, for example (2, 24, 4) from 'v2.24.4-desktop.1'."""
    match = VERSION_RE.search(text or "")
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3) or 0)


def az_cli_version(text: str) -> Optional[Tuple[int, int, int]]:
    """Version of key azure-cli in the output of az version -o json."""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("azure-cli"), str):
        return None
    return parse_version(data["azure-cli"])


def version_text(version: Sequence[int]) -> str:
    return ".".join(str(part) for part in version)


@dataclass
class Context:
    """Inputs and shared state of one preflight run; tests build it with fakes."""

    profile: str
    location: str
    runner: Runner
    http_probe: HttpProbe
    port_probe: PortProbe
    subscription: Optional[str] = None
    environ: Mapping[str, str] = field(default_factory=lambda: os.environ)
    is_windows: bool = field(default_factory=lambda: os.name == "nt")
    machine: str = field(default_factory=lambda: platform.machine())
    python_version: Tuple[int, ...] = field(default_factory=lambda: tuple(sys.version_info[:3]))
    dotenv_path: Path = field(default_factory=lambda: DOTENV_PATH)
    account: Optional[dict] = None
    target_subscription: Optional[str] = None
    subscription_mismatch: bool = False
    _azd_values: Optional[Dict[str, str]] = field(default=None, repr=False)
    _azd_loaded: bool = field(default=False, repr=False)

    def run(self, key: str, **values: str) -> CmdResult:
        return self.runner(fill(key, **values))

    def azd_env(self) -> Optional[Dict[str, str]]:
        """Values of the selected azd environment; None if azd is missing or no environment is selected."""
        if not self._azd_loaded:
            self._azd_loaded = True
            result = self.run("azd_env")
            self._azd_values = parse_env_text(result.stdout) if result.returncode == 0 else None
        return self._azd_values

    def setting(self, key: str) -> Optional[str]:
        """Value azd would use: the azd environment first, then the process environment; None without azd environment."""
        values = self.azd_env()
        if values is None:
            return None
        return values[key] if key in values else self.environ.get(key, "")

    def principal_type(self) -> str:
        user = (self.account or {}).get("user")
        kind = str(user.get("type", "")).lower() if isinstance(user, dict) else ""
        return {"user": "user", "serviceprincipal": "servicePrincipal"}.get(kind, "unknown")


@dataclass
class Check:
    id: str
    verifies: str
    probes: List[str]
    func: Callable[[Context], Result]


def _json(result: CmdResult) -> object:
    if result.returncode != 0:
        return None
    try:
        return json.loads(result.stdout)
    except ValueError:
        return None


def _json_list(result: CmdResult) -> Optional[list]:
    data = _json(result)
    return data if isinstance(data, list) else None


def _set_or_not(value: Optional[str]) -> str:
    return "set" if value and value.strip() else "not set"


def _requires_login(ctx: Context, check_id: str, current_only: bool = False) -> Optional[Result]:
    """A skip result if az is not signed in, or if the check can only read the current az subscription."""
    if ctx.account is None:
        return Result(check_id, YELLOW, "skipped: needs az login", LOGIN_REMEDY)
    if current_only and ctx.subscription_mismatch:
        return Result(
            check_id, YELLOW, "skipped: az uses another subscription than --subscription",
            "az account set --subscription <SUBSCRIPTION_ID>, then re-run the preflight",
        )
    return None


def check_python(ctx: Context) -> Result:
    version = tuple(ctx.python_version)
    if version >= MIN_PYTHON:
        return Result("python", GREEN, f"Python {version_text(version)}")
    needed_by = "samples/inject.py" if ctx.profile == "L" else "the postprovision hook and the setup scripts in infra/scripts"
    return Result(
        "python", RED, f"Python {version_text(version)} is older than 3.10, needed by {needed_by}",
        "install Python 3.10 or later (Windows: winget install Python.Python.3.12) and run the preflight with it",
    )


def check_git(ctx: Context) -> Result:
    result = ctx.run("git_version")
    remedy = "install Git (Windows: winget install Git.Git)"
    if result.returncode == 127:
        return Result("git", RED, "Git not found", remedy)
    if result.returncode != 0:
        return Result("git", RED, f"git --version failed: {excerpt(result)}", remedy)
    version = parse_version(result.stdout)
    return Result("git", GREEN, f"Git {version_text(version)}" if version else "Git found")


def check_arch(ctx: Context) -> Result:
    machine = (ctx.machine or "").lower()
    if machine in ("amd64", "x86_64", "x64"):
        return Result("arch", GREEN, f"CPU architecture {ctx.machine}")
    remedy = "the SQL Server 2022 container image supports x86-64 only; use an x86-64 machine or Profile C"
    if machine in ("arm64", "aarch64") or machine.startswith("armv8"):
        return Result("arch", RED, f"CPU architecture {ctx.machine} cannot run the local stack", remedy)
    return Result("arch", YELLOW, f"unknown CPU architecture {ctx.machine or '(empty)'}", remedy)


def check_docker(ctx: Context) -> Result:
    result = ctx.run("docker_version")
    if result.returncode == 127:
        return Result("docker", RED, "Docker not found", "install Docker Desktop or Docker Engine")
    if result.returncode != 0:
        return Result("docker", RED, f"Docker daemon not reachable: {excerpt(result)}", "start Docker Desktop or the Docker daemon")
    version = parse_version(result.stdout)
    return Result("docker", GREEN, f"Docker Engine {version_text(version)}" if version else "Docker Engine running")


def check_compose(ctx: Context) -> Result:
    result = ctx.run("compose_version")
    required = "Docker Compose v2 is required: update Docker Desktop or install the Docker Compose plugin"
    if result.returncode != 0:
        detail = "not found" if result.returncode == 127 else excerpt(result)
        return Result("compose", RED, f"docker compose version failed: {detail}", required)
    version = parse_version(result.stdout)
    if version is None:
        return Result("compose", YELLOW, "could not parse the Docker Compose version", required)
    if version < MIN_COMPOSE:
        return Result("compose", RED, f"Docker Compose {version_text(version)}", required)
    if version < COMPOSE_OVERRIDE:
        return Result(
            "compose", YELLOW, f"Docker Compose {version_text(version)}: enough for the Quickstart",
            "the port-override example in the deployment guide needs Compose 2.24.4 or later for !override and !reset; "
            "update Docker Desktop or the Docker Compose plugin",
        )
    return Result("compose", GREEN, f"Docker Compose {version_text(version)}")


def check_ports(ctx: Context) -> Result:
    busy = [str(port) for port in LOCAL_PORTS if ctx.port_probe(port)]
    if not busy:
        return Result("ports", GREEN, "ports " + ", ".join(str(port) for port in LOCAL_PORTS) + " free")
    return Result(
        "ports", YELLOW, "in use: " + ", ".join(busy) + " (expected if the Cohors stack is already running)",
        f"another service uses these ports; stop it, or start with a port override, {GUIDE_L}",
    )


def _source_setting(ctx: Context, name: str) -> str:
    value = ctx.environ.get(name, "").strip()
    return value or read_dotenv(ctx.dotenv_path).get(name, "").strip()


def registry_targets(ctx: Context) -> List[Tuple[str, str, bool]]:
    """(label, url, custom) per probe; custom URLs come from PIP_INDEX_URL or NPM_CONFIG_REGISTRY and are never printed."""
    targets = []
    pip_index = _source_setting(ctx, "PIP_INDEX_URL")
    if pip_index:
        targets.append(("PyPI custom index", pip_index, True))
    else:
        targets += [("PyPI", "https://pypi.org/simple/pip/", False), ("PyPI files", "https://files.pythonhosted.org/", False)]
    npm_registry = _source_setting(ctx, "NPM_CONFIG_REGISTRY")
    if npm_registry:
        targets.append(("npm custom registry", npm_registry, True))
    else:
        targets.append(("npm", "https://registry.npmjs.org/", False))
    targets += [("mcr.microsoft.com", "https://mcr.microsoft.com/v2/", False), ("Docker Hub", "https://registry-1.docker.io/v2/", False)]
    return targets


def check_registries(ctx: Context) -> Result:
    labels, blocked = [], []
    for label, url, custom in registry_targets(ctx):
        labels.append(label)
        try:
            reachable, detail = ctx.http_probe(url, timeout=5)
        except Exception:
            reachable, detail = False, "unreachable"
        if reachable:
            continue
        detail = str(detail)
        if custom and not SAFE_DETAIL_RE.fullmatch(detail):
            detail = "unreachable"
        blocked.append(f"{label} ({detail})")
    if not blocked:
        return Result("registries", GREEN, "reachable: " + ", ".join(labels))
    return Result("registries", YELLOW, "blocked or offline: " + ", ".join(blocked), REGISTRY_REMEDY)


def _failure(result: CmdResult) -> str:
    return excerpt(result) if result.returncode != 0 else "unexpected output"


def worst(*statuses: str) -> str:
    return max(statuses, key=STATUSES.index)


def _versioned_tool(
    ctx: Context,
    check_id: str,
    key: str,
    label: str,
    minimum: Tuple[int, int, int],
    remedy: str,
    parse: Callable[[str], Optional[Tuple[int, int, int]]] = parse_version,
) -> Result:
    result = ctx.run(key)
    if result.returncode == 127:
        return Result(check_id, RED, f"{label} not found", remedy)
    if result.returncode != 0:
        return Result(check_id, RED, f"{label} failed: {excerpt(result)}", remedy)
    version = parse(result.stdout)
    if version is None:
        return Result(check_id, YELLOW, f"could not parse the {label} version", remedy)
    if version < minimum:
        return Result(check_id, RED, f"{label} {version_text(version)} is older than {version_text(minimum)}", remedy)
    return Result(check_id, GREEN, f"{label} {version_text(version)}")


def check_azd(ctx: Context) -> Result:
    return _versioned_tool(
        ctx, "azd", "azd_version", "Azure Developer CLI", MIN_AZD,
        "install or update the Azure Developer CLI to 1.10.0 or later (Windows: winget install Microsoft.Azd)",
    )


def check_az(ctx: Context) -> Result:
    return _versioned_tool(
        ctx, "az", "az_version", "Azure CLI", MIN_AZ,
        "install or update the Azure CLI to 2.60.0 or later: az upgrade, or winget install Microsoft.AzureCLI",
        parse=az_cli_version,
    )


def check_hook_shell(ctx: Context) -> Result:
    """azure.yaml runs the hooks with pwsh on Windows and with sh elsewhere."""
    if ctx.is_windows:
        return _versioned_tool(
            ctx, "hook-shell", "pwsh_version", "PowerShell", MIN_PWSH,
            "install PowerShell 7; the hook scripts need it (winget install Microsoft.PowerShell)",
        )
    result = ctx.run("jq_version")
    remedy = "install jq; the sh hooks need jq, see infra/scripts/entra-app.sh"
    if result.returncode != 0:
        detail = "not found" if result.returncode == 127 else f"failed: {excerpt(result)}"
        return Result("hook-shell", RED, f"jq {detail}", remedy)
    version = parse_version(result.stdout)
    return Result("hook-shell", GREEN, "sh hooks: jq " + (version_text(version) if version else "found"))


def check_openssl(ctx: Context) -> Result:
    result = ctx.run("openssl_version")
    if result.returncode != 0:
        detail = "not found" if result.returncode == 127 else f"version failed: {excerpt(result)}"
        return Result("openssl", YELLOW, f"openssl {detail}", OPENSSL_REMEDY)
    version = parse_version(result.stdout)
    return Result("openssl", GREEN, "openssl " + (version_text(version) if version else "found"))


def check_sqlcmd(ctx: Context) -> Result:
    result = ctx.run("sqlcmd_version")
    if result.returncode == 127:
        return Result("sqlcmd", YELLOW, "sqlcmd not found", SQLCMD_REMEDY)
    if result.returncode != 0:
        return Result("sqlcmd", YELLOW, "sqlcmd --version failed (probably the legacy ODBC sqlcmd)", SQLCMD_REMEDY)
    version = parse_version(result.stdout)
    return Result("sqlcmd", GREEN, "go-sqlcmd " + (version_text(version) if version else "found"))


def check_az_login(ctx: Context) -> Result:
    result = ctx.run("account_show")
    if result.returncode == 127:
        return Result("az-login", RED, "Azure CLI not found", "install the Azure CLI (winget install Microsoft.AzureCLI), then " + LOGIN_REMEDY)
    if result.returncode != 0:
        return Result("az-login", RED, f"not signed in: {excerpt(result)}", LOGIN_REMEDY)
    account = _json(result)
    current = str(account.get("id", "")).lower() if isinstance(account, dict) else ""
    if not GUID_RE.fullmatch(current):
        return Result("az-login", RED, "unexpected output from az account show", LOGIN_REMEDY)
    ctx.account = account
    ctx.target_subscription = ctx.subscription or current
    summary = f"signed in; subscription {current}; principal type {ctx.principal_type()}"
    if ctx.target_subscription != current:
        ctx.subscription_mismatch = True
        return Result(
            "az-login", YELLOW, f"{summary}; --subscription {ctx.target_subscription} is not the current one",
            "az account set --subscription <SUBSCRIPTION_ID>",
        )
    return Result("az-login", GREEN, summary)


def check_azd_login(ctx: Context) -> Result:
    result = ctx.run("azd_login")
    if result.returncode == 127:
        return Result(
            "azd-login", RED, "Azure Developer CLI not found",
            "install the Azure Developer CLI (winget install Microsoft.Azd), then " + AZD_LOGIN_REMEDY,
        )
    # azd auth login --check-status also exits with 0 when nobody is signed in.
    output = (result.stdout + " " + result.stderr).lower()
    if result.returncode != 0 or "not logged in" in output or "aadsts" in output:
        return Result("azd-login", RED, f"azd is not signed in: {excerpt(result)}", AZD_LOGIN_REMEDY)
    return Result("azd-login", GREEN, "azd signed in")


def signed_in_object_id(ctx: Context) -> Tuple[Optional[str], str]:
    """(object id, problem) of the signed-in user or service principal."""
    if ctx.principal_type() == "servicePrincipal":
        user = ctx.account.get("user") if ctx.account else None
        app_id = str(user.get("name", "")).strip() if isinstance(user, dict) else ""
        if not GUID_RE.fullmatch(app_id):
            return None, "the service principal name from az account show is not an application id"
        result = ctx.run("sp_id", APP_ID=app_id)
    else:
        result = ctx.run("user_id")
    object_id = result.stdout.strip()
    if result.returncode != 0 or not GUID_RE.fullmatch(object_id):
        return None, f"could not read your object id: {_failure(result)}"
    return object_id.lower(), ""


def appgw_schedule_enabled(ctx: Context) -> bool:
    """ENABLE_APPGW_SCHEDULE as azd resolves it for param enableAppGatewaySchedule: azd environment, process environment, true."""
    value = ctx.setting("ENABLE_APPGW_SCHEDULE")
    if value is None:
        value = ctx.environ.get("ENABLE_APPGW_SCHEDULE", "")
    return value.strip().lower() != "false"


def check_roles(ctx: Context) -> Result:
    skipped = _requires_login(ctx, "roles")
    if skipped:
        return skipped
    object_id, problem = signed_in_object_id(ctx)
    if object_id is None:
        return Result("roles", YELLOW, problem, ROLES_FAILED)
    result = ctx.run("role_list", OBJECT_ID=object_id, SUBSCRIPTION_ID=ctx.target_subscription)
    assignments = _json_list(result)
    if assignments is None:
        return Result("roles", YELLOW, f"could not list your role assignments: {_failure(result)}", ROLES_FAILED)
    names = {str(item.get("roleDefinitionName") or "").strip().lower() for item in assignments if isinstance(item, dict)}
    if "owner" in names:
        return Result("roles", GREEN, "Owner at subscription scope")
    if "contributor" in names and "user access administrator" in names:
        return Result("roles", GREEN, "Contributor and User Access Administrator at subscription scope")
    if "contributor" not in names:
        return Result("roles", RED, "no Owner or Contributor role at subscription scope", ROLES_NONE)
    schedule = appgw_schedule_enabled(ctx)
    if any(name.startswith("role based access control administrator") for name in names):
        summary = "Contributor and Role Based Access Control Administrator at subscription scope"
        if not schedule:
            return Result("roles", GREEN, f"{summary}; ENABLE_APPGW_SCHEDULE=false, so no custom role is created")
        return Result(
            "roles", YELLOW, f"{summary}; this cannot create the custom role of the App Gateway schedule", ROLES_RBAC_ADMIN
        )
    return Result(
        "roles", RED, "Contributor without a role that may assign roles",
        ROLES_CONTRIBUTOR_ONLY if schedule else ROLES_CONTRIBUTOR_ONLY_NO_SCHEDULE,
    )


def check_providers(ctx: Context) -> Result:
    skipped = _requires_login(ctx, "providers", current_only=True)
    if skipped:
        return skipped
    result = ctx.run("provider_list")
    items = _json_list(result)
    if items is None:
        return Result(
            "providers", YELLOW, f"could not list the resource providers: {_failure(result)}",
            f"check the resource providers by hand, {GUIDE_C}",
        )
    states = {
        str(item["namespace"]).lower(): str(item.get("state") or "unknown")
        for item in items
        if isinstance(item, dict) and item.get("namespace")
    }
    status, notes, remedies = GREEN, [], []
    total = len(PROVIDERS_C)
    if ctx.profile == "F":
        total += len(PROVIDERS_F) + 1
        state = states.get(POWERPLATFORM.lower(), "not found")
        if state.lower() == "registering":
            status = YELLOW
            notes.append(f"{POWERPLATFORM} (Registering)")
            remedies.append("registration of Microsoft.PowerPlatform is in progress; re-run the preflight in a few minutes")
        elif state.lower() != "registered":
            status = RED
            notes.append(f"{POWERPLATFORM} ({state})")
            remedies.append(POWERPLATFORM_REMEDY)
    declared = PROVIDERS_C + (PROVIDERS_F if ctx.profile == "F" else ())
    missing = [namespace for namespace in declared if states.get(namespace.lower(), "").lower() != "registered"]
    if missing:
        status = worst(status, YELLOW)
        notes += [f"{namespace} ({states.get(namespace.lower(), 'not found')})" for namespace in missing]
        remedies.append(PROVIDER_REMEDY_ONE.format(namespace=missing[0]) if len(missing) == 1 else PROVIDER_REMEDY_MANY)
    if status == GREEN:
        return Result("providers", GREEN, f"all {total} required resource providers registered")
    return Result("providers", status, "not registered: " + ", ".join(notes), " | ".join(remedies))


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def check_quota(ctx: Context) -> Result:
    skipped = _requires_login(ctx, "quota", current_only=True)
    if skipped:
        return skipped
    result = ctx.run("usage_list", LOCATION=ctx.location)
    items = _json_list(result)
    if items is None:
        return Result(
            "quota", YELLOW, f"could not read the model quota in {ctx.location}: {_failure(result)}",
            f"check the quota in the Azure AI Foundry portal, {GUIDE_C}",
        )
    free = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        key = name.get("value") if isinstance(name, dict) else name
        try:
            free[str(key).lower()] = float(item["limit"]) - float(item["currentValue"])
        except (KeyError, TypeError, ValueError):
            continue
    parts, short, missing = [], [], []
    for model, sku, required in REQUIRED_MODELS:
        available = free.get(f"openai.{sku}.{model}".lower())
        parts.append(f"{model} {sku} {'missing' if available is None else _number(available)}/{required}")
        if available is None:
            missing.append(f"{model} ({sku})")
        elif available < required:
            short.append(f"{model} ({sku})")
    summary = f"free/required (1,000 TPM) in {ctx.location}: " + ", ".join(parts)
    status, remedies = GREEN, []
    if short:
        status = RED
        remedies.append(QUOTA_SHORT.format(models=", ".join(short), location=ctx.location))
    if missing:
        status = worst(status, YELLOW)
        remedies.append(QUOTA_MISSING.format(models=", ".join(missing), location=ctx.location))
    deploy_location = (ctx.azd_env() or {}).get("AZURE_LOCATION", "").strip().lower()
    if deploy_location and deploy_location != ctx.location:
        status = worst(status, YELLOW)
        summary += "; the selected azd environment deploys to another location"
        remedies.append(QUOTA_OTHER_LOCATION)
    return Result("quota", status, summary, " | ".join(remedies))


def _allowed_locations(item: dict) -> Tuple[bool, Optional[List[str]]]:
    """(has listOfAllowedLocations, its normalised values if readable) of a policy assignment."""
    parameters = item.get("parameters")
    if not isinstance(parameters, dict):
        return False, None
    for key, value in parameters.items():
        if str(key).lower() != "listofallowedlocations":
            continue
        if isinstance(value, dict):
            value = value.get("value")
        if isinstance(value, list):
            return True, [str(entry).replace(" ", "").lower() for entry in value]
        return True, None
    return False, None


def check_policy(ctx: Context) -> Result:
    skipped = _requires_login(ctx, "policy")
    if skipped:
        return skipped
    result = ctx.run("policy_list", SUBSCRIPTION_ID=ctx.target_subscription)
    items = _json_list(result)
    if items is None:
        return Result(
            "policy", YELLOW, f"could not list the policy assignments: {_failure(result)}",
            f"check the policy assignments in the Azure portal, {GUIDE_C}",
        )
    matched: List[str] = []
    nsg = tags = location_hint = location_denied = False
    for item in items:
        if not isinstance(item, dict):
            continue
        haystack = " ".join(str(item.get(key) or "") for key in ("displayName", "description", "policyDefinitionId")).lower()
        hit = False
        if "network security group" in haystack or NSG_RE.search(haystack) or "subnet" in haystack:
            nsg = hit = True
        has_parameter, allowed = _allowed_locations(item)
        if "allowed locations" in haystack or has_parameter:
            location_hint = hit = True
            enforced = str(item.get("enforcementMode") or "Default").lower() != "donotenforce"
            if allowed is not None and ctx.location not in allowed and enforced:
                location_denied = True
        if TAG_RE.search(haystack) and ("require" in haystack or "inherit" in haystack):
            tags = hit = True
        if hit:
            matched.append(shorten(str(item.get("displayName") or item.get("name") or "unnamed assignment"), 80))
    if not matched:
        return Result("policy", GREEN, "no assignment matched the known blockers; this is a hint, not a guarantee")
    status, remedies = YELLOW, []
    if location_denied:
        status = RED
        remedies.append(LOCATION_DENIED.format(location=ctx.location))
    elif location_hint:
        remedies.append(f"check that {ctx.location} is allowed")
    if nsg:
        remedy = NSG_REMEDY
        pe_nsg = ctx.setting("PE_SUBNET_NSG_ID")
        if pe_nsg is not None:
            fabric_nsg = ctx.setting("FABRIC_GATEWAY_SUBNET_NSG_ID")
            remedy += f" (now: PE_SUBNET_NSG_ID {_set_or_not(pe_nsg)}, FABRIC_GATEWAY_SUBNET_NSG_ID {_set_or_not(fabric_nsg)})"
        remedies.append(remedy)
    if tags:
        remedies.append(TAG_REMEDY)
    names = "; ".join(matched[:5]) + (f"; and {len(matched) - 5} more" if len(matched) > 5 else "")
    return Result("policy", status, f"policy hints: {names}", " | ".join(remedies))


def _graph_values(result: CmdResult) -> Optional[list]:
    data = _json(result)
    return data["value"] if isinstance(data, dict) and isinstance(data.get("value"), list) else None


def can_register_apps(ctx: Context) -> Tuple[Optional[bool], str]:
    """(True, reason) if the user may register applications, (False, reason) if not, (None, detail) if unknown."""
    policy_result = ctx.run("graph_auth_policy")
    policy = _json(policy_result)
    if isinstance(policy, dict) and isinstance(policy.get("value"), list) and policy["value"]:
        policy = policy["value"][0]
    permissions = policy.get("defaultUserRolePermissions") if isinstance(policy, dict) else None
    if isinstance(permissions, dict) and permissions.get("allowedToCreateApps") is True:
        return True, "users may register applications"
    roles_result = ctx.run("graph_roles")
    roles = _graph_values(roles_result)
    if roles is None:
        return None, _failure(roles_result)
    names = sorted(
        {
            str(role.get("displayName"))
            for role in roles
            if isinstance(role, dict) and str(role.get("displayName") or "").lower() in APP_REGISTRATION_ROLES
        }
    )
    if names:
        return True, "directory role " + ", ".join(names)
    if not isinstance(permissions, dict):
        return None, _failure(policy_result)
    return False, "users may not register applications and you have no directory role that may"


def entra_skip(ctx: Context) -> bool:
    """Mirrors the hooks: entra-app.sh compares ENTRA_SKIP with "true" exactly, entra-app.ps1 case-insensitively."""
    value = ctx.setting("ENTRA_SKIP")
    if value is None:
        value = ctx.environ.get("ENTRA_SKIP", "")
    value = value.strip()
    return value == "true" or (ctx.is_windows and value.lower() == "true")


def check_entra(ctx: Context) -> Result:
    skipped = _requires_login(ctx, "entra")
    if skipped:
        return skipped
    skip = entra_skip(ctx)
    if ctx.principal_type() == "servicePrincipal":
        if skip:
            return Result("entra", YELLOW, "signed in as a service principal; ENTRA_SKIP=true", ENTRA_SKIP_NOTE)
        return Result("entra", YELLOW, "signed in as a service principal", ENTRA_SP)
    allowed, detail = can_register_apps(ctx)
    if allowed is None:
        remedy = ENTRA_SKIP_NOTE if skip else f"check in the Microsoft Entra admin center that you may register applications, {GUIDE_C}"
        return Result("entra", YELLOW, f"could not read the app-registration rights from Microsoft Graph: {detail}", remedy)
    if allowed:
        note = "; ENTRA_SKIP=true, so the app uses demo sign-in" if skip else ""
        return Result("entra", GREEN, f"can register applications ({detail}){note}")
    if skip:
        return Result("entra", YELLOW, f"{detail}; ENTRA_SKIP=true", ENTRA_SKIP_NOTE)
    return Result("entra", RED, detail, ENTRA_DENIED)


def check_alert_email(ctx: Context) -> Result:
    value = ctx.setting("ALERT_EMAIL")
    if value is None:
        return Result("alert-email", YELLOW, "no azd environment selected yet", AZD_ENV_REMEDY)
    if not value.strip():
        return Result("alert-email", YELLOW, "ALERT_EMAIL not set", ALERT_REMEDY)
    return Result("alert-email", GREEN, "ALERT_EMAIL set")


def check_fabric_subnet(ctx: Context) -> Result:
    value = ctx.setting("FABRIC_GATEWAY_SUBNET_PREFIX")
    if value is None:
        return Result(
            "fabric-subnet", YELLOW, "no azd environment selected yet; FABRIC_GATEWAY_SUBNET_PREFIX not checked",
            f"run azd env new <ENV_NAME>, set FABRIC_GATEWAY_SUBNET_PREFIX and re-run the preflight, {GUIDE_F}",
        )
    if not value.strip():
        return Result("fabric-subnet", RED, "FABRIC_GATEWAY_SUBNET_PREFIX not set", FABRIC_SUBNET_REMEDY)
    return Result("fabric-subnet", GREEN, "FABRIC_GATEWAY_SUBNET_PREFIX set")


def check_fabric_tenant(ctx: Context) -> Result:
    return Result(
        "fabric-tenant", YELLOW, "Fabric tenant settings not checked",
        f"the preflight cannot read Fabric tenant settings; check them as listed in {GUIDE}, Profile F: Fabric extension",
    )


REGISTRY_PROBES = (
    "read: PIP_INDEX_URL and NPM_CONFIG_REGISTRY from the environment, else from .env in the repository root",
    "GET https://pypi.org/simple/pip/ and https://files.pythonhosted.org/ (timeout 5 s), or the PIP_INDEX_URL if set",
    "GET https://registry.npmjs.org/ (timeout 5 s), or the NPM_CONFIG_REGISTRY if set",
    "GET https://mcr.microsoft.com/v2/ (timeout 5 s)",
    "GET https://registry-1.docker.io/v2/ (timeout 5 s)",
)


def build_checks(profile: str, is_windows: bool, location: str) -> List[Check]:
    """The checks of a profile in run order, each with the exact commands and probes it uses."""

    def run(key: str, note: str = "") -> str:
        line = "run: " + display_command(fill(key, LOCATION=location))
        return f"{line} {note}" if note else line

    python = Check("python", "Python 3.10 or later", ["read: the version of the running Python interpreter"], check_python)
    git = Check("git", "Git is installed", [run("git_version")], check_git)
    if profile == "L":
        return [
            python,
            git,
            Check("arch", "x86-64 CPU, required by the SQL Server 2022 image", ["read: platform.machine()"], check_arch),
            Check("docker", "the Docker daemon runs", [run("docker_version")], check_docker),
            Check("compose", "Docker Compose v2; 2.24.4 or later for the port-override example", [run("compose_version")], check_compose),
            Check(
                "ports", "the ports of the local stack are free",
                [f"connect: TCP 127.0.0.1:{port} (timeout 0.5 s)" for port in LOCAL_PORTS], check_ports,
            ),
            Check("registries", "package and image registries are reachable", list(REGISTRY_PROBES), check_registries),
        ]
    checks = [
        Check("azd", "Azure Developer CLI 1.10.0 or later", [run("azd_version")], check_azd),
        Check("az", "Azure CLI 2.60.0 or later", [run("az_version")], check_az),
    ]
    if is_windows:
        checks.append(Check("hook-shell", "PowerShell 7 for the azd hooks (pwsh on Windows)", [run("pwsh_version")], check_hook_shell))
    else:
        checks.append(Check("hook-shell", "jq for the azd hooks (sh outside Windows)", [run("jq_version")], check_hook_shell))
        checks.append(Check("openssl", "openssl for the App Gateway certificate hook", [run("openssl_version")], check_openssl))
    checks += [
        python,
        git,
        Check("sqlcmd", "go-sqlcmd, needed only for a publicly reachable SQL server", [run("sqlcmd_version")], check_sqlcmd),
        Check("az-login", "az is signed in; current subscription and principal type", [run("account_show")], check_az_login),
        Check("azd-login", "azd is signed in", [run("azd_login")], check_azd_login),
        Check(
            "roles",
            "Owner, or Contributor plus User Access Administrator, at subscription scope; Contributor plus Role Based "
            "Access Control Administrator only with ENABLE_APPGW_SCHEDULE=false",
            [
                run("user_id", "(user)"),
                run("sp_id", "(service principal)"),
                run("role_list"),
                run("azd_env"),
                "read: ENABLE_APPGW_SCHEDULE from the azd environment, then the process environment (default true)",
            ],
            check_roles,
        ),
        Check(
            "providers",
            "resource providers of the templates are registered"
            + ("; Microsoft.PowerPlatform for the Fabric gateway subnet" if profile == "F" else ""),
            [run("provider_list")],
            check_providers,
        ),
        Check(
            "quota", f"free model quota in {location} for the model deployments of infra/modules/ai-foundry.bicep",
            [run("usage_list"), run("azd_env")], check_quota,
        ),
        Check("policy", "policy assignments that may block the deployment (hints)", [run("policy_list"), run("azd_env")], check_policy),
        Check(
            "entra", "you may register the Entra ID applications, or ENTRA_SKIP=true",
            [run("graph_auth_policy"), run("graph_roles"), run("azd_env")], check_entra,
        ),
        Check("alert-email", "ALERT_EMAIL is set in the azd environment", [run("azd_env")], check_alert_email),
    ]
    if profile == "F":
        checks += [
            Check("fabric-subnet", "FABRIC_GATEWAY_SUBNET_PREFIX is set in the azd environment", [run("azd_env")], check_fabric_subnet),
            Check(
                "fabric-tenant", "Fabric tenant settings (reminder)",
                ["none: the preflight cannot read Fabric tenant settings"], check_fabric_tenant,
            ),
        ]
    return checks


COLOURS = {GREEN: "\033[32m", YELLOW: "\033[33m", RED: "\033[31m"}
RESET = "\033[0m"


def _emit(out, line: str) -> None:
    text = mask(line) + "\n"
    try:
        out.write(text)
    except UnicodeEncodeError:
        out.write(text.encode("ascii", "replace").decode("ascii"))
    out.flush()


def _masked(value: object) -> object:
    if isinstance(value, str):
        return mask(value)
    if isinstance(value, dict):
        return {key: _masked(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_masked(item) for item in value]
    return value


def _enable_windows_vt() -> bool:
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


def use_colour(out, is_windows: bool) -> bool:
    """Colour only on a terminal and without a non-empty NO_COLOR."""
    if os.environ.get("NO_COLOR"):
        return False
    try:
        if not out.isatty():
            return False
    except (AttributeError, ValueError):
        return False
    return _enable_windows_vt() if is_windows and out is sys.stdout else True


def format_result(result: Result, colour: bool) -> List[str]:
    tag = f"[{result.status:<6}]"
    if colour:
        tag = COLOURS[result.status] + tag + RESET
    lines = [f"{tag} {result.id}  {result.summary}"]
    if result.status != GREEN and result.remedy:
        lines.append(" " * 9 + "fix: " + result.remedy)
    return lines


def run_check(check: Check, ctx: Context) -> Result:
    try:
        return check.func(ctx)
    except Exception as exc:
        detail = shorten(" ".join(str(exc).split()), 160)
        return Result(
            check.id, YELLOW, f"check failed unexpectedly: {type(exc).__name__}: {detail}",
            "re-run the preflight; if it fails again, run the commands shown by --dry-run by hand",
        )


def run_checks(checks: Sequence[Check], ctx: Context, out, as_json: bool, colour: bool) -> int:
    if not as_json:
        _emit(out, f"Cohors preflight: profile {ctx.profile}, location {ctx.location}")
    results = []
    for check in checks:
        result = run_check(check, ctx)
        results.append(result)
        if not as_json:
            for line in format_result(result, colour):
                _emit(out, line)
    counts = {status: sum(1 for result in results if result.status == status) for status in STATUSES}
    if as_json:
        document = {
            "profile": ctx.profile,
            "location": ctx.location,
            "results": [
                {"id": result.id, "status": result.status, "summary": result.summary, "remedy": result.remedy}
                for result in results
            ],
            "counts": counts,
        }
        _emit(out, json.dumps(_masked(document), indent=2))
    else:
        _emit(out, f"Summary: {counts[GREEN]} green, {counts[YELLOW]} yellow, {counts[RED]} red.")
    return 1 if counts[RED] else 0


def print_plan(checks: Sequence[Check], profile: str, location: str, out, as_json: bool) -> None:
    if as_json:
        document = {
            "profile": profile,
            "location": location,
            "dry_run": True,
            "checks": [{"id": check.id, "verifies": check.verifies, "probes": list(check.probes)} for check in checks],
        }
        _emit(out, json.dumps(_masked(document), indent=2))
        return
    _emit(out, f"Cohors preflight (dry run): profile {profile}, location {location}")
    for check in checks:
        _emit(out, f"{check.id}: {check.verifies}")
        for probe in check.probes:
            _emit(out, f"    {probe}")
    _emit(out, "Dry run: nothing was executed.")


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {mask(message)}\n")


def _location_arg(value: str) -> str:
    if not LOCATION_RE.fullmatch(value):
        raise argparse.ArgumentTypeError("must be an Azure region name in lower case without spaces, for example swedencentral")
    return value


def _subscription_arg(value: str) -> str:
    if not GUID_RE.fullmatch(value.strip()):
        raise argparse.ArgumentTypeError("must be a subscription ID (GUID)")
    return value.strip().lower()


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="python scripts/preflight.py",
        description=(
            "Read-only preflight for deploying Cohors. Checks tools, sign-ins, rights, resource providers, model quota, "
            "policies and settings, and prints GREEN, YELLOW or RED with a fix per check."
        ),
        epilog="Exit codes: 0 no RED result, 1 at least one RED result, 2 usage error, 130 interrupted.",
    )
    parser.add_argument(
        "--profile", choices=("L", "C", "F"), default="C",
        help="L: local Docker Compose stack only; C: Azure core via azd up (default); F: C plus the Fabric extension",
    )
    parser.add_argument(
        "--location", type=_location_arg, metavar="LOCATION",
        help="Azure region for the quota and policy checks (default: AZURE_LOCATION from the environment, else swedencentral)",
    )
    parser.add_argument(
        "--subscription", type=_subscription_arg, metavar="SUBSCRIPTION_ID",
        help="subscription for the role and policy checks (default: the current subscription of az account show)",
    )
    parser.add_argument("--dry-run", action="store_true", help="list the checks and the exact commands they would run; run nothing")
    parser.add_argument("--json", action="store_true", help="print one JSON document instead of the text report")
    return parser


def _exit_code(exc: SystemExit) -> int:
    if exc.code is None:
        return 0
    return exc.code if isinstance(exc.code, int) else 2


def main(
    argv: Optional[Sequence[str]] = None,
    runner: Optional[Runner] = None,
    http_probe: Optional[HttpProbe] = None,
    port_probe: Optional[PortProbe] = None,
    stdout=None,
) -> int:
    out = stdout if stdout is not None else sys.stdout
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        location = args.location or os.environ.get("AZURE_LOCATION", "").strip() or DEFAULT_LOCATION
        if not LOCATION_RE.fullmatch(location):
            parser.error("AZURE_LOCATION must be an Azure region name in lower case without spaces, for example swedencentral")
    except SystemExit as exc:
        return _exit_code(exc)
    is_windows = os.name == "nt"
    checks = build_checks(args.profile, is_windows, location)
    if args.dry_run:
        print_plan(checks, args.profile, location, out, args.json)
        return 0
    ctx = Context(
        profile=args.profile,
        location=location,
        runner=runner or run_command,
        http_probe=http_probe or http_get,
        port_probe=port_probe or port_in_use,
        subscription=args.subscription,
        is_windows=is_windows,
    )
    colour = not args.json and use_colour(out, is_windows)
    try:
        return run_checks(checks, ctx, out, args.json, colour)
    except KeyboardInterrupt:
        _emit(sys.stderr, "preflight interrupted")
        return 130


if __name__ == "__main__":
    sys.exit(main())
