"""#479 isolated browser session adapter. Never issues or translates credentials."""
from dataclasses import dataclass, field
import json
import re
import urllib.request
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext

COOKIE = "cognara_authkit_access"
SESSION = "http://127.0.0.1:18080/api/v1/authkit/session"
ORIGIN = "https://app.bennusoar.com"
_TOKEN = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_SUBJECT = re.compile(r"42/usr_[A-Za-z0-9_-]{8,128}")

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

@dataclass(frozen=True, repr=False)
class EnterpriseEvidence:
    token: str = field(repr=False)
    context: SecurityContext = field(repr=False)

class EnterpriseAuthority:
    def __init__(self, subject: str):
        if not _SUBJECT.fullmatch(subject):
            raise ValueError("Exact #479 tenant subject required")
        self.subject = subject
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())

    def _session(self, token):
        if type(token) is not str or len(token) > 8192 or not _TOKEN.fullmatch(token):
            raise AuthorizationDenied()
        req = urllib.request.Request(SESSION, headers={"Cookie": COOKIE+"="+token, "Accept": "application/json"})
        try:
            with self._opener.open(req, timeout=3) as response:
                raw = response.read(16385)
                if response.status != 200 or len(raw) > 16384:
                    raise AuthorizationDenied()
                user = json.loads(raw)
        except Exception:
            raise AuthorizationDenied() from None
        if (type(user) is not dict or type(user.get("tenant_id")) is not str
                or type(user.get("user_id")) is not str or user["tenant_id"]+"/"+user["user_id"] != self.subject
                or user.get("role") != "admin" or user.get("scope") != "east"
                or type(user.get("groups")) is not list or "tenant-42" not in user["groups"]):
            raise AuthorizationDenied()
        return EnterpriseEvidence(token, SecurityContext(CallMode.DIRECT,
            Principal(PrincipalKind.USER, self.subject), None, "authkit-p2:42"))

    def request_evidence(self, request):
        # Refuse alternate credentials and duplicate cookies rather than selecting one.
        if request.headers.get("authorization") or request.headers.get("x-delegation-token"):
            return None
        values = [v.strip().partition("=")[2] for header in request.headers.getlist("cookie")
                  for v in header.split(";") if v.strip().partition("=")[0] == COOKIE]
        if len(values) != 1:
            return None
        try:
            return self._session(values[0])
        except AuthorizationDenied:
            return None

    def authenticate(self, evidence):
        if type(evidence) is not EnterpriseEvidence:
            return None
        try:
            current = self._session(evidence.token)
        except AuthorizationDenied:
            return None
        return current.context if current == evidence else None

    def verify_bearer(self, token):
        # This restricted host does not expose the generic bearer-based API.
        raise AuthorizationDenied()
