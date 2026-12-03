"""HTTPS-only source reads. Redirects fail closed rather than replaying a request."""
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, build_opener
import ssl


def require_https(url):
    parts = urlsplit(url)
    if parts.scheme != 'https' or not parts.hostname or parts.username or parts.password:
        raise ValueError('source requires HTTPS without URL credentials')
    return url


ANONYMOUS_POLICY = 'pia_anonymous_https_v2'
CREDENTIAL_HEADERS = frozenset({'authorization', 'proxy-authorization', 'cookie', 'cookie2',
                                'x-api-key', 'api-key', 'x-auth-token', 'x-access-token'})


def reject_credentials(headers):
    if any(str(key).lower() in CREDENTIAL_HEADERS for key in headers):
        raise ValueError('anonymous source credential header forbidden')


def anonymous_session(*, allow_env_proxy: bool = False):
    import requests
    session = requests.Session()
    session.trust_env = bool(allow_env_proxy)
    return session


def anonymous_policy(session, headers=None, *, allow_env_proxy: bool = False):
    if not allow_env_proxy:
        session.trust_env = False
    reject_credentials(session.headers)
    reject_credentials(headers or {})
    if session.auth is not None or session.cert is not None or (not allow_env_proxy and session.proxies) or session.cookies:
        raise ValueError('anonymous source session credentials/cookies/proxies forbidden')


def request(session, method, url, *, allow_env_proxy: bool = False,
            follow_same_host_https_redirects: bool = False, **kwargs):
    require_https(url)
    anonymous_policy(session, kwargs.get('headers'), allow_env_proxy=allow_env_proxy)
    if set(kwargs) & {'auth', 'cookies', 'cert', 'proxies', 'verify', 'allow_redirects'}:
        raise ValueError('anonymous source credential/security parameters forbidden')
    if kwargs.get('headers', {}).get('Referer'):
        require_https(kwargs['headers']['Referer'])
    try:
        current_url = url
        for _ in range(4 if follow_same_host_https_redirects else 1):
            response = getattr(session, method.lower())(current_url, allow_redirects=False, verify=True, **kwargs)
            if 300 <= response.status_code < 400:
                loc = response.headers.get('Location') or ''
                response.close()
                if follow_same_host_https_redirects and loc:
                    from urllib.parse import urljoin
                    next_url = urljoin(current_url, loc)
                    require_https(next_url)
                    if urlsplit(next_url).hostname == urlsplit(url).hostname:
                        current_url = next_url
                        continue
                raise ValueError('source redirect refused (no request to redirect target)')
            return response
        raise ValueError('source redirect limit exceeded')
    finally:
        session.cookies.clear()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('source redirect refused (no request to redirect target)')


def open_https(req, timeout):
    require_https(req.full_url)
    reject_credentials(dict(req.header_items()))
    referer = req.get_header('Referer')
    if referer:
        require_https(referer)
    return build_opener(NoRedirect(), HTTPSHandler(context=ssl.create_default_context()), ProxyHandler({})).open(req, timeout=timeout)
